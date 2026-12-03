# Running it unattended on a home PC: wake schedules, storage and notifications

The pipeline is a set of small scripts run by **Windows Task Scheduler**. There is no always-on server: the PC
can sleep, wakes itself for each job, stays awake only while work is happening, and tells you by email when
something needs you.

## 1. Waking up and running on schedule

### Work windows: on only when needed {#work-windows}
The first version let ~15 tasks wake the PC on their own timers (some every 5 minutes), so it effectively
never slept. Now **only one scheduler wakes the PC**:

| Window | When | What happens |
|---|---|---|
| Posting | 6 times a day, at the **best-performing hours** learned by the performance loop (for example 00, 09, 12, 15, 17, 20) | Instagram and Facebook post back to back (5–10 min gaps) for ~50 min; TikTok drafts are sent; YouTube uploads go out with scheduled `publishAt` so they go live at peak times even while the PC sleeps |
| Night | 02:30 | Discovery, downloads, clipping, metadata, cleanup, metrics + analysis; stays only while clipping/downloading is active (45 min – 4 h), then **re-plans tomorrow's posting hours** |

How it works:
- The window task runs through the stay-awake wrapper, writes a `work_window.json` flag with its end time,
  starts the pipeline's tasks immediately, waits, removes the flag, and exits. Windows then sleeps on its
  normal idle timer.
- The publishers read the flag. While a window is open they use the short burst gap, so a window's worth of
  posts fits inside it. The rolling 24 h caps still apply.
- Every other task keeps its schedule but has **"wake the computer" switched off**: it runs whenever the PC
  happens to be awake, and never wakes it.
- Result: roughly **8–9 hours awake per day instead of 24**.

### Task settings that matter
Every task is registered with the same settings ([`ops/register_task.ps1`](../ops/register_task.ps1)):

| Setting | Value | Why |
|---|---|---|
| **Wake the computer to run this task** (`WakeToRun`) | on | The PC can sleep; the timer wakes it for each run |
| **Run task as soon as possible after a scheduled start is missed** (`StartWhenAvailable`) | on | A run missed while the PC was off happens at next boot |
| **If the task is already running** (`MultipleInstances`) | `IgnoreNew` | A slow run (a long render) is never started twice |
| **Stop the task if it runs longer than** (`ExecutionTimeLimit`) | per task (2 min to 2 h) | A hung network call can't block the schedule forever |
| Repeat interval | 5 / 15 / 30 min, hourly, 4-hourly, weekly | Matched to how often each stage has new work |

Windows also has to allow wake timers. In **Power Options → Change advanced power settings → Sleep → Allow
wake timers**, choose **Enable** (on battery too, if you want it on a laptop). Check what can wake the PC with:

```bash
powercfg /waketimers
```

### Staying awake only while working
Waking is only half of it: Windows can fall back asleep in the middle of a 40-minute render. Long jobs run
through a tiny wrapper ([`ops/run_awake.py`](../ops/run_awake.py)) that calls
`SetThreadExecutionState(ES_CONTINUOUS | ES_SYSTEM_REQUIRED)` for the job's lifetime, then releases it. The PC
then goes back to sleep on its normal idle timer. No power-plan changes and no "never sleep".

### Going back to sleep safely
Windows' idle timer turned out to be unreliable: a publisher that keeps looping between posts holds the PC
awake for hours. So every work window ends by starting a **safe-sleep** step that waits (up to 3 h) until:
- nobody has touched the keyboard or mouse for 15 minutes (it never sleeps under someone using the PC);
- no clipping job, download or encode is running;
- no upload is in flight: an Instagram publishing cycle that started but hasn't logged its exit code, the
  Facebook publisher's lock file, or the TikTok sender's task.

Then it calls `SetSuspendState`. The step runs as **its own on-demand scheduled task**, started by the
window on its way out. The first version was a child process, and Task Scheduler silently killed it when
the window's task finished, so the PC never slept. If it never becomes safe, it leaves the PC alone, and the next wake timer
still fires either way.

### Coming back from a power cut
- BIOS **Restore on AC power loss = Power On** turns the PC back on.
- **Automatic sign-in** brings up the session the posting tasks need. A sign-in task locks the screen after
  90 s if nobody has touched the keyboard.
- A **boot notice** runs before sign-in and emails why the PC went down (an unexpected-shutdown event means
  power loss or a crash; a planned-restart event means Windows Update) and whether it signed itself in. If it
  didn't, sign in remotely (Chrome Remote Desktop works on Windows Home).

### Lesson: anything a work window starts must be its own task
Task Scheduler ends a task's leftover processes when the task finishes. Two helpers fell into that trap: the
sleep step and a recovery restart of the local LLM server. Each looked fine when tested on its own, and failed
only inside a real window. Both are now on-demand scheduled tasks that the window *starts*. A related bug: a
sleep step still waiting from one window put the PC back to sleep 90 seconds into the next. Sleep is now
refused while a window's flag file is open, and every window cancels any leftover sleep step when it starts.

### Pre-trip failure drill
Before leaving the pipeline alone, each scenario is exercised for real, not just inspected:
- a leftover sleep step meeting a new window;
- the LLM server killed and restored by recovery;
- each login's expiry date;
- disk floors under a night of downloads;
- queue depth against posting caps;
- a simulated reboot recovery.

The digest now warns 3 weeks before any login expires, lists the PC's awake times, and includes the captions
for drafts waiting in the TikTok app, so they can be posted while the PC sleeps.

### End-of-day catch-up window
The original catch-up was "at 11 PM, post the rest back to back", but under the work-window schedule the PC is
asleep at 11 PM. A dedicated **10:30 PM catch-up window** wakes the PC and stays open while any platform is short
of its 24-hour cap and has something ready: Instagram below 50, Facebook below 10 (its per-window limit is lifted
here), YouTube below 10 and not in YouTube's own cooldown. It ends when everything is caught up or the queues are
empty, at most 90 minutes.

### Always-on pages on a Raspberry Pi
The PC sleeps most of the day, so the dashboard and TikTok helper are mirrored on an always-on Pi:
- The PC pushes a snapshot every 5 minutes while awake and once more before it sleeps: page data, the inbox
  captions, and 480p previews (0.4 MB instead of 21 MB). It goes over SSH with a dedicated key, across Tailscale.
- "Posted" taps on the Pi are queued there and applied by the PC at its next wake.
- A banner on each page shows whether the data is live or how old it is, and when the PC next wakes.
- The Pi side caps each app's memory and restarts it if it goes over, limits the system journal to 100 MB, and
  runs a daily disk cleanup. The PC stops sending previews if the Pi gets low on space.

### Lesson: escape sequences in generated code
Patch scripts that wrote regexes through normal (non-raw) strings turned `` into a backspace and `` into a
bell character. The patterns still compiled and simply never matched, so tests that hit other branches of the
same pattern passed. Now every edited file is scanned for control characters after each change.

### No pop-up windows
Console programs started by Task Scheduler normally flash a window and steal focus (a problem mid-game). Every
action goes through [`ops/run_hidden.vbs`](../ops/run_hidden.vbs):

```
wscript.exe //B //Nologo run_hidden.vbs "C:\path\to\python.exe" "C:\path\to\script.py" --apply
```

It starts the command with a hidden console that child processes (ffmpeg, node, powershell) inherit, waits for
it, and passes the exit code back to Task Scheduler, so the "Last Run Result" column stays meaningful.

### Self-healing
- **Watchdogs** restart the local servers (clipper API, OAuth/publisher, video server) if they stop answering.
- **Single-instance locks** (lock files with a staleness timeout) protect stages that also have manual entry
  points.
- **Readiness gates:** a publisher checks its dependencies (local servers answering, token valid) before
  doing anything, and does nothing rather than half a job.
- Restart-safe state: a job's result is saved to disk, so a crash or restart never causes re-work. Losing
  that guarantee once made a 4 GB video get clipped three times.

### Crash and reboot recovery
A power cut, a Windows Update restart or a blue screen can stop the pipeline at any point. The goal is that
it comes back on its own, with nothing posted twice and nothing left stuck.

**1. Something has to run after the restart.** A task set to *Run only when user is logged on* does **not** run
while the PC sits at the sign-in screen after a reboot, including the wake tasks.

- **Preferred:** get notified after a restart and sign in yourself (see [`ops/boot_notice.py`](../ops/boot_notice.py)).
- **Run whether logged on or not (S4U):** no stored password, but per-user secrets may not decrypt until someone signs
  in, so token-based publishers can still fail.
- **Automatic Windows sign-in is not recommended.** It weakens physical security: anyone with access to the PC gets
  your session and what it can decrypt. Check your own or your organisation's policy.

Also:
- Run Tailscale in **unattended mode** (`tailscale set --unattended`) so Funnel/Serve stay up with nobody
  signed in. Otherwise the platforms can't fetch your video URLs.
- Give boot-critical servers an **At startup** trigger. Pick **active hours** in Windows Update so restarts
  happen outside work windows.

**2. A recovery pass** ([`ops/boot_recovery.py`](../ops/boot_recovery.py)) runs at sign-in **and at the
start of every work window**:

| Left behind by a crash | What recovery does |
|---|---|
| A work-window flag whose window died | Removes it, so publishers stop using short burst gaps |
| A render job record stuck at `running` | Asks the render server. If it doesn't know the job, marks it `error`, and the worker re-submits the source |
| A local server, the LLM or the tunnel not up | Starts its task again, or logs it |
| The nightly clipping window missed while the PC was off | Starts it now instead of waiting a day |
| An upload stopped mid-flight (`uploading` / `publishing`) | **Reports it only** |

**3. Never guess about uploads.** Each publisher writes its intent to the ledger *before* the request that
creates the post, and writes every ledger atomically (temp file plus rename). After a crash an item is in one
of three states: never started (safe to send), confirmed (done), or **in flight**. In-flight items are never
retried automatically, because the platform may already have the post. A human checks once and settles it.
This cost one stuck item in the first week. A double post would cost far more.

Testing it: plant a stale flag and a fake `running` job record, run the task, and check the log. Then
`python boot_recovery.py --check` should report everything up.

### When the AI plan runs out
A subscription AI plan has a 5-hour and a **weekly** limit. Several steps use it (commentary writing, the story rating
for the faceless channel, Shorts moment ranking, script writing), so without a plan each would fail, wait or retry on
its own. [`src/llm/budget.py`](../src/llm/budget.py) is the pattern:

- **One shared flag.** The first step to hit the limit records it, with the reset time parsed from the message. Until
  then every step skips the plan (instantly, no wasted call) and goes straight to a free fallback model. A weekly limit
  names a weekday or date ("resets Sat 6:20 PM"); a parser that only reads the time would retry "tomorrow" and be days early.
- **One probe per 90 minutes**, so an early reset or a plan upgrade is noticed; if the probe fails the clock restarts.
- **A policy per task, based on a real test.** The fallback is only used where it passed:

| Task | Plan out of usage |
|---|---|
| Commentary writing | Free model (it already had one) |
| Story rating | Free model, with the acceptance bar raised by 1 (it rated about 0.8 points higher in tests) |
| Shorts moment ranking | Free model |
| **Script writing** | **Waits for the plan.** In a real test the free model produced a script with 12 validator errors (scenes with no narration, timestamps past the end of the video), and the stronger free models were rate-limited |

- **Opt-in "conserve" mode** sends the light tasks to the free model *first*, to stretch the plan for the tasks that need it.
- The notification digest says when the plan is out and which steps are running on the fallback.

## 2. Keeping the disk from filling up

A 4K source can be 3–6 GB, and the pipeline briefly holds several copies of each video (download → clipper copy
→ render scratch → clips → platform-optimised copies). Five layers keep this bounded:

1. **Admission caps at download time:** no livestreams, at most 4 h, at most 6 GB, format tiers that prefer
   ≤1440p. Rejected sources get their own status so they aren't retried forever.
2. **A free-space floor:** downloads pause below 20 GB free, so the disk can never be driven to zero.
3. **Hard-link dedupe:** the clipper's copy and the original download become one file with two names
   ([`src/storage/dedupe.py`](../src/storage/dedupe.py)), halving source storage at no risk.
4. **The storage guardian, hourly** ([`src/storage/guardian.py`](../src/storage/guardian.py)): it deletes
   only what the pipeline provably no longer needs. Sources go 30 min to 2 h after clipping, scratch after
   3 h, and clips once every platform has confirmed them. It switches to shorter emergency ages below 40 GB
   free, aborts (deleting nothing) if any state file can't be read, and logs every deletion to a CSV.
5. **A weekly archive** ([`ops/archive_old_backups.py`](../ops/archive_old_backups.py)): backup copies of code
   and queue files older than a week are zipped onto a second drive, CRC-verified, and only then removed.

What is **never** deleted automatically: databases, ledgers and queues, configs, and anything a platform
hasn't confirmed yet. If cleanup can't be sure, it keeps the file.

## 3. Notifications

Email over SMTP ([`ops/notifier.py`](../ops/notifier.py)), configured with environment variables only:

```bash
NOTIFY_SMTP_HOST=smtp.gmail.com
NOTIFY_SMTP_PORT=587
NOTIFY_SMTP_USER=<sender address>
NOTIFY_SMTP_PASSWORD=<app password, never your account password>
NOTIFY_TO=<where alerts go>
```

With Gmail, create an **App Password** (Google Account → Security → 2-Step Verification → App passwords) and
store it as a user environment variable through a masked prompt, never in a file in the repo.

| Event | Why you hear about it |
|---|---|
| Reel published (with link) | Confirmation without opening the app |
| TikTok drafts piling up | Inbox uploads stop at TikTok's pending limit until you post some |
| Disk below threshold | Usually means a stuck stage, not just "big files" |
| Clipping stalled | A job hasn't progressed within its expected time |
| Publish outcome uncertain | Never retried automatically: a human checks the account |
| Daily analytics reminder | Habit loop for reviewing what performed |

Alerts are **edge-triggered**: one email when a condition starts (and again only after it has cleared), not
one every run.

The **dashboard** ([remote-access-tailscale.md](remote-access-tailscale.md)) is the pull-based counterpart:
queues, last posts, cadence, storage and every scheduled task's last result, readable from your phone.

## 4. Hitting a daily target on a PC that sleeps

- **Count in fixed blocks.** "At least 49 in 24 hours" needs a start time. A rolling window only says whether you may
  post now, and a burst late one night blocks the same hour the next day.
- **Wake for the shortfall.** Scheduled wake tasks run a catch-up that posts what is missing a few minutes apart, then
  lets the PC sleep again. A second, later wake is the backup.
- **Batches that need a person.** Where each post needs a manual follow-up with a deadline, post at fixed times the
  person has chosen, send one email per live post, and skip a batch that would start late.
- **Say when it failed.** If a catch-up ends short, or posting stalls, send an email instead of leaving it to be noticed.
- **Close posts have a cost.** Platforms may treat tightly spaced posts as spam; keep the spacing configurable.

See [`src/publishing/daily_quota.py`](../src/publishing/daily_quota.py).

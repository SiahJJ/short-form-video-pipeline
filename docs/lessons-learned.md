# Lessons learned (real incidents)

Each entry: what broke, why, and the fix that stops it recurring.

### Disk filled to 1 GB free
- **Cause:** 4–6 GB livestream VODs, plus a second full copy of every source made by the clipper.
- **Fix:**
  - Source caps in the downloader: no livestreams, at most 4 h and 6 GB.
  - A storage guardian with ordered rules that deletes only files every platform has confirmed.
  - Abandoned `.part` downloads are removed.
  - Duplicate sources become **NTFS hard links**: both paths work, the bytes are stored once.
  - Downloads pause below a 20 GB floor.

### Silent rejection by yt-dlp
- **Cause:** `--print` implies `--quiet`, so the "does not pass filter" line never reached the logs, and
  over-long videos looked like failed downloads that were retried forever.
- **Fix:** `--no-quiet`, plus a dedicated `skipped_too_long` status.

### Hashtags that nobody searches
- **Cause:** `#GTA4Retrospective` (a franchise glued to a series name), `#Per` (an accented "Perú" lost its last
  letter), `#NPCsCrashInto` (a phrase cut mid-sentence).
- **Fix:**
  - Accent folding.
  - Franchise and acronym tags are never glued to other words.
  - A phrase may not end on a stop word.
  - Niche-guaranteed tags (#BreakingNews for news, #GTA alongside #GTA4).

### Silence trimming cut out the action
- **Cause:** The clipper drops pauses so talking-head clips stay tight. In a sprint race, the race itself has
  no words, so the trim removed it and left 12 seconds of build-up.
- **Fix (`ACTION_KEEP_V1`):** if trimming would remove more than a quarter of a clip, or take it under the
  minimum length, the clip is kept whole. Talking clips still lose their pauses.

### Hashtags nobody uses
- **Cause:** Tags were built from title words, which produced `#RacedUsain`, `#Clash` and `#Speech`.
- **Fix (`WELL_USED_TAGS_V1`):** every tag must be one of:
  - on a curated list of widely used tags per niche (TikTok-only tags stay on TikTok);
  - a real named entity: a multi-word tag that is a Wikipedia article title, or a single word whose
    article describes a person, place, team, game or film;
  - the creator's tag, for big channels.
- Hook words map to real tags (clash becomes `#Fight`), a franchise tag pulls in its umbrella (`#Avengers`
  brings `#Marvel`), and `#Usain` is completed to `#UsainBolt` from the title.

### Two copies of every clip, and 14-day leftovers
- **Cause:** The worker *copied* each finished clip out of the clipper's output folder, and unsaved renders
  stayed for 14 days. That was about 19 GB of duplicates, enough to drain the disk overnight while the PC
  slept and the hourly cleanup couldn't run.
- **Fix:**
  - Clips are *moved*. Not hard-linked: the clipper reuses names like `01-x.mp4`, and ffmpeg overwrites in
    place, which would corrupt a linked copy.
  - Unsaved renders go after 12 hours.
  - Cleanup runs every 15 minutes during the night window and at the start of every posting window.

### The active queue was full of drafts that couldn't post
Only the top 25 drafts by priority could publish, but blocked drafts and drafts still waiting for captions
used up those slots, so only 9 were really publishable. Slots now go only to drafts that can post. Posting
windows run 60 minutes and extend to 90 while Instagram is behind its daily target.

### Advertisements picked as highlights
- **Cause:** the model rates moments for hook and energy, and a well-produced ad read scores well, so promotional
  segments were selected as clips.
- **Fix (`NO_ADS_V1`), before rendering:**
  - **SponsorBlock:** a free, community-maintained database of sponsor and self-promo segments, keyed by the
    public YouTube video ID. A moment overlapping a segment by 25 % or more is dropped. It sits behind a config
    flag, so the clipper can stay fully offline.
  - **The clip's own words:** one unmistakable ad phrase ("sponsored by", "use code", "in partnership with") or
    two softer ones ("merch", "link in the description", "download").
  - The first version flagged GTA robbery gameplay ("jewelry store", "$400") and "get yourself"; the softer
    word list was narrowed after checking every hit by hand.
  - Clips already in the queue get the same check and are held everywhere.

### Hooks that stacked
Generating a hook for every caption exposed a re-entrancy bug: each re-tag prepended a new hook above the
previous ones. The caption builder now strips everything above the `Creator - title` line before adding the
current hook.

### Trend clips nobody watched
- **Cause:** The trend pipeline only takes Creative Commons videos, and those come almost entirely from small
  channels. Of 209 trend videos it had picked, 126 had under 10k views or came from tiny channels: betting
  picks, game previews, coach pressers, live streams, and one music video picked because the band's *name*
  contained the trending word. The AI then rated the best moment *within* each video highly (89/100), which
  says nothing about whether anyone wants the video.
- **Fix (`TREND_QUALITY_V1`):**
  - A trend must appear in what the video is about, not only in the channel name.
  - At least 10k views and a channel with 100k+ subscribers.
  - Commentary formats are rejected (picks, predictions, previews, breakdowns, reactions, pressers, podcasts,
    live streams).
  - Sports trends need actual highlights.
  - Already-queued clips that fail are held from every platform, not deleted.

### Tags about the channel, not the clip
- **Cause:** A gaming streamer's documentary about a country went out as `#Streamer #Gamer #Gameplay #Gaming
  #VideoGames`. The creator's usual niche was hard-coded, and the clip's real topics were filtered out because
  short transcripts couldn't confirm them. Facebook also re-used captions Instagram had posted days earlier,
  so old mistakes were repeated there.
- **Fix:**
  - **Topic tags:** title words the clip actually talks about ('African Freedom Speech' -> `#Africa #Freedom`),
    confirmed by the transcript (same 5-letter stem), the uploader's description, or (weakest) the real title.
    Hook words like "Epic" or "Power" never count.
  - **A creator's usual niche must show up in the clip.** If it doesn't, its community tags are dropped.
  - **The creator tag must earn its slot:** only very large channels (by subscriber count, cached for 14 days)
    or news outlets keep it. Everyone else's slot goes to the topic.
  - Split names are merged (`#Jane #Smith` -> `#JaneSmith`), and `#NameLive` next to `#Name` is dropped.
  - Facebook rebuilds hashtags with the current engine at post time.

### AI hooks that add facts
- **Cause:** for a news clip, a local model added a claim about who was "in charge" that wasn't in the source,
  and was factually wrong.
- **Fix:** a prompt that only restates the source, plus a grounding check. Every longer word of the Spanish hook
  must stem-match the source, otherwise the hook is regenerated or dropped.

### One login change took down another platform
- **Cause:** while setting up Facebook Login, removing the app's business integration also invalidated the
  Instagram session token, so posting stopped.
- **Fix:** documented re-auth, a token check before publishing, and failed-before-publish items re-queued only
  when the ledger proves nothing reached the platform.

### A deals video got almost no views
- **Fix:** a shopping and ads filter at topic discovery and at video ranking, which also blocks drafts already
  queued downstream.

### A "safety" step that overwrote the source clips
- **Cause:** a size guard re-encoded any queued clip over 27 MB in place, so the platform's download through the
  tunnel wouldn't time out. For drafts that hadn't been prepared yet, the "queued clip" was the *original source
  file*, so the guard overwrote originals, three per run. It also raced the preparation step and wrote a stale
  hash into a draft that had already moved on. The release check then correctly refused those drafts ("size
  mismatch"), and they sat stuck forever, quietly cutting the number of clips available to post.
- **How it was found:** file timestamps (creation→last-write spans that matched one encode each, back to back)
  and the queue's own backups. The bad hash first appeared in one write that changed hash, size and
  `title_card` on three drafts at once, which is that step's exact signature.
- **Fix:**
  - The guard only re-encodes the platform's own prepared copies, never a source file.
  - It only writes its result if the draft still points at the file it encoded.
  - A self-heal ([`src/publishing/rebaseline.py`](../src/publishing/rebaseline.py)) re-prepares any unposted
    draft whose source changed, instead of leaving it stuck.
  - A check that scans *every* candidate, not just the 10 oldest, so a few drafts that can never pass don't
    hide the newer ones.

### One copyright block, caught before it spread
- **Cause:** a trailer-breakdown video quoted more of a studio trailer than the studio allows. YouTube blocked the
  scheduled Short globally. The same source had four more clips queued for YouTube and five for Instagram.
- **Fix:** the copyright canary (see [publishing-safety.md](publishing-safety.md#copyright-youtube-as-the-early-warning)).
  YouTube's private scheduling window acts as a free Content ID pre-check for every platform.

### The ranking couldn't tell the best creator from the eighth
- **Cause:** the performance bonus was scaled so a shrunk lift of 0.7 hit the +5 ceiling. Eight creators were all at
  +5, including one whose posts earned about 3x more than the eighth's, so "which creator is actually best" was
  invisible to the ranking.
- **Fix:** rescale so only an exceptional, well-sampled creator reaches the ceiling (+/-12), and test that a sample
  of 1 can't look like a star (shrinkage) and that thresholds never move past their bounds, even after rounding.

### One creator filled the feed
- **Cause:** an allowlist change released a backlog of one creator's clips at once, and a niche weight put them first,
  so they were about half of 24 hours of posts. The feed was 9 creators wide, top three = 80%.
- **Fix:** soft per-creator and per-niche caps plus a spacing rule, then tier-based caps from measured performance.
  Soft, because "never post less than the daily limit" is a hard requirement: over-cap clips sort last, they don't vanish.

### A finding that flipped when the missing data arrived
- **Cause:** the analysis said short clips (under 20 s) did best and long ones worst. But Instagram, the platform with the
  most posts, never recorded clip length, so that factor only saw about 55% of the data (the other platforms).
- **Fix:** record the length while the file still exists (a post is first seen within the hour, long before cleanup), and
  backfill from files that survive. With 392 more posts the picture reversed: 35-60 s best, under 20 s worst.
- **Takeaway:** before acting on a factor, check how many rows it is actually blind to. A confident table can be built on
  half the data; the dashboard now shows each bar's sample size in its tooltip.

### The AI was switched off on purpose, and the pipeline quietly posted worse clips
- **Cause:** gaming mode stops the local AI model on purpose. One pipeline's last-resort fallback, when the model was
  unreachable, was a blind "first 60 seconds" cut of the source - no moment selection at all. During one night it
  produced nine of those, which were then staged and posted like normal clips.
- **Fix:** a pre-flight check ("is the model up?") before any work, and a job that failed only because the model was
  off is kept for later and does not count as an attempt (three attempts used to mean *permanently blocked*).
- **Takeaway:** a fallback that silently lowers quality is worse than waiting. Prefer "later" to "worse".

### The dashboard counted the system we had retired
- **Cause:** the TikTok card and the digest email still read the old inbox/scheduling files (shown as "NO_API_KEY",
  "packages waiting for upload") and never counted the live auto-poster, which was posting 15 a day. The owner saw
  small numbers and, reasonably, concluded the posting was broken.
- **Fix:** read the live poster's ledger, config and log; show posts in the last 24 h against the cap.
- **Takeaway:** when you retire a flow, search for everything that still reads its files.

### The free fallback model failed the real task
- **Cause:** assumed a free model could take over script writing. Tested on a real episode instead: it returned a
  script with 12 validation problems, the stronger models were rate-limited, and several "Claude" model names in the
  gateway turned out to be aliases served by a different model.
- **Fix:** a per-task policy (see [operations.md](operations.md#when-the-ai-plan-runs-out)): fail over only where the
  test passed, and let the rest wait.
- **Takeaway:** test the fallback on the real task before depending on it, and check which model actually answered.

### An upload that held the whole video in memory
- **Cause:** the HTTP library built the entire multipart body in RAM before sending, so 3 GB sources committed 3+ GB at once.
  With Windows' virtual memory nearly full, jobs failed with "not enough memory resources", for days, with 11 GB of RAM free.
- **Fix:** [`src/publishing/stream_upload.py`](../src/publishing/stream_upload.py) streams the file in small blocks with a
  correct Content-Length. Check *commit* (virtual) memory, not just free RAM.

### Jobs that failed once and stayed "processing" forever
- **Cause:** a failed job kept its "processing" status with an error message. Nothing retried it or closed it. Twenty
  videos sat like that for up to 12 days, holding 21 GB of source files the cleanup (rightly) wouldn't delete.
- **Fix:** a self-heal pass every 30 minutes: retry up to twice (more for out-of-memory), then close as failed so the
  cleanup can remove the source. Every non-terminal state needs an owner that eventually moves it on.

### "Gaming mode" survived the PC sleeping
- **Cause:** the idle watcher can't run while the PC sleeps, so a pause switched on before sleep stayed on after waking.
- **Fix:** the watcher records when it last ran; a gap of 15+ minutes means the PC slept or was off, and the pause ends.

### A 12-minute gap on a 10-minute task meant one post every 20 minutes
- **Cause:** the task ran every 10 minutes and each run required 12 minutes since the last post, so every second run
  did nothing.
- **Fix:** make the catch-up gap shorter than the task interval.
- **Takeaway:** work out the real rate from the schedule and the gap together, then check it in the logs.

### Failed posts counted towards the daily target
- **Cause:** the count included every ledger entry, so a run of failures could "meet" the target with nothing posted.
- **Fix:** only successful posts count, and three failures in a row pause the run.

### An edit that silently did not apply
- **Cause:** a patch script sent through a shell heredoc lost a level of backslashes, so the text to replace never
  matched, and a later step ran on the old code.
- **Fix:** write patch scripts to files and assert that each replacement matched exactly once.

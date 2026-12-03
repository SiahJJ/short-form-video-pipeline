# Publishing safety

Posting to a real account is the one irreversible action in the pipeline, so every publisher follows the same
rules.

## 1. Reserve in the ledger before calling the API
Each platform has a ledger keyed by queue ID. The publisher writes `reserved`/`uploading` *before* the first
network call, then updates the status at each stage (container created, upload accepted, publish requested,
confirmed). A crash leaves an exact record of how far it got.

## 2. Never auto-retry an uncertain outcome
If the answer to the *publish* call is lost (timeout, network drop), the post may or may not be live. Such items
are marked `uncertain` / `outcome_unknown` and are **never retried automatically**; a human checks the account.
Only failures that are *proven* to be before publication are retried automatically (no container, or a
container that ended in `ERROR`/`EXPIRED` with `publishRequestStarted=false`).

## 3. Pace below the platform's limits
| Platform | Limit | Pipeline behaviour |
|---|---|---|
| Instagram | 50 API posts / 24 h | Even pace (about 29 min); 5–10 min gaps while a backlog exists; end-of-day burst in the last hour if the allowance is unused |
| Facebook Reels | 30 / 24 h | 28 / 24 h cap, ≥30 min gap, ≥30 min after the Instagram post |
| YouTube | Daily upload quota | Highest-scoring clips first; cooldown when the quota is hit |

### Facebook: fewer and better
A new Page gets limited distribution, and more volume does not help. The Facebook roll-over therefore:
- posts only the best-scored Reels, a few per work window, and drops stale ones instead of queueing them forever;
- adds the clip's hook as a title card in the first seconds (ffmpeg `drawtext`, falling back to the original file
  on any error);
- rebuilds the hashtags at post time;
- reads Reel plays from `video_insights` when the permission is granted, and otherwise the `views` field.

## 4. Gate content before it can be queued
- **Rights (trend discovery only):** YouTube Data API `status.license == creativeCommon`, or a channel with
  recorded permission. Sources configured by hand are not checked; only add material you may use.
- **Publication cutoff date,** with per-video exceptions in a reviewed config file.
- **Language:** English/Spanish only.
- **Content:** no shopping, deals or ads videos; sensitive-content hold for review.
- **Duration:** 3–90 s for Reels.

### Copyright: YouTube as the early warning
Gates can't catch everything. A commentary video can quote more of a studio trailer than the studio allows.
So the pipeline uses YouTube's own checking ([`src/publishing/copyright_canary.py`](../src/publishing/copyright_canary.py)):

- YouTube uploads sit **private, scheduled** for a few hours, and Content ID scans them in that time.
- At the start of every posting window, a check reads `status` and `contentDetails.regionRestriction` for
  recent uploads. That costs 1 API unit per 50 videos.
- A **block** (rejected, or blocked in most countries) holds everything else cut from that source video:
  - not-yet-uploaded YouTube clips are skipped;
  - queued Instagram drafts are held, which also covers Facebook and TikTok because they only take clips
    Instagram has already posted;
  - posts that are already live are reported, never deleted automatically.
- Any claim or block is a signal to review the source's rights, not only the one video. Do not repost
  blocked material.

## 5. Credentials
- OAuth with local callback servers and a random `state` check.
- Long-lived tokens are encrypted with Windows DPAPI, readable only by the same Windows user.
- Secrets are entered through masked prompts and never printed or logged; error messages strip URLs that could
  carry tokens.

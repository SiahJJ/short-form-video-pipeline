# Autonomous short-form video pipeline (Clipping)

[![tests](https://github.com/SiahJJ/short-form-video-pipeline/actions/workflows/tests.yml/badge.svg)](https://github.com/SiahJJ/short-form-video-pipeline/actions/workflows/tests.yml)

A self-hosted system that turns long videos into vertical shorts with AI, writes captions and hashtags, and
publishes to **Instagram Reels, YouTube Shorts, TikTok and Facebook Reels**,
unattended, on one Windows PC with a consumer GPU.

> Runs unattended on scheduled tasks, waking the PC for its work · transcription and clip picking run locally;
> some writing steps use a hosted model, with fallbacks

The clip cutter at the centre is built on [Steezy-code/clipper](https://github.com/Steezy-code/clipper) (MIT).
This repository shows the parts built around it.

## Use and scope

- Intended for footage you own, have licensed, or have permission to use. You are responsible for that: the licence
  check in this project covers videos found through trend discovery, **not** sources you configure by hand.
- Downloading from or posting to a platform is subject to that platform's terms. Check them before you use any part.
- This is a personal project and a collection of building blocks, not a security-reviewed or compliance-certified
  product. Views are my own.

## What it does

```mermaid
flowchart LR
    A[Configured sources<br/>YouTube API] --> C
    B[Google Trends<br/>topic discovery] --> R[Rights gate<br/>CC-BY / attested]
    R --> C[Download<br/>yt-dlp, size + live caps]
    C --> D[AI Clipper]
    subgraph D[AI Clipper]
      D1[Transcribe<br/>faster-whisper] --> D2[Pick moments<br/>local LLM + signals]
      D2 --> D3[Reframe 9:16<br/>face / motion tracking]
      D3 --> D4[Karaoke captions<br/>NVENC encode]
    end
    D --> E[Metadata engine<br/>hooks, niche hashtags, EN/ES]
    E --> F1[Instagram Reels API]
    E --> F2[YouTube Data API]
    E --> F3[TikTok Content API]
    F1 --> F4[Facebook Reels roll-over]
    G[Storage guardian] -.keeps disk healthy.- C
    H[Dashboard] -.status.- F1 & F2 & F3 & F4
```

## Highlights

| Area | What's interesting |
|---|---|
| **Clip selection** | A local LLM (Qwen3 via Ollama) ranks transcript moments. Free signals nudge the scores: YouTube's "most replayed" heatmap, audio energy peaks, and scene-cut snapping so clips don't open mid-shot. |
| **Reframing** | YuNet face tracking with two-pass EMA smoothing for talking heads; a motion-based tracker prototype for sports (optical flow, camera-pan compensation, scene-cut reset). |
| **Metadata** | A hashtag engine builds candidates from titles, YouTube tags, transcripts, visual evidence and Google Trends. It detects the clip's niche (gaming, news, tennis, trading…) and guarantees that community's tags. Spanish sources get bilingual hooks with a grounding check that rejects words not supported by the source. |
| **Publishing safety** | Idempotent ledgers per platform. An upload whose outcome is uncertain is **never retried automatically** (no double posts). Cadence gates follow each platform's limits (Instagram 50 per 24 h, Facebook 30 per 24 h, YouTube daily quota), with an end-of-day burst to use the unused allowance. |
| **Content policy** | Videos found through trend discovery need a Creative Commons licence (checked through the YouTube API) or recorded creator permission before they are clipped. A publication cutoff date and language and shopping/ads filters apply before posting. Sources configured by hand are not licence-checked. |
| **Daily targets** | A PC that sleeps still has to hit its numbers: fixed 24 h blocks, a shorter gap while behind, and wake-up catch-up runs that post what is missing, without exceeding the platform's rolling cap. |
| **Reliability** | Windows Task Scheduler with hidden launchers, single-instance locks, watchdogs, and a storage guardian. The guardian deletes only what every platform has confirmed, hard-links duplicate sources, and pauses downloads below a free-space floor. |
| **Security** | OAuth tokens are encrypted at rest with Windows DPAPI. Secrets are entered through masked prompts and are kept out of logs by design. Logins use local callback servers with state checks. |
| **Observability** | A read-only dashboard (Python, stdlib HTTP) shows queues, last posts, cadence, storage and scheduled-task health. |

## Tech stack
Python · Node.js · PowerShell · FFmpeg (NVENC) · OpenCV · faster-whisper · Ollama (Qwen3, Qwen3-VL) ·
SQLite · yt-dlp · Instagram Graph API · YouTube Data API v3 · TikTok Content Posting API ·
Facebook Graph API (Reels) · Google Trends · Windows Task Scheduler / DPAPI

## Code

The modules below are extracted from the production system and generalised: no machine paths, account IDs or
credentials. Each is covered by tests.

| Module | What it shows |
|---|---|
| [`src/clip_signals/signals.py`](src/clip_signals/signals.py) | Scoring clips with free evidence: YouTube "most replayed" heatmap, audio-energy z-scores, scene-cut snapping |
| [`src/metadata/hashtags.py`](src/metadata/hashtags.py) | Tag hygiene (accent folding, no glued franchise tags, no dangling phrases), niche detection, guaranteed community tags |
| [`src/metadata/hooks.py`](src/metadata/hooks.py) | Bilingual LLM caption hooks with a **grounding check** that rejects invented facts, then retries or gives up |
| [`src/publishing/ledger.py`](src/publishing/ledger.py) | Ledger-first idempotent publishing: a lost publish answer becomes `uncertain` and is never auto-retried |
| [`src/publishing/cadence.py`](src/publishing/cadence.py) | Posting under a rolling 24 h cap: even pace, backlog gaps, end-of-day burst |
| [`src/publishing/daily_quota.py`](src/publishing/daily_quota.py) | Meeting a daily target on a machine that sleeps: fixed blocks, catch-up pacing, failure pause |
| [`src/publishing/facebook_reels.py`](src/publishing/facebook_reels.py) | Facebook Reels Graph API client (start → binary upload → finish → poll) |
| [`src/publishing/secret_store.py`](src/publishing/secret_store.py) | OAuth tokens encrypted at rest with Windows DPAPI |
| [`src/storage/guardian.py`](src/storage/guardian.py) | Rule-ordered disk cleanup that only deletes what every consumer has confirmed; aborts on unknown state |
| [`src/storage/dedupe.py`](src/storage/dedupe.py) | Atomic hard-link dedupe: duplicate multi-GB sources stored once |
| [`src/ranking/priority.py`](src/ranking/priority.py) | Per-platform prioritisation: YouTube best-score-first with peak-hour `publishAt`, Instagram priority with trend, staleness and a shrunk creator-performance bonus |
| [`src/analytics/performance.py`](src/analytics/performance.py) | Performance loop: fixed-age metric snapshots, log-lift vs platform median, shrunk per-factor effects, creator bonus and best posting hours |
| [`src/reframe/motion_reframe.py`](src/reframe/motion_reframe.py) | Sports 16:9 → 9:16 reframing prototype: optical flow with camera-pan compensation, cut detection, camera-operator smoothing |
| [`src/dashboard/helper_server.py`](src/dashboard/helper_server.py) | Phone helper for TikTok inbox drafts: caption copy, range-streamed previews, CSRF-guarded "mark posted" |
| [`ops/`](ops) | Wake-capable hidden scheduled tasks, stay-awake wrapper, edge-triggered email alerts, backup archiver |

```bash
pip install numpy pytest
python -m pytest -q
```

## Guides
- [architecture.md](docs/architecture.md): components, data flow, state
- [operations.md](docs/operations.md): **work windows (PC awake ~8 h/day instead of 24), keeping the disk from filling up, notifications**
- [remote-access-tailscale.md](docs/remote-access-tailscale.md): **public video URLs with Tailscale Funnel, a private phone dashboard with Tailscale Serve**
- [tiktok-helper.md](docs/tiktok-helper.md): **TikTok inbox uploads and the phone helper for captions**
- [prioritization.md](docs/prioritization.md): **how the AI score, trends and past performance decide what posts where, first**
- [publishing-safety.md](docs/publishing-safety.md): ledgers, idempotency, cadence, content gates
- [lessons-learned.md](docs/lessons-learned.md): real incidents and the fixes that stop them recurring

All examples use placeholders (`<host>.<tailnet>.ts.net`, `<sender address>`, `<pipeline folder>`).

Credentials, account data and media are excluded from this repository (see `.gitignore`).

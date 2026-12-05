# Purana Kathalu: automated Telugu mythology reels

One reel a day, fully automated, zero cost.

| Step | Who / what | Cost |
|---|---|---|
| Pick a timely story, write the Telugu script and image prompts, learn from stats | Claude scheduled task (your subscription), following `CLAUDE_DAILY.md` | included |
| AI video clips | Open-source LTX-Video on Kaggle's free GPU (30 h/week), via `bot/animate.py` | free |
| AI images | Cloudflare Workers AI free tier, else Pollinations, else drawn mandala art | free |
| Telugu voiceover | Microsoft Edge neural voice `te-IN-MohanNeural` via `edge-tts` | free |
| Background music | Synthesized tanpura drone (`bot/music.py`), copyright-free | free |
| Render 1080x1920 reel with captions | `bot/render.py` + ffmpeg on GitHub Actions | free |
| Post at 18:47 IST + pull insights | Official Instagram API (`bot/publish.py`, `bot/insights.py`) | free |

## One-time setup

### 1. Instagram
1. Create the account, then go to Settings → Account type and tools → **Switch to professional account → Creator**.
2. Fill in the bio and profile picture. The posts carry Instagram's "AI info" label automatically (`is_ai_generated`).

### 2. Meta app and token (about 10 minutes)
1. Go to https://developers.facebook.com → My Apps → **Create app**. Use case: **"Manage messaging & content on Instagram"**. Business portfolio: none is fine.
2. In the app, open **Instagram → API setup with Instagram login**.
3. Under **App roles → Roles**, add your Instagram account as an **Instagram Tester**. Then, in the Instagram app, go to Settings → Website permissions → Apps and websites → Tester invites → **Accept**.
4. Back in **API setup → Generate access tokens**, click **Add account**, log in to the page's Instagram account and allow the permissions:
   `instagram_business_basic`, `instagram_business_content_publish`, `instagram_business_manage_insights`.
5. Copy the **access token** shown. It is long-lived (60 days), and the weekly refresh workflow keeps it alive.
   The app can stay in Development mode, since it only posts to your own account.

### 3. GitHub repository secrets
In the repo, go to Settings → Secrets and variables → Actions → **New repository secret**:

| Secret | Required | Value |
|---|---|---|
| `IG_ACCESS_TOKEN` | yes | token from step 2.5 |
| `GH_PAT` | yes, for auto-refresh | GitHub → Settings → Developer settings → Fine-grained token, this repo only, permission **Secrets: Read and write** |
| `CF_ACCOUNT_ID`, `CF_API_TOKEN` | recommended | Cloudflare dashboard → Workers AI → "Use REST API" (free tier, no card) |
| `KAGGLE_USERNAME`, `KAGGLE_KEY` | for AI video | kaggle.com (free; verify your phone in Settings) → Settings → API → Create New Token |

### 4. First run (preview)
Every push of an episode runs **Prepare** automatically. Open the repo's **Releases** page → `work-<date>` → `preview-<date>.mp4`.
After adding new secrets (e.g. Kaggle), go to Actions → Prepare → Run workflow with "redo" ticked. When you're happy, the daily schedule takes over. To post right away, run the workflow with "preview only" unticked.

## Daily flow
- Morning: the Claude scheduled task writes `episodes/<date>.json` for the next days and pushes it.
- On push, **Prepare** makes the images, voice and AI video clips, and puts a preview on the `work-<date>` release page (watchable on your phone).
- 18:47 IST: Actions renders, hosts the mp4 on a GitHub Release (old ones auto-deleted), posts it, and saves stats to `data/`.
- If Claude ever misses a day, the oldest unposted episode is used.

## Local test
```bash
pip install -r requirements.txt   # plus ffmpeg and libraqm
python -m bot.render episodes/2026-12-07.json --offline   # no network: art fallback, silent voice
python -m bot.publish episodes/2026-12-07.json --url https://x/y.mp4 --dry-run
```

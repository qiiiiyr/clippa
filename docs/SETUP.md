# One-time setup

You connect the clipping bot to the accounts it posts to and to the AI services it uses, then test. Done once.
This mirrors the setup of the Cutaway / Bongkar Pasang repo: keys live in GitHub, GitHub Actions does the work, you approve.

**Golden rule:** keys and tokens go only into GitHub (Settings → Secrets and variables → Actions → **Repository
secrets**), never into a chat or a screenshot.

| Part | What you get | Secrets |
|---|---|---|
| 1. AI keys (optional) | better cuts and titles, faster captions | `ANTHROPIC_API_KEY`, `OPENAI_API_KEY` |
| 2. Sources | niche scan and where clips are cut from | `TWITCH_CLIENT_ID`, `TWITCH_CLIENT_SECRET`, optional `YTDLP_COOKIES` |
| 3. YouTube (Shorts) | upload | `YT_CLIENT_ID`, `YT_CLIENT_SECRET`, `YT_REFRESH_TOKEN` |
| 4. GitHub settings and tests | go live | variables `PRIVACY` (delete it to post publicly), `POSTING=off` (pause) |

## 1. AI keys (optional: skip for the free version)

Both keys are optional. With neither, the bot is free: it keeps the moment viewers clipped, uses the source's own title
plus the niche as a hashtag, and makes captions with open-source Whisper on the GitHub machine (slower, a little less
accurate). Add a key later to upgrade that step.

1. Claude (better cuts and titles): <https://console.anthropic.com> → API Keys → create a key for this bot only, add a
   small credit and set a monthly spend limit. Save as `ANTHROPIC_API_KEY`.
2. Transcription (faster, more accurate captions): <https://platform.openai.com> → API keys. Save as `OPENAI_API_KEY`.
3. Optional repository **variables** (not secrets); the defaults are shown: `CLIP_MODEL=claude-opus-5-5`,
   `CLIP_EFFORT=xhigh` (one call per clip picks the cut and writes title, description and hashtags),
   `WHISPER_MODEL=whisper-1`, `CLIP_MIN_SECONDS=15`, `CLIP_MAX_SECONDS=60`, `CLIPS_PER_RUN=3`, `CLIPS_PER_NICHE=1`, `CLIP_LANGUAGE=en`, `MIN_CLIP_VIEWS=5000`, `TOP_CHANNELS=5`, `SKIP_NICHES=Just Chatting` (comma-separated; `none` to clip everything).

## 2. Sources

- **Twitch:** <https://dev.twitch.tv/console> → Register Your Application (category "Application Integration",
  redirect `http://localhost`) → copy the Client ID and a new Client Secret into `TWITCH_CLIENT_ID` and
  `TWITCH_CLIENT_SECRET`. Needed for every run: the niche scan reads the top 100 clips of the week in each of the 20 biggest Twitch categories.
- **`sources.json`:** the channels clips are cut from. `"twitch"` takes channel logins and `"youtube"` takes
  @handles (`"@IShowSpeed"`). It starts with big English streamers: ishowspeed, kaicenat, xqc, ludwig, ninja and
  caseoh_ on Twitch, and @IShowSpeed on YouTube (YouTube downloads need the `YTDLP_COOKIES` secret, see below).
  On top of your list the bot adds the most viewed channel of each of the top niches from that week's scan (English
  only; `TOP_CHANNELS`, default 5), so a run has the big streamers and also other games, even when the big streamers
  all play the same one. Leave `"twitch"` empty to use only those.
- **Order and language:** moments with no game attached (every YouTube video, and Twitch clips of a game outside
  the scan's top 20) come first, so iShowSpeed's videos get a clip a day. The bot also listens: if the clip is spoken
  in another language than `CLIP_LANGUAGE` (Twitch's language tag is the streamer's own setting and can be wrong), it
  is skipped and remembered. When the caption model is not sure what it heard (little speech, music) the clip is kept.
- **3 clips a day:** the workflow runs once a day (14:17 UTC) and posts up to `CLIPS_PER_RUN=3` clips. It first takes
  at most one clip per game (`CLIPS_PER_NICHE`, default 1) and, if that is short of 3, a second clip from the same
  game. Only moments with at least 5,000 views count, so on a very quiet day it can post fewer than 3; the run log
  says why. Just Chatting is skipped (mostly suggestive streams that get Shorts age-restricted). Titles with sexual
  words, strong swearing or slurs are skipped, chat commands like `!cam2` are removed from titles, and a junk title
  such as "111" or "lol" becomes "<channel> <game> moment". Three uploads use about 4,800 of YouTube's 10,000 daily
  quota units. Check that the channels allow clipping.
- **YouTube downloads:** `yt-dlp`, no key. YouTube often blocks cloud machines with "Sign in to confirm you're not a
  bot". Fix: in a private browser window sign in with a spare Google account, export youtube.com cookies with a
  "cookies.txt" extension, and paste the whole file into the secret `YTDLP_COOKIES`.
- **Rights:** only add channels that agreed to be clipped (or your own). Every clip credits the source in the
  description. Un-permitted re-uploads get claimed or struck and can end the account.

## 3. YouTube (Shorts)

1. Sign in to YouTube and create the channel for the clips.
2. <https://console.cloud.google.com> → new project → enable **YouTube Data API v3** and **YouTube Analytics API**.
3. OAuth consent screen: External. Publishing needs three links on an authorised domain; turn on GitHub Pages
   (Settings → Pages → `main` / `/docs`) and use: home page `https://qiiiiyr.github.io/clippa/`, privacy policy
   `https://qiiiiyr.github.io/clippa/privacy.html`, terms `https://qiiiiyr.github.io/clippa/terms.html`, authorised
   domain `qiiiiyr.github.io`. Then press **Publish app** (in "Testing" the login
   expires every 7 days). Credentials → OAuth client ID → Web application, redirect URI
   `https://developers.google.com/oauthplayground`. Save `YT_CLIENT_ID`, `YT_CLIENT_SECRET`.
4. <https://developers.google.com/oauthplayground> → gear → "Use your own OAuth credentials" → scopes
   `https://www.googleapis.com/auth/youtube` (it covers uploading and changing a video's visibility, which the
   **publish** workflow needs)
   → authorize with the clips channel → exchange the code → copy the **refresh token** into `YT_REFRESH_TOKEN`.
5. New API projects may be forced to private until YouTube audits them: <https://support.google.com/youtube/contact/yt_api_form>.
6. Quota: 10,000 units a day and each upload costs about 1,600, so keep `CLIPS_PER_RUN` at 6 or less. Without
   `YT_REFRESH_TOKEN` the bot still scans and renders clips but uploads nothing.

## Later: TikTok and Instagram

Register an app at <https://developers.tiktok.com>, add the Content Posting API, and complete its audit. Until the audit
passes, uploads are private only, so start with YouTube.

## 4. GitHub settings and tests

1. Settings → General → `main` is the default branch.
2. Settings → Actions → General → Workflow permissions **Read and write**, and tick "Allow GitHub Actions to create
   and approve pull requests".
3. Add the secrets from parts 1-3 (part 1 is optional).
4. **Dry run:** add channels to `sources.json`, then Actions → **clip** → Run workflow with dry run ticked. The log
   shows the most viewed niches; `data/scan.json` (committed by the run) has the full ranking and each niche's top
   clips. Download the **clips** artifact: one `.mp4` and `.json` per clip. Check captions, crop and the first 3 seconds.
5. **First real post:** set the variable `PRIVACY=private`, run **clip** with dry run unticked, check the uploads.
6. **Publish private clips:** Actions → **publish** → Run workflow. It makes every clip the bot posted as private public
   (needs the `youtube` scope above; with an upload-only login it stops and says so).
7. **Go live:** the daily run posts up to 3 clips by itself. While the variable `PRIVACY=private` exists they go up
   as private videos; delete `PRIVACY` (or set it to `public`) to post publicly. Set the variable `POSTING=off` to
   pause the daily run. `data/seen.json` remembers clipped moments so nothing is posted twice.

7. **Dashboard (optional):** every run rewrites `docs/index.html` (niche ranking, latest clips, counts). To see it online:
   Settings → Pages → Deploy from a branch → `main` / `/docs`.

## If something fails

| Message | Meaning and fix |
|---|---|
| `Sign in to confirm you're not a bot` (yt-dlp) | YouTube blocked the runner. Add the `YTDLP_COOKIES` secret (part 2) or use a self-hosted runner. |
| `0 clip(s)` | No new moments: add channels to `sources.json`, or their VODs are subscriber-only. |
| `invalid_grant` (YouTube) | Refresh token expired. Publish the app, then redo the token. |
| Claude `429` or spend limit | Raise the limit in the Anthropic console or lower `CLIP_EFFORT`. |

## Channel art

`brand/profile.png` (800 x 800, shown as a circle) and `brand/banner.png` (2560 x 1440, the important part sits in
the centre 1546 x 423 that every device shows). The profile picture has a thumbs-up badge, the banner the tagline "All the hype. None of the hours." (set in Inter; the name is on neither). The tagline sits inside the safe area, so it is never cropped. In YouTube Studio: Customization → Branding →
upload them. `brand/*.svg` are the editable sources.

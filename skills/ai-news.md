# AI News YouTube Video Pipeline

Automate the full pipeline: news collection, script generation, slide creation, video build, and YouTube upload.

**Format (updated 2026-07-16):** The pipeline now produces **per-topic Shorts only** — one 9:16 video per news article (top 3 articles/day, 40-75s each, Ken Burns motion, hook titles). The 16:9 daily digest is DISABLED (`config.json` → `pipeline.daily_video_enabled: false`). Target audience: **AI-beginner adults** (ポンテ character and friendly tone retained). Rollback: set `pipeline.daily_video_enabled: true` + `shorts.per_topic: false` for the old digest behavior.

## Instructions

All commands MUST run with working directory `C:/02.Claude_Agent/912-plan/`.

**Build flow (updated 2026-10-23):** the pipeline now self-checks before you review. Script is generated only for the top N articles → only the broken fields are repaired (no full regeneration) → a separate fact-check LLM compares title/serif/points with the source and auto-fixes clear errors → videos are built → `state/review_DATE.md` collects everything you need to review in one file → `upload_shorts` refuses to upload if the preflight has a FAIL. Your job is to read the review file, decide fixes, and apply them with one command.

**Seamless mode (user decision 2026-11-06 — always follow):** do NOT present A/B/C options and do NOT ask for upload approval. The flow is always: build → review (Step 3) → **apply every fix you found (= option A) automatically** (Step 4) → re-check the new review file → **upload as private automatically** (Step 8) → report. The upload is private; the user presses "公開" in YouTube Studio themselves (user decision 2026-11-06: 「非公開で上げて、公開は手動」). Stop and ask the user only when: the date was already uploaded (check `state/upload_log.json` / `state/old` first), the pipeline fails, the script is `fallback`, `review_apply.py` still reports a FAIL after one retry, or a fix needs information you cannot verify (say so instead of guessing).

### Step 1: Determine date

If the user specified a date, use it in YYYYMMDD format.
Otherwise, get today's date in JST (OS-timezone independent):
```
python -c "from datetime import datetime, timedelta, timezone; print(datetime.now(timezone(timedelta(hours=9))).strftime('%Y%m%d'))"
```
Store the result as DATE for all subsequent steps.
Note: `--date` can also be omitted entirely — `orchestrator.py` defaults to today in JST (`today_jst()`).

### Step 2: Run pipeline (without upload)

```
cd C:/02.Claude_Agent/912-plan && python orchestrator.py --date DATE --skip-upload --force
```

Run it in the background (10-20 minutes). Phases: collect → script → slides_shorts → video_shorts. If it fails, show the full error output and stop.

What happens automatically (no manual step needed):
- **Voice = Gemini TTS** (`tts.provider: "gemini"`, voice `Leda` with a soft/gentle style since 2026-12-11 (before: `Kore`), model `gemini-3.8-flash-tts`; module `gemini_tts.py`, registered into the 911-plan engine at runtime). The API key (`.gemini_api_key`) is checked before the video phase. Audio is cached in `state/tts_cache/` by (model, voice, style, text), so rebuilding after ruby edits only re-synthesizes changed serifs. Free tier = 10 TTS requests/day (one per slide, 6 per day for 3 Shorts) — if the run stops with "Gemini TTS の上限に達しました", either enable billing in AI Studio or wait; never mix voices. Rollback to VOICEVOX: set `tts.provider` to `"voicevox"` (speaker 14 settings are kept).
- (VOICEVOX only) **VOICEVOX** is started headless if it is not running (`orchestrator.ensure_voicevox`; engine path `tts.options.engine_path`, default `C:\Users\zunov\AppData\Local\Programs\VOICEVOX\vv-engine\run.exe`). Only if the pipeline fails with "VOICEVOX did not start", start it manually: `Start-Process -FilePath "<engine>" -ArgumentList "--host","127.0.0.1","--port","50021" -WindowStyle Hidden`.
- News: past 7 days deduplicated against the ledger `state/seen_topics.json` (rebuilt each run from `news_*.json` in `state` and `state/old` plus `upload_log.json`; never delete it) — by URL and by **same story from another outlet** (LLM judge, title-similarity fallback). Cross-outlet duplicates clustered, max 2 per source, full text summarized into `summary_ja_long` / `facts`. Articles with under 200 chars of material (no body, e.g. openai.com blocks bots) are skipped and replaced by the next one. Per-feed counts are in `pipeline_DATE.json` → `feed_stats`; collect problems (dead feed, clustering failed, fewer than top_n) show up as `収集:` WARNs in the review file.
- Script: only the top `shorts.topics_per_day` articles. Length/format problems (title 15-24 chars, no reading parentheses and no 【】 in titles, exactly 3 points, serif caps) are repaired **field by field**; a repair is only accepted if it does not make that article worse.
- Fact check (`script.factcheck`): a separate verifier (temperature 0) compares hook_title / intro / explanation / insight / points with `summary_ja_long` / `facts` and the article body (`full_text`, since 2026-12-11; one article per call). Clear errors (`severity: error`) with a valid fix are applied and re-checked (max 2 rounds); `minor` nitpicks are ignored on purpose (fixing them made titles vague — 2026-10-23). A fix identical to the original text is not applied (it goes to 要確認), and an article whose check call failed appears as 要確認 with an empty field. Results go to `script_meta_DATE.json` → `factcheck` (`ok` / `fixed` / `unresolved` / `error` / `skipped`).
- Review file: `state/review_DATE.md` + preflight summary in `state/pipeline_DATE.json` → `preflight`.

### Step 3: Review — read `state/review_DATE.md`

Read `C:/02.Claude_Agent/912-plan/state/review_DATE.md` (one file: YouTube title per topic, on-screen points, serif, source summary + facts, fact-check fixes and 要確認 items, video length, caption status, preflight results). Regenerate it any time with `PYTHONIOENCODING=utf-8 python review_report.py DATE`.

Check (and later report) the following — do not stop to ask between steps:
1. **Preflight**: list every FAIL (blocks upload) and WARN. Typical WARNs: `元記事にない数字` (a number in title/points/serif that is not in the source — check it), `題名が途中で切れている疑い`, `画面の要点が3個でない`, `事実確認の未解決`, `金額の桁ずれの疑い（英語原文と比較）` (a dollar amount that is exactly 10/100/1000x smaller than the English original, e.g. `$740 billion` written as `740億ドル` — always fix it; since 2026-11-01 the collector auto-corrects these in summaries/facts and lists them in the review file as `金額の桁を英語原文に合わせて自動修正`), `画面から文字がはみ出している` (text on a slide runs past the screen or its card edge — detected while the slides are rendered and saved to `state/slide_overflow_DATE.json`, since 2026-11-09; shorten that point/title via Step 4 so it fits, then confirm the WARN is gone; if it persists, look at the slide PNG in `state/images_shorts/`).
2. **Fact-check result**: show what was auto-fixed (before → after) so the user knows the titles changed, and every 要確認 item with its suggestion.
3. **Your own check** — the verifier is an LLM and can miss things, so still read each topic's title / points / serif against the source facts yourself. Watch for: **hook titles that end mid-word or are not a complete statement** (e.g. `…で首`, `…立ち上`; the preflight only catches particle endings — propose a fixed version ≤26 chars), number-target swaps ("500万行を分析し493件" → "500万行のバグ"), research results turned into "治療法" or "実用化", ranges stated as a single value ("数カ月〜1年" → "1年"), limited releases described as generally available, wrong company names, accounting terms mistranslated (negative free cash flow / spending called `赤字`), group totals stated as one company's figure. For large dollar amounts (≥100億ドル) open the English original (WebFetch) and check billion→億 (1 billion = 10億).
4. **Apply all fixes immediately (always option A — no A/B/C question).** Include the verifier's 要確認 suggestions when the source supports them, plus every problem you found yourself. If nothing needs fixing, skip Step 4 and go straight to Step 8.

If `script_meta_DATE.json` has `"source": "fallback"`, the LLM script failed (canned phrases) — show its `error` and offer `python orchestrator.py --date DATE --skip-upload --from script`.

### Step 4: Apply fixes (one command)

Write the fixes to a JSON file in the scratchpad, then run `review_apply.py` — it validates everything first (nothing is written if any item is invalid), backs up to `state/old/*.pre_edit_HHMMSS.*`, applies, rebuilds with `--from slides` (slides, videos, captions), and prints the new review/preflight:

```json
{
  "titles": {"2": "Claudeが隠れた弱点493件を発見"},
  "points": {"1": ["数千AIが脳細胞データを32分で分析", "人間なら数カ月から1年の作業", "アルツハイマー病などの研究に"]},
  "serif":  [{"old": "人間(にんげん)なら1年かかる", "new": "人間なら数カ月から1年かかる"}]
}
```
```
cd C:/02.Claude_Agent/912-plan && PYTHONIOENCODING=utf-8 python review_apply.py DATE <fixes.json>
```
- `titles` / `points`: keys are topic numbers (1-based). Reading parentheses are stripped automatically; titles must be ≤26 chars and must not contain 【】 (rejected).
- `serif.old` must appear **exactly once** in `state/script_DATE.md` — copy it from the file including its ruby, e.g. `人間(にんげん)なら1年`. `serif.new` can be written without kanji ruby (added automatically); keep English readings like `OpenAI(オープンエーアイ)` if you write English words.
- Exit code 2 = fixes rejected (message says why, files untouched) — fix the JSON yourself and rerun (e.g. points must be ≤20 chars each); 1 = rebuilt but preflight still has a FAIL.
- After it succeeds, read the new `state/review_DATE.md` once more (FAIL 0 / your fixes reflected / no new WARN) and continue to Step 8 without asking.

### Step 5: Ruby (furigana) review

Check the serif ruby in the review file. Formats: `漢字(ふりがな)`, `挑む(いどむ)`, `English(カタカナ)`. If the user wants a reading fixed, use the same `serif` old/new mechanism in Step 4 (write the corrected ruby explicitly in `new`, e.g. `"new": "脳(のう)データ"` — written ruby is kept as-is, only unannotated kanji get auto ruby), or edit `state/script_DATE.md` and run `python orchestrator.py --date DATE --skip-upload --from slides`. Ruby edits in `**セリフ**` lines are reflected on slides and burned-in captions; titles inherit serif ruby.

### Step 6: YouTube settings (for reference)

Applied to EACH per-topic Short (the actual titles are already in the review file):
- Title: **never use 【】 labels such as 【衝撃】【速報】【朗報】 (user decision 2026-12-25)**; if the label carries meaning (架空の話, 試算), put it into the sentence instead. `{hook_title} #ai #news #shorts #short #{関連1} #{関連2}` — fixed 4 hashtags + up to `youtube.title_extra_hashtags` (2) related tags: entities from `youtube_uploader._KNOWN_ENTITIES` first, then `_JA_TOPIC_TAGS` found in the hook / article title (e.g. `#ChatGPT #Google`, `#AIエージェント #セキュリティ`). This automates the tags the user used to add by hand in Studio (2026-11-06). Company/service names written in katakana (アマゾン, マイクロソフト, グーグル, メタ, オープンルーター, ハーバード …) are matched via `_JA_ENTITY_PATTERNS` (2026-11-08). If a topic gets no related tag because a name is missing, add the English spelling to `_KNOWN_ENTITIES` and the katakana spelling to `_JA_ENTITY_PATTERNS`. Related tags are dropped from the end if the title would exceed 100 chars. Reading parentheses are stripped from titles at upload as a second safeguard.
- Description: hook + summary (sentence-boundary cut) + 元記事 link + site link, ending `運営： https://surc.online/`. No VOICEVOX credit line, no trailing hashtag line (user decision 2026-07-24).
- Tags: entities + `_JA_TOPIC_TAGS` + adult-beginner base set, max 15, no 小学生/中学生.
- Language ja (title/description language `defaultLanguage` + video language `defaultAudioLanguage`) / Not made for kids / Altered content: No / Paid promotion: No — set explicitly by `videos.update(part=paidProductPlacementDetails)` after upload (the API default alone left the Studio radio unselected; the explicit update makes Studio show 「いいえ、この動画には有料プロモーションは含まれていません」, verified 2026-11-06) / **Privacy: private** (user publishes manually) / Playlist: 今日のAIニュース（初心者向け）.
- Thumbnail: **set in Studio by Step 9** (「動画から選択」→ leftmost frame). The API route (`thumbnails.set`, `youtube.custom_thumbnail`) returns success but has **no effect on Shorts** — Studio keeps its auto frame (verified 2026-11-06), so `custom_thumbnail` is `false`.
- Captions: `state/captions/DATE_topic{i}.srt` attached after upload as a published (non-draft) track (non-fatal; see `caption_set`).
- After upload the settings are read back from the API into `upload_log.json` → `readback` (`default_language`, `audio_language`, `paid_product_placement`, `caption_tracks`). Report anything that is not `ja` / `false` / a non-draft `ja` track.
- **Not automatable via API (done in Step 9 via Chrome):** related video (「関連動画」 — no field in the Video resource/discovery schema), 字幕 ON (the user confirms the track with 「完了」 in the caption editor), and caption certification (「字幕の認定」= never aired on US TV) — the YouTube Data API has no field for it (checked 2026-11-06 in the videos/captions reference). The user sets it on every Short (user request 2026-11-06), so Step 9 selects 「このコンテンツは米国内のテレビで放送されたことはありません。」.

Output files: `output/DATE_shorts_topic1.mp4` … `_topic3.mp4` (slides in `state/images_shorts/`). To eyeball a frame: `ffmpeg -ss 3 -i output/DATE_shorts_topic1.mp4 -frames:v 1 frame.png`. Layout: intro slide = article image + big hook_title; ポイント slide = hook strip + 3 point cards; spoken text burned in as synced ruby captions (rollback: `shorts.burn_captions: false`, old template in `templates/old/pre_captions_20261004/`). Design: each topic video uses one of 3 designs (broadcast / editorial / soft in `templates/variants/<name>/slide_shorts.html`, listed in `shorts.template_variants`), assigned by a date-seeded shuffle so rebuilds keep the same designs; the mapping is saved to `state/ui_variants_DATE.json`. Empty `template_variants` falls back to `templates/slide_shorts.html`. Motion (`video.motion`): since 2026-12-18 `mode: "photo"` — only the article photo (`.hero-img`) zooms slowly inside its frame; text, the source chip, rounded corners and slides without a photo stay still (a viewer commented 「画面動いてる？ 見てて気持ち悪くなる」 on the old whole-screen zoom). The slide renderer writes the layers to `state/images_shorts/motion/` (`slide_N_photo.png`, `slide_N_top.png`, `slide_N.json`); the visible photo area is found by rendering the photo black and white and taking the difference. Rollback to whole-screen zoom: `mode: "full"`.

### Step 7: (removed 2026-11-06) No upload approval question

The user chose seamless mode: upload as **private** without asking (they publish manually in Studio). Never change the privacy to public automatically. If any WARN remains that you could not resolve, still upload privately and list the WARN in the final report so the user sees it before publishing.

### Step 8: Upload (automatic, private)

```
cd C:/02.Claude_Agent/912-plan && python orchestrator.py --date DATE --step upload_shorts
```

The preflight runs first; if it reports a FAIL (title with reading parentheses, title with 【】, missing video, over 3 minutes, title over 100 chars, empty title) the upload is aborted with the reason — fix it via Step 4 and retry. Then all `DATE_shorts_topic*.mp4` are uploaded with their hook titles (`youtube_uploader.upload_topic_shorts()`), results appended to `state/upload_log.json`.

Then run Step 9. Final report (one message, after Step 9): what was fixed (before → after, with source quotes for your own findings), the uploaded titles + URLs, `caption_set` / `readback` per video, the Step 9 result (related video + thumbnail per video, and any Studio channel switch), any remaining WARN, and a reminder that the videos are private and need 「公開」 in Studio. If an upload fails, show the error and ask the user how to proceed.

### Step 9: Studio finishing via Claude in Chrome (user decision 2026-11-06)

The API cannot set these, so do them in the user's Chrome (load the `claude-in-chrome` skill; one new tab; close it at the end). **Fast path (since 2026-12-11): `tools/studio_finish.js`** — open the edit URL, then run the whole file with `javascript_tool` after replacing `__RELATED__` with the start of the related video's title and `__PART__` with the part to run (and `HAS_CAPTIONS` if `caption_set` is false). **Since 2026-12-20 run it twice per video in one `browser_batch`: navigate → `PART="main"` (related video → thumbnail (leftmost frame) → 字幕の認定 → 有料プロモーション check → 保存) → `PART="captions"` (字幕 「完了」 — done after the page is saved, unlike the manual order below; the caption track is published separately from the page save).** One call for everything (`"all"`) can pass the tool's 45-second limit (「Runtime.evaluate timed out」; the script may still finish in the page — read the page state before retrying). The captions part waits until the caption text has loaded before pressing 「完了」: pressed too early, Studio refuses with 「空の字幕を公開することはできません」 (seen on 20261219 topic1; the published track was not changed) — the script then presses キャンセル and returns an error. Each call returns a JSON log (`ok`, `part`, `steps`, `related`, `cert`, `toast`, `paidBefore` / `paidAfter`, `languages`; captions: `cueCount`, `captionToast`, `captionsDone`). Verified on the three 20261211 videos; the two-part way on the six 20261219/20261220 videos and the three 20261221 videos. The caption editor is found as the dialog that contains the 「完了」 button (`#publish-button`): Studio's dialogs may not carry an `opened` attribute (only the property), so searching by attribute found nothing on 20261221. After finishing, `captions.list` shows two `ja` tracks per video: ours (`standard`) and YouTube's automatic one (`asr`) — that is normal. If it returns `error` or `ok: false`, reload the page and do only the missing steps by hand as listed below. Never click `#overflow-menu-button` — that is the page menu with 「削除」, not the thumbnail menu. **Studio layout change (2026-12-17):** the thumbnail box now shows 「ファイルをアップロード」 on click; the frame picker opens from the small icon button `button[aria-label="動画から選択"]` at the top right of the thumbnail (the script tries it first and falls back to the old `#select-button`). The frame dialog 「動画からフレームを選択」 still has options 「自動生成サムネイル 1〜3」 and 「完了」. Manual steps, for each uploaded topic i of DATE (video ids from `state/upload_log.json`):
1. Open `https://studio.youtube.com/video/<id>/edit`, wait ~4 s.
1a. 有料プロモーション (diagnosed 2026-12-11): right after upload the 「いいえ」 radio **is** selected (`VIDEO_PAID_PRODUCT_PLACEMENT_NO` `aria-checked=true`) and it stayed selected through related video, thumbnail, captions, certification and save on all three 20261211 videos. The unselected state seen on 12-09/12-10 did not reproduce; the script still re-selects 「いいえ」 before saving if it is ever found unselected, and reports `paidFixed`.
2. **関連動画**: click the 「関連動画」 button → in 「特定の動画の選択」 pick **the previous upload day's video with the same topic number** (user decision: 「前日の同じ番号の動画」 = in `upload_log.json`, the entry with the **latest date earlier than DATE** whose `kind` is `shorts_topic{i}` and whose `playlist` is 「今日のAIニュース（初心者向け）」; titles are truncated in the grid, match the start). If no such entry exists, skip this item and say so in the report.
3. **サムネイル**: hover the thumbnail → ⋮ → 「動画から選択」 → click the **leftmost** frame (intro screen: article photo + big hook title) → 「完了」.
3a. **字幕 ON**: in the right panel click the pencil of 「字幕」 → the 日本語 caption editor opens (our uploaded SRT) → click 「完了」 (not 「ドラフトを保存」). Do not edit the text. If the video has no caption track (`caption_set: false`), skip this item and report it.
3b. **字幕の認定**: click 「すべて表示」 → section 「言語とキャプションの認定」 → dropdown 「字幕の認定」 (default 「なし」) → choose 「このコンテンツは米国内のテレビで放送されたことはありません。」. Also check 「動画の言語」 and 「タイトルと説明の言語」 both show 日本語.
4. Click 「保存」 and confirm the toast 「変更を保存しました」.
5. After saving, check (same 「すべて表示」 area): 有料プロモーション shows 「いいえ、この動画には有料プロモーションは含まれていません」 selected — if not, select it and save again.

**Robustness tips (learned 2026-11-08):**
- **Screenshots may time out** (「Page.captureScreenshot timed out」, especially while the frame picker or caption editor is open). Do not retry screenshots in a loop — operate by element instead: `find` returns refs such as option 「自動生成サムネイル 1」 (= leftmost frame), the frame dialog's 「完了」, the caption editor's 「完了」 (not 「ドラフトを保存」), 「すべて表示」, 「字幕の認定」 and the top 「保存」 button. The 字幕 pencil can be opened with `javascript_tool`: `document.querySelector('#subtitles-editor-link').click()`. Read results from the page instead of the screen: toasts via `tp-yt-paper-toast` text (「日本語の字幕を公開しました」 / 「変更を保存しました」), the 有料プロモーション radios via `[role=radio]` `aria-checked`, and the select values via `ytcp-form-select` text.
- **Wrong channel → edit page shows only 「エラーが発生しました。」** (learned 2026-11-09): the user's Chrome may have Studio open on another channel (e.g. the personal 「ryota kaneda」). Open `https://studio.youtube.com/`, note the current channel name, click the top-right avatar → 「アカウントを切り替える」 → choose **「サーコミュ」 (@surcom)** — the channel the API uploads to (`channels.list(mine=True)`). Reopen the edit URL and confirm the 「関連動画」 button is present (if Studio was already on サーコミュ, no switch is needed). Do the finishing for **all** videos first, then **switch back to the channel that was active before** the same way (never switch back in the middle), and mention both switches in the report.
- **Related video not in the grid**: the picker shows only recent videos and may also list other channels' items. If the wanted title is missing, type a distinctive part of it (e.g. 「利益最大化」) into the dialog's 「自分の動画を検索」 box, wait ~3 s, then pick the option whose name starts with that title.
- **Verify after saving**: if the save button looks stuck or hidden 「エラーが発生しました」 text appears (these are invisible template elements — check `offsetParent`), reload the edit page and read the values back. The final thumbnail can be checked outside the browser: `videos.list(part=snippet)` → `thumbnails.high.url`, download it and look at it (it must show the intro screen with the big title).

Never touch 公開設定 (the user publishes; a video may already be public if the user published it in the meantime — leave it). If Studio's layout differs or a step fails twice, stop, report which video/step, and leave the rest for the user (list the related-video titles to pick).

## Ponte character assets

Character images are in `C:/02.Claude_Agent/912-plan/assets/ponte/`.

| File | Usage | Source |
|---|---|---|
| `ponte_normal.png` | Opening, index, news slides (default) | `ponte.png` + antenna ball from `表情バリエーション.png` |
| `ponte_surprised.png` | News slides (surprising topics) | Extracted from `表情バリエーション.png` |
| `ponte_thinking.png` | News slides (analytical topics) | Extracted from `表情バリエーション.png` |
| `ponte_clumsy.png` | Ending slide | Extracted from `表情バリエーション.png` |

Source files (do not use directly in pipeline):
- `ponte.png` — Full character (normal expression), antenna ball top slightly cropped
- `表情バリエーション.png` — 4-expression sheet with complete antenna balls
- `ponte_character.png`, `ponte_body.png` etc. — Design references

**Re-extracting images:** If expression PNGs need to be regenerated, extract from `表情バリエーション.png` using flood-fill transparency (scipy.ndimage.label, edge-connected background removal). The antenna ball must include the yellow glow above it — add transparent padding (60px top) to ensure the glow is not clipped. For `ponte_normal.png`, use `ponte.png` as base and composite the complete ball from the sheet.

## Flag reference

| Flag | Purpose |
|---|---|
| `--force` | Reset all phases, re-run from scratch |
| `--shorts` | (Legacy) only relevant when `pipeline.daily_video_enabled: true`; Shorts-only mode ignores it |
| `--skip-upload` | Skip YouTube upload (for review first) |
| `--date YYYYMMDD` | Specify date (default: today) |
| `--step PHASE` | Run a single phase only (e.g. `upload_shorts`) |
| `--from PHASE` | Reset and re-run from a specific phase onward (e.g. `--from slides` re-renders shorts slides + videos) |

## Config quick reference (2026-07 revamp)

| Key | Value | Meaning |
|---|---|---|
| `pipeline.daily_video_enabled` | `false` | 16:9 daily digest disabled (rollback: `true`) |
| `shorts.per_topic` | `true` | 1 news = 1 Short (rollback: `false` = old digest Short) |
| `shorts.topics_per_day` | `3` | How many articles become Shorts |
| `shorts.max_topic_duration_sec` | `75` | Per-video duration budget (warning only) |
| `video.motion.enabled` | `true` | Slow zoom motion |
| `video.motion.mode` / `max_zoom` | `photo` / `1.06` | `photo` = only the article photo moves, text stays still (2026-12-18). `full` = old whole-screen zoom (rollback) |
| `shorts.burn_captions` | `true` | Burned-in synced captions + hook/points layout (rollback: `false`) |
| `script.factcheck.enabled` | `true` | Separate fact-check LLM after script generation (2026-10-23). `false` = skip (review file then says 記録なし) |
| `script.factcheck.auto_fix` | `true` | Apply the verifier's fixes for clear errors. `false` = report only (all findings become 要確認) |
| `llm.claude.model_factcheck` / `via_factcheck` | `claude-sonnet-5-5` / `cli` | Verifier model (2026-12-11). The verifier now also reads the article body (`full_text`, first 6000 chars), checks one article per call, and runs through `claude -p` (the subscription login only allows `claude-haiku-4-5` on the direct API — other models return 429). Adds about 2 min per day. If the CLI call fails, the verifier falls back to the script model. Rollback: delete both keys |
| `tts.provider` / `tts.options.voice` | `gemini` / `Leda` | Voice (Leda + soft/gentle style since 2026-12-11, chosen by the user from 7 samples; before: `Kore` with style `bright, friendly, upbeat news explainer, brisk pace` — restore both values to roll back. The soft style reads about 20% slower). `tts.options.style` = speaking style (English, in speech_metadata — never put instructions in the text, they get read aloud) |
| `youtube.custom_thumbnail` | `false` | API thumbnail upload (`thumbnails.set`). Off since 2026-11-06: it has no effect on Shorts — the thumbnail is picked in Studio (Step 9) |
| `youtube.thumbnail_time_sec` | `0.2` | Which second of the video becomes the thumbnail (before captions appear) |
| `youtube.title_extra_hashtags` | `2` | Related hashtags appended after the fixed 4 (`0` = old behavior without related tags) |
| `tts.credit` | `Google Gemini TTS` | Credit line — since 2026-07-24 only used by the disabled 16:9 daily / digest-Shorts descriptions (removed from per-topic Shorts by user decision) |

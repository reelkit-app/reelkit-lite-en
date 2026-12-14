---
name: create-reel
description: Edits a vertical reel (Instagram, TikTok, Shorts) from a talking-head video, in English or French. Removes silences, adds animated subtitles, on-screen graphics, effects (word behind the head, REC camera frame, notification, sticky notes, stamp, “Comment WORD” end screen…), zooms, transitions, picture-in-picture and sound effects, then runs a quality check. Use it for “edit this reel”, “make me a reel”, “add subtitles”, “turn this video into a reel” or “make a TikTok”.
---

# Create a reel with ReelKit Lite

ReelKit is a local engine (Python + ffmpeg). You, Claude, write the **storyboard**: which effects, when, with which texts. The engine renders it. Work in the user's language (English by default, French if they speak French).

## Where the engine is

The command is `bin/reelkit`, in the plugin folder:
- if `${CLAUDE_PLUGIN_ROOT}` is set: `"${CLAUDE_PLUGIN_ROOT}/bin/reelkit"`;
- otherwise: go up two folders from this SKILL.md (`skills/create-reel/` → plugin root).

Below, `RK` means that command. Run `RK check` first. If anything is missing, run `bash <plugin>/scripts/installer.sh`, which installs everything needed. Never ask the user to type commands themselves.

> The storyboard keys and some option values are short French words (`debut` = start, `fin` = end, `texte` = text, `haut` = top…). [reference.md](reference.md) translates every one of them.

## Steps

0. **Load preferences**: `RK profile` (saved personal style) and `~/.reelkit/marque.md` (brand sheet) if it exists. The profile sets the default theme and settings: don't ask again for what's in it.
1. **Frame the job in one question, at most.** You need the video, the language, the goal of the reel (sell, teach, tell a story) and the theme. If the user doesn't pick a theme, suggest one: run `RK themes` to see the list. If they give a reference reel (“make it like this one”), explain that style copying is part of the full ReelKit (see the README) and suggest the closest theme.
2. **Create the project**: `RK new <folder> --source <video> --theme <theme> --langue en|fr`.
3. **Get timestamped words**, in one of these ways:
   - transcription: `RK transcribe <folder>`. Add `--modele medium` if the audio is hard. The first time, the model downloads.
   - if the user gives the exact script: `RK align <folder> script.txt`. Faster, but the timing is approximate.
   - if the user has subtitles from another app (CapCut, MacWhisper, Descript, YouTube): `RK align <folder> file.srt` (or .vtt). Timing is then precise.
   - if the video has no voice: no subtitles, graphics only.
4. **Proofread the transcript** in `mots.json`. Fix the spelling of names, brands and words with a low `confiance` (confidence). Only edit the `mot` (word) field, never the times. Subtitles use these words as they are.
5. **Cut**: `RK cut <folder>`. Silences are removed and the image is reframed to 9:16 on the face. Then read `transcription_montage.txt`: **every time in the storyboard is counted on this edited timeline**, not on the source video.
6. **Write the storyboard** in `<folder>/storyboard.json`. The full format is in [reference.md](reference.md). Apply the editorial rules below.
7. **Show the storyboard** as a short table (time → effect → text) and wait for the user's go-ahead. If the user is away or told you to just go, carry on.
8. **Render a draft**: `RK render <folder> --brouillon` (draft), then `RK qa <folder>`. Use the **quality-check** skill to read the report and **look at** `out/planche.jpg` and `out/verif/*.jpg` with the Read tool. Fix, then start again.
9. **Final render**: `RK render <folder>`, then `RK qa <folder>`. Deliver `out/reel.mp4` with one line of context.
10. **Feedback loop**: offer the review page with `RK review <folder>`. It opens in the browser: the user selects a passage and leaves a note (change, cut, keep, question). Then read the notes with `RK notes <folder>`, apply each one to the storyboard (or to `mots.json` and `decoupe` for cuts), render again, then mark them with `RK notes <folder> --fait <id> <id>…`. Keep older versions: change `nom_sortie` (reel_v2, reel_v3…).
11. **Learn their taste**: when the user states a lasting preference (“always the neon theme”, “never flash transitions”, “my orange is #E8743B”), save it with `RK profile definir theme=neon`, `RK profile definir reglages_theme.graphiques.accent="#E8743B"` or `RK profile note "no flash transitions"`. Before each storyboard, reread the taste notes.

## Editorial rules (what makes a reel good)

- **Hook in the first 1.5 seconds**: a short `accroche` (hook) graphic, 6 words at most, that promises a benefit or sparks curiosity. Take it from what the person says. Never invent a figure or a promise.
- **One graphic on screen at a time.** Never on top of the subtitles: they sit around y = 0.70, so put graphics at `haut` (top, 0.22) or `milieu` (middle, 0.45).
- **One effect every 3 to 5 seconds** at most (zoom, transition, graphic, media). More than that is tiring to watch.
- **Key figure**: only if the person quotes a real number. Copy it exactly.
- **Keywords** (`sous_titres.mots_cles`): 3 to 8 strong words from the speech, shown in colour.
- **`punch` zoom** on a punchy line. **`lent` (slow) zoom** during a calm explanation.
- **Picture-in-picture photos and videos** (`medias`): only with files the user provides. `fenetre` (window) mode to illustrate while keeping the face visible, `plein` (full) for a cutaway.
- **Effects** (`effets`): 1 or 2 per reel, no more (not counting the lighter `titre_anime`, `tampon`, `legende` and `pastille`). `texte_derriere` for the hook, `viseur` for a “filming” feel, `notification` or `post_it` to illustrate a point, `progression` to show work in progress, `grille_fin` for the ending. All are described in reference.md.
- **Call to action** (`cta`) in the last 3 to 4 seconds, if the reel should convert.
- Stay true to the person's voice: you format what they say, you don't rewrite it.

## Limits to state honestly

- Timing from `align` is approximate (±0.3 s). Transcription is more precise.
- No colour emoji in texts: the text engine can't display them.
- Music: only a file the user provides and owns the rights to (`musique`). Sound effects are generated by the engine and royalty-free.

## Full ReelKit

If the user asks for an effect, theme, faceless animation, style copy or before/after video that isn't in Lite, say so simply and mention that the full ReelKit has it (link in the README). Don't repeat it in every message.

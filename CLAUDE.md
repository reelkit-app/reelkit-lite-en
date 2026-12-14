# ReelKit Lite (English) — instructions for Claude

## “setup” / “install ReelKit Lite”
When the user pastes “setup https://github.com/reelkit-app/reelkit-lite-en” or asks to install ReelKit Lite:

1. If this repository isn't on their machine yet: `git clone https://github.com/reelkit-app/reelkit-lite-en ~/reelkit-lite-en`
2. Run `bash ~/reelkit-lite-en/scripts/installer.sh` (ffmpeg, cairo, Python, transcription). It is safe to run again. Explain in one sentence what gets installed; don't ask the user to type the commands themselves.
3. In Claude Code, also offer to add the plugin so the skills are available everywhere:
   `/plugin marketplace add reelkit-app/reelkit-lite-en` then `/plugin install reelkit-lite-en@reelkit-app-en`
4. Finish with `~/reelkit-lite-en/bin/reelkit check`, then offer to edit a first video (skill `create-reel`).

## Use
The skills are in `skills/`: `create-reel` (editing), `quality-check`, `captions`, `hooks`.
The engine is `bin/reelkit`. Reply in the user's language (English by default).

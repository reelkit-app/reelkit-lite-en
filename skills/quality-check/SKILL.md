---
name: quality-check
description: Quality check of a reel rendered by ReelKit: format, loudness, black frames, Instagram/TikTok safe zone, overlaps, readability, then a visual check of the frames. Use it after every render, or for “check the reel”, “QA” or “check the video”.
---

# Quality check

1. Run `RK qa <project>` (the `RK` engine is `bin/reelkit` at the plugin root). The report is written to `out/qa.json`, with a `statut` (status): `OK`, `A_VERIFIER` (to check) or `ERREUR` (error).
2. **Always look at** `out/planche.jpg` (12 frames of the reel) and every image in `out/verif/`, with the Read tool. The report doesn't see everything. Check that:
   - no text covers the eyes or mouth;
   - texts are readable (enough contrast with the background);
   - nothing is cut off at the edges;
   - the framing keeps the whole head, including during zooms;
   - the spelling is right.
3. Fix it in the storyboard, then render again:

| Problem | Fix |
|---|---|
| Subtitle on 3 lines | lower `sous_titres.mots_par_bloc` or `taille` |
| Graphic outside the safe zone | `position` closer to 0.45, or a smaller `taille` |
| Overlapping graphics | shift `debut`/`fin`: one at a time |
| Graphic touching the subtitles | graphic at `haut` (top), or subtitles at `milieu` (middle) during that passage |
| Text on the face | change `position`, or put the media in a higher `fenetre` (`y`) |
| Loudness outside -17…-11 LUFS | check the source; lower `musique.volume` or `sons_reglages.volume` |
| Black frame | check `decoupe.retirer`, `debut` and `fin` |
| Zoom crops the head | lower `echelle` or `montage.zoom_coupes` |
| Mistranscribed word | fix `mots.json`, then `cut` and `render` |

4. Only deliver if the status is `OK`, or if each remaining warning has been reviewed and can be ignored. In that case, list them in one line.

# ReelKit Lite storyboard reference

File: `<project>/storyboard.json`. All times are in seconds, **on the edited timeline** (after silences are removed: see `transcription_montage.txt`). The only exception: the `decoupe` fields, which are in source time.

## Key glossary (keys stay in French, values below)

| Key | Meaning |
|---|---|
| `langue` | language (`en`, `fr`) |
| `nom_sortie` | output name |
| `decoupe` | cutting: `supprimer_silences` (remove silences), `silence_max`, `marge` (margin), `retirer` (remove ranges), `debut`/`fin` (start/end) |
| `recadrage` | reframing |
| `sous_titres` | subtitles: `activer` (enable), `mots_par_bloc` (words per block), `mots_cles` (keywords), `taille` (size), `couleur_active` (active word colour), `majuscules` (uppercase) |
| `montage` | editing: `zoom_coupes` (zoom on cuts), `transition_coupes`, `toutes_les_n_coupes` (every n cuts) |
| `zooms`, `transitions` | `debut`, `fin`, `echelle` (scale), `t` (time) |
| `graphiques` | graphics: `texte`, `titre` (title), `sous_titre`, `valeur` (value), `suffixe`, `legende` (label), `elements` (items) |
| `medias` | picture-in-picture: `fichier` (file), `mouvement` (motion), `depart` (start offset in the clip) |
| `effets` | effects |
| `sons`, `sons_reglages` | sound effects, sound settings |
| `musique` | music |
| `etalonnage` | colour grade: `contraste`, `saturation`, `chaleur` (warmth), `vignette`, `grain` |
| `debut` / `fin` / `texte` / `couleur` / `police` | start / end / text / colour / font |

```json
{
  "source": "/path/footage.mp4",
  "langue": "en",
  "theme": "impact",
  "nom_sortie": "reel",

  "decoupe": {
    "supprimer_silences": true,
    "silence_max": 0.35,
    "marge": 0.08,
    "retirer": [[12.4, 15.0]],
    "debut": null, "fin": null
  },
  "recadrage": {"mode": "auto"},

  "sous_titres": {
    "activer": true,
    "animation": "pop",
    "mots_par_bloc": 3,
    "position": "bas",
    "mots_cles": ["money", "AI"],
    "taille": 100, "couleur_active": "#FFD43B", "majuscules": true
  },

  "montage": {"zoom_coupes": 1.12, "transition_coupes": "flash", "toutes_les_n_coupes": 3},

  "zooms": [
    {"debut": 4.2, "fin": 6.0, "echelle": 1.3, "type": "punch"},
    {"debut": 10.0, "fin": 16.0, "echelle": 1.15, "type": "lent"}
  ],
  "transitions": [{"t": 8.5, "type": "secousse"}],

  "graphiques": [
    {"type": "accroche", "texte": "3 mistakes killing your reels", "debut": 0.1, "fin": 2.8},
    {"type": "encart", "titre": "Frida Esala", "sous_titre": "Founder", "debut": 3.0, "fin": 7.0},
    {"type": "chiffre", "valeur": 87, "suffixe": " %", "legende": "watch with the sound off", "debut": 9.0, "fin": 12.0},
    {"type": "texte", "texte": "Mistake #1", "position": "haut", "style": "boite", "debut": 13.0, "fin": 15.0},
    {"type": "liste", "titre": "Remember", "elements": ["One idea", "One hook", "One call"], "debut": 30, "fin": 36},
    {"type": "cta", "texte": "Follow", "debut": 52.0, "fin": 56.0},
    {"type": "progression"}
  ],

  "medias": [
    {"fichier": "photo.jpg", "debut": 18.0, "fin": 22.0, "mode": "fenetre", "mouvement": "avant"},
    {"fichier": "broll.mp4", "debut": 25.0, "fin": 28.0, "mode": "plein", "depart": 3.0}
  ],

  "effets": [
    {"type": "texte_derriere", "texte": "No excuses", "debut": 0.2, "fin": 4.5},
    {"type": "viseur", "etapes": [8.0, 12.0], "debut": 5.0, "fin": 15.0},
    {"type": "notification", "app": "My app", "etiquette": "now", "message": "Your video is ready", "debut": 16, "fin": 18},
    {"type": "grille_fin", "texte": "Comment “REEL”", "sous_texte": "and get the guide", "debut": 52, "fin": 56}
  ],
  "sons": [{"t": 14.0, "type": "ding"}],
  "sons_reglages": {"activer": true, "volume": 0.6},
  "musique": {"fichier": "music.mp3", "volume": 0.15},
  "etalonnage": {"contraste": 1.05, "saturation": 1.1, "chaleur": 0.05, "vignette": 0.2, "grain": 0.03}
}
```

## Possible values

| Field | Values |
|---|---|
| `recadrage.mode` | `auto` (frames on the face), `centre`, `flou` (whole horizontal video on a blurred background) |
| `sous_titres.animation` | `pop`, `karaoke` (fill), `surlignage` (highlight), `boite` (coloured box behind the word), `apparition` (word by word), `simple` |
| `sous_titres.position` | `haut` (top), `milieu` (middle), `bas` (bottom), or a number between 0 and 1 (fraction of the height) |
| `sous_titres.eviter_visage` | `true` by default: a block that would cover the face is moved automatically, above or below |
| `zooms[].type` | `punch` (fast, springs back), `lent` (slow, gradual). `"retour": false` to stay zoomed in |
| `transitions[].type` | `flash`, `secousse` (shake), `flou` (whip pan), `zoom`, `glissement` (slide), `balayage` (colour wipe, option `couleur`), `rotation`, `pixel`, `glitch`, `cercle` (iris), `lumiere` (light leak), `noir` (fade to black). Option `duree` (duration) |
| `montage.transition_coupes` | `aucune` (none) or a transition type, applied every `toutes_les_n_coupes` cuts |
| `graphiques[].type` | `accroche` (hook), `texte` (text), `chiffre` (counting number), `encart` (name tag), `liste` (list), `cta`, `progression` (progress bar) |
| `graphiques[].position` | `haut` (0.22), `milieu` (0.45), `bas` (0.62), or a fraction |
| `texte.style` / `accroche.style` | `boite` (accent-colour box), `contour` (outline) |
| `texte.police` | `titre` (title font), `corps` (body font), or the name of a font in `fonts/` |
| `chiffre` | `valeur`, `prefixe`, `suffixe`, `decimales` (decimals), `depart` (counter start value), `legende` (label) |
| `medias[].mode` | `plein` (full screen), `fenetre` (rounded card at the top, adjustable with `y` and `hauteur` (height)) |
| `medias[].mouvement` | `avant` (in), `arriere` (out), `aucun` (none) — slow zoom on photos |
| `sons[].type` | `whoosh`, `pop`, `ding`, `impact`, `clic` (click) |

## Effects (`effets`)

| Effect | What it does | Fields |
|---|---|---|
| `texte_derriere` | Giant title **behind the person** (automatic cut-out). The title rises, then a line slices it and the halves slide apart | `texte`, `fond` (background: `aucun` or `carte`), `couleur`, `couleur_fond`, `position` (0.30), `coupe` (slice, true/false), `police`, `taille`, `sur_titre` (small spaced line above) |
| `titre_anime` | 10 title animations: `rebond`, `vague`, `zoom_flou`, `eclat`, `glissement`, `lettre_a_lettre`, `surligneur`, `masque`, `clignotant`, `decoupe` | `texte`, `animation`, `position`, `taille`, `police`, `couleur`, `couleur_accent`, `majuscules` (uppercase) |
| `tampon` | An ink stamp slams down (“APPROVED”, “SEEN”, “TOP”), with a shake | `texte`, `couleur`, `angle`, `x`, `position` |
| `grille_fin` | “Comment WORD” end screen over a grid of thumbnails that fills up | `texte`, `sous_texte` (subtext), `images` (otherwise: thumbnails from the video), `cases` (cells, 9), `couleur_fond` |
| `legende` | Small widely spaced all-caps caption at the top of the screen | `texte`, `position` |
| `notification` | Notification banner sliding down from the top (icon, app, label, message) | `app`, `etiquette` (label), `message`, `position` |
| `pastille` | Small white pill (“let's go ↓”) that pops in with a bounce | `texte`, `fleche` (arrow), `x`, `position` |
| `post_it` | Taped sticky notes (title + small handwritten line) appearing one after another | `notes` (list of `{titre, texte, couleur}`, 4 max), `position` |
| `viseur` | Camera frame: white corners, blinking “● REC”, an “EFFECT 01” counter that ticks at each step | `etapes` (steps, list of seconds), `etiquette` (label), `depart` (start number), `timecode` (00:00:00:00 counter instead), `mise_au_point` (thin focus frame on the face) |
| `progression` | Dark “Editing in progress…” pill with a rising percentage and a gold bar | `texte`, `depart` (start %), `arrivee` (end %), `position` |

Rules: one effect at a time. An effect is **never** shown at the same time as a graphic in the same place. `texte_derriere` needs a clearly visible person in the frame.

Automatic sound effects: transitions, hook, name tag, number, list items, CTA, media. To turn them off: `"sons_reglages": {"activer": false}`.

> **Full ReelKit**: 133 effects (studio, pop art, glass phone, app windows, social network…), more themes, faceless animations and style copying from a reference reel. See the README.

## Bundled fonts (free licences, commercial use allowed)

Anton, Bebas Neue, Archivo Black, Poppins (Bold, ExtraBold, Black), DM Serif Display (and Italic), Permanent Marker, Space Mono (Regular, Bold).

## Themes

impact, minimal (`RK themes` for the list). Options: `sous_titres.fond_ligne` (band behind the line) with `opacite_fond` (opacity), `sous_titres.halo`, `sous_titres.italique` (italic), `sous_titres.eviter_visage` (false to keep subtitles in place).

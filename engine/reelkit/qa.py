"""Contrôle qualité d'un reel rendu : format, son, écrans noirs, zone sûre, lisibilité."""
from __future__ import annotations

import re
import subprocess
from pathlib import Path

from .util import FPS, H, W, ZONE_SURE, ecrire_json, lancer, lire_json, sonder


def _chevauche(a, b):
    return not (a[2] <= b[0] or b[2] <= a[0] or a[3] <= b[1] or b[3] <= a[1])


def controler(projet: Path, video: Path | None = None) -> dict:
    cache = projet / ".cache"
    rendu = lire_json(cache / "rendu.json", {})
    video = Path(video or rendu.get("sortie") or projet / "out" / "reel.mp4")
    erreurs, alertes, ok = [], [], []

    if not video.exists():
        return {"statut": "ERREUR", "erreurs": [f"Video missing: {video}"], "alertes": [], "ok": []}
    s = sonder(video)
    (ok if (s.get("largeur"), s.get("hauteur")) == (W, H) else erreurs).append(
        f"Format {s.get('largeur')}x{s.get('hauteur')} (attendu {W}x{H})")
    (ok if abs(s.get("fps", 0) - FPS) < 0.5 else alertes).append(f"{s.get('fps', 0):.2f} images/s")
    (ok if s.get("codec") == "h264" and s.get("pix_fmt") == "yuv420p" else erreurs).append(
        f"Codec {s.get('codec')} / {s.get('pix_fmt')}")
    d = s["duree"]
    if d < 3:
        erreurs.append(f"Too short: {d:.1f} s")
    elif d > 90:
        alertes.append(f"Duration {d:.1f} s: beyond 90 s, reel reach often drops")
    else:
        ok.append(f"Duration {d:.1f} s")
    if not s.get("audio"):
        erreurs.append("Pas de piste audio")

    r = subprocess.run(["ffmpeg", "-v", "info", "-i", str(video), "-af", "ebur128=peak=true", "-f", "null", "-"],
                       capture_output=True, text=True)
    i_ = re.findall(r"I:\s+(-?[\d.]+) LUFS", r.stderr)
    tp = re.findall(r"Peak:\s+(-?[\d.]+) dBFS", r.stderr)
    if i_:
        lufs = float(i_[-1])
        if lufs < -70:
            alertes.append("Audio silencieux (pas de voix ni de musique ?)")
        elif not -17 <= lufs <= -11:
            alertes.append(f"Volume {lufs:.1f} LUFS (cible -14)")
        else:
            ok.append(f"Volume {lufs:.1f} LUFS")
    if tp and float(tp[-1]) > -0.5:
        alertes.append(f"Audio peak at {float(tp[-1]):.1f} dBFS: risk of clipping")

    r = subprocess.run(["ffmpeg", "-v", "info", "-i", str(video), "-vf", "blackdetect=d=0.25:pix_th=0.08",
                        "-an", "-f", "null", "-"], capture_output=True, text=True)
    noirs = re.findall(r"black_start:([\d.]+) black_end:([\d.]+)", r.stderr)
    if noirs:
        alertes.append("Écran noir : " + ", ".join(f"{float(a):.1f}–{float(b):.1f} s" for a, b in noirs))
    else:
        ok.append("No black frames")

    zs = ZONE_SURE
    for b in rendu.get("sous_titres", []):
        if b["lignes"] > 2:
            alertes.append(f"Subtitle on {b['lignes']} lines at {b['debut']} s: “{b['texte']}” (lower mots_par_bloc)")
        if not zs["haut"] + 60 <= b["y"] <= zs["bas"] - 60:
            erreurs.append(f"Sous-titres hors zone sûre (y={b['y']})")
            break
    zones = rendu.get("graphiques", [])
    for z in zones:
        x0, y0, x1, y1 = z["boite"]
        if y0 < zs["haut"] or y1 > zs["bas"] or x0 < zs["gauche"] - 20 or x1 > zs["droite"] + 20:
            alertes.append(f"Graphic #{z['n']} ({z['type']}) goes outside the safe zone: {z['boite']}")
    for i, a in enumerate(zones):
        for b in zones[i + 1:]:
            if a["debut"] < b["fin"] and b["debut"] < a["fin"] and _chevauche(a["boite"], b["boite"]):
                alertes.append(f"Graphiques n°{a['n']} et n°{b['n']} se superposent entre "
                               f"{max(a['debut'], b['debut']):.1f} et {min(a['fin'], b['fin']):.1f} s")
    for z in zones:
        for b in rendu.get("sous_titres", []):
            if z["debut"] < b["fin"] and b["debut"] < z["fin"]:
                yb = b["y"]
                if z["boite"][1] - 70 < yb < z["boite"][3] + 70:
                    alertes.append(f"Graphique n°{z['n']} ({z['type']}) touche les sous-titres vers {b['debut']} s")
                    break

    # textes posés sur le visage
    visages = lire_json(cache / "visages.json", [])
    if visages:
        from .visages import boites_entre, chevauche
        for z in zones:
            if z["type"] in ("affiche", "grille_fin", "composeur", "conversation", "accueil", "ecran", "documentaire",
                             "texte_derriere", "immobilier", "fenetres", "studio", "fil", "survol", "carte_fin"):
                continue      # plein écran ou texte volontairement derrière la personne
            bx = boites_entre(visages, z["debut"], z["fin"])
            if bx and sum(chevauche(z["boite"], f, 0) for f in bx) > len(bx) * 0.3:
                alertes.append(f"Texte sur le visage : graphique n°{z['n']} ({z['type']}) entre {z['debut']:.1f} et {z['fin']:.1f} s")
        n_dep = sum(1 for b in rendu.get("sous_titres", []) if b.get("deplace"))
        if n_dep:
            ok.append(f"{n_dep} subtitle block(s) moved so they don't cover the face")

    # images de vérification à regarder
    verif = projet / "out" / "verif"
    verif.mkdir(parents=True, exist_ok=True)
    for f in verif.glob("*.jpg"):
        f.unlink()
    lancer(["ffmpeg", "-v", "error", "-y", "-i", str(video), "-vf",
            f"fps={12.5 / max(d, 0.5):.4f},scale=270:480,tile=4x3", "-frames:v", "1",
            str(projet / "out" / "planche.jpg")])
    instants = sorted({round(z["debut"] + min(1.1, (z["fin"] - z["debut"]) / 2), 2) for z in zones})
    for t in instants[:10]:
        lancer(["ffmpeg", "-v", "error", "-y", "-ss", f"{t:.2f}", "-i", str(video), "-frames:v", "1",
                "-vf", "scale=540:960", str(verif / f"t{t:06.2f}.jpg")])

    statut = "ERREUR" if erreurs else ("A_VERIFIER" if alertes else "OK")
    rapport = {"statut": statut, "video": str(video), "erreurs": erreurs, "alertes": alertes, "ok": ok,
               "planche": str(projet / "out" / "planche.jpg"), "images_verif": sorted(str(p) for p in verif.glob("*.jpg"))}
    ecrire_json(projet / "out" / "qa.json", rapport)
    return rapport

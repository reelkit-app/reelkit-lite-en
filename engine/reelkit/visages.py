"""Suivi des visages sur le montage : boîtes horodatées, pour éloigner les textes du visage."""
from __future__ import annotations

import subprocess
from pathlib import Path

import numpy as np

from .util import H, W, detecteur_visage, ecrire_json, lire_json

PAS = 0.25


def suivre(video: Path, sortie: Path) -> list[dict]:
    cascade = detecteur_visage()
    lw, lh = 270, 480
    proc = subprocess.Popen(["ffmpeg", "-v", "error", "-i", str(video), "-vf", f"fps={1/PAS},scale={lw}:{lh}",
                             "-f", "rawvideo", "-pix_fmt", "gray", "-"], stdout=subprocess.PIPE)
    out, k = [], 0
    sx, sy = W / lw, H / lh
    while True:
        buf = proc.stdout.read(lw * lh)
        if len(buf) < lw * lh:
            break
        img = np.frombuffer(buf, np.uint8).reshape(lh, lw)
        f = cascade.detectMultiScale(img, 1.1, 4, minSize=(28, 28))
        if len(f):
            x, y, w, h = max(f, key=lambda r: r[2] * r[3])
            # la boîte Haar s'arrête au menton : on l'étend un peu (front, bouche, menton)
            out.append({"t": round(k * PAS, 2), "x0": int((x - w * 0.12) * sx), "y0": int((y - h * 0.15) * sy),
                        "x1": int((x + w * 1.12) * sx), "y1": int((y + h * 1.18) * sy)})
        k += 1
    proc.wait()
    ecrire_json(sortie, out)
    return out


def boites_entre(visages: list[dict], t0: float, t1: float) -> list[tuple]:
    return [(v["x0"], v["y0"], v["x1"], v["y1"]) for v in visages if t0 - PAS <= v["t"] <= t1 + PAS]


def chevauche(a, b, marge=20):
    return not (a[2] + marge <= b[0] or b[2] + marge <= a[0] or a[3] + marge <= b[1] or b[3] + marge <= a[1])

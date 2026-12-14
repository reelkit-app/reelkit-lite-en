"""Outils communs : ffmpeg/ffprobe, fichiers JSON, couleurs, mesure de texte."""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from functools import lru_cache
from pathlib import Path

RACINE = Path(__file__).resolve().parents[2]          # dossier du plugin
POLICES = RACINE / "fonts"
THEMES = RACINE / "themes"
MODELES = RACINE / "models"

W, H, FPS = 1080, 1920, 30

# Zone sûre Instagram / TikTok (en pixels sur 1080x1920)
ZONE_SURE = {"haut": 230, "bas": 1500, "gauche": 60, "droite": 1020}


class ErreurReelkit(Exception):
    pass


def info(msg: str) -> None:
    print(f"[reelkit] {msg}", file=sys.stderr, flush=True)


def lancer(cmd: list[str], **kw) -> subprocess.CompletedProcess:
    r = subprocess.run(cmd, capture_output=True, text=True, **kw)
    if r.returncode != 0:
        raise ErreurReelkit(f"Failed: {' '.join(cmd[:6])}…\n{r.stderr[-2500:]}")
    return r


def verifier_ffmpeg() -> None:
    for outil in ("ffmpeg", "ffprobe"):
        if not shutil.which(outil):
            raise ErreurReelkit(f"{outil} not found. Install it (Mac: brew install ffmpeg).")


def sonder(fichier: str | Path) -> dict:
    r = lancer(["ffprobe", "-v", "error", "-print_format", "json", "-show_streams",
                "-show_format", str(fichier)])
    d = json.loads(r.stdout)
    v = next((s for s in d["streams"] if s["codec_type"] == "video"), None)
    a = next((s for s in d["streams"] if s["codec_type"] == "audio"), None)
    res = {"duree": float(d["format"].get("duration", 0) or 0), "audio": a is not None,
           "video": v is not None}
    if v:
        w, h = int(v["width"]), int(v["height"])
        rot = 0
        for sd in v.get("side_data_list", []) or []:
            if "rotation" in sd:
                rot = int(sd["rotation"])
        if "rotate" in (v.get("tags") or {}):
            rot = int(v["tags"]["rotate"])
        if abs(rot) in (90, 270):
            w, h = h, w
        num, den = (v.get("avg_frame_rate") or "30/1").split("/")
        fps = float(num) / float(den) if float(den) else 30.0
        res.update({"largeur": w, "hauteur": h, "fps": fps, "codec": v.get("codec_name"),
                    "pix_fmt": v.get("pix_fmt")})
        if not res["duree"]:
            res["duree"] = float(v.get("duration", 0) or 0)
    if a:
        res.update({"codec_audio": a.get("codec_name"),
                    "frequence": int(a.get("sample_rate", 48000))})
    return res


def lire_json(p: str | Path, defaut=None):
    p = Path(p)
    if not p.exists():
        if defaut is not None:
            return defaut
        raise ErreurReelkit(f"File not found: {p}")
    return json.loads(p.read_text(encoding="utf-8"))


def ecrire_json(p: str | Path, data) -> None:
    Path(p).parent.mkdir(parents=True, exist_ok=True)
    Path(p).write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def hms(t: float) -> str:
    m, s = divmod(max(t, 0), 60)
    return f"{int(m):02d}:{s:05.2f}"


# ---------- couleurs ----------
def hex_rgb(c: str) -> tuple[int, int, int]:
    c = c.lstrip("#")
    if len(c) == 3:
        c = "".join(x * 2 for x in c)
    return int(c[0:2], 16), int(c[2:4], 16), int(c[4:6], 16)


def ass_couleur(c: str) -> str:
    """#RRGGBB -> &HBBGGRR& (format des balises ASS)."""
    r, g, b = hex_rgb(c)
    return f"&H{b:02X}{g:02X}{r:02X}&"


def ass_couleur_style(c: str, alpha: int = 0) -> str:
    """#RRGGBB -> &HAABBGGRR (format des lignes Style)."""
    r, g, b = hex_rgb(c)
    return f"&H{alpha:02X}{b:02X}{g:02X}{r:02X}"


def ass_alpha(opacite: float) -> str:
    return f"&H{int(round((1 - max(0, min(1, opacite))) * 255)):02X}&"


# ---------- polices ----------
@lru_cache(maxsize=1)
def index_polices() -> dict[str, Path]:
    from PIL import ImageFont
    idx: dict[str, Path] = {}
    for f in sorted(POLICES.glob("*.[ot]tf")):
        try:
            fam, sty = ImageFont.truetype(str(f), 20).getname()
        except Exception:
            continue
        idx[f"{fam} {sty}".lower()] = f
        if sty.lower() == "regular":
            idx[fam.lower()] = f
        else:
            idx.setdefault(fam.lower(), f)
    return idx


def fichier_police(nom: str) -> Path:
    idx = index_polices()
    if nom.lower() in idx:
        return idx[nom.lower()]
    raise ErreurReelkit(f"Font “{nom}” missing from fonts/. Available: "
                        + ", ".join(sorted({k.title() for k in idx})))


@lru_cache(maxsize=64)
def _police_pil(nom: str, taille: int):
    """Police PIL calibrée pour correspondre à la taille ASS (libass)."""
    from PIL import ImageFont
    f = str(fichier_police(nom))
    ref = ImageFont.truetype(f, 100)
    asc, desc = ref.getmetrics()
    echelle = 100 / max(1, asc + desc)
    return ImageFont.truetype(f, max(1, int(round(taille * echelle))))


def largeur_texte(texte: str, police: str, taille: int, espacement: float = 0) -> float:
    fnt = _police_pil(police, int(taille))
    return fnt.getlength(texte) + espacement * max(0, len(texte) - 1)


def couper_lignes(texte: str, police: str, taille: int, largeur_max: float,
                  espacement: float = 0) -> list[str]:
    mots, lignes, cur = texte.split(), [], ""
    for m in mots:
        essai = f"{cur} {m}".strip()
        if cur and largeur_texte(essai, police, taille, espacement) > largeur_max:
            lignes.append(cur)
            cur = m
        else:
            cur = essai
    if cur:
        lignes.append(cur)
    return lignes or [""]


def echapper_ass(t: str) -> str:
    return t.replace("\\", "\\\\").replace("{", "(").replace("}", ")").replace("\n", " ")


def detecteur_visage():
    import cv2
    c = cv2.CascadeClassifier(str(MODELES / "haarcascade_frontalface_default.xml"))
    if c.empty():
        raise ErreurReelkit("Face detection model not found (models/).")
    return c

"""Rendu final : effets image par image (zooms, transitions, médias, étalonnage) puis
incrustation des sous-titres/graphiques (libass) et mixage audio."""
from __future__ import annotations

import math
import shutil
import subprocess
import time
from pathlib import Path

import cv2
import numpy as np

from . import captions, effets as fx, graphics, sons
from .ass import DocumentASS
from .util import (FPS, H, POLICES, W, ErreurReelkit, detecteur_visage, ecrire_json, info, lancer, lire_json, sonder)

TRANSITIONS = ("flash", "secousse", "flou", "zoom", "glissement", "balayage", "rotation", "pixel", "glitch", "cercle",
               "lumiere", "noir")


# ---------------- trajectoire du visage ----------------
def suivi_visage(video: Path, duree: float, pas: float = 0.4):
    cascade = detecteur_visage()
    proc = subprocess.Popen(["ffmpeg", "-v", "error", "-i", str(video), "-vf",
                             f"fps={1/pas},scale=270:480", "-f", "rawvideo", "-pix_fmt", "gray", "-"],
                            stdout=subprocess.PIPE)
    pts = []
    k = 0
    while True:
        buf = proc.stdout.read(270 * 480)
        if len(buf) < 270 * 480:
            break
        img = np.frombuffer(buf, np.uint8).reshape(480, 270)
        f = cascade.detectMultiScale(img, 1.1, 4, minSize=(30, 30))
        if len(f):
            x, y, w, h = max(f, key=lambda r: r[2] * r[3])
            pts.append((k * pas, (x + w / 2) / 270, (y + h * 0.45) / 480))
        k += 1
    proc.wait()
    if not pts:
        return lambda t: (0.5, 0.42)
    ts = np.array([p[0] for p in pts])
    xs = np.convolve(np.pad([p[1] for p in pts], 2, mode="edge"), np.ones(5) / 5, "valid")
    ys = np.convolve(np.pad([p[2] for p in pts], 2, mode="edge"), np.ones(5) / 5, "valid")
    return lambda t: (float(np.interp(t, ts, xs)), float(np.interp(t, ts, ys)))


# ---------------- courbes ----------------
def bgr_hex(c):
    from .util import hex_rgb
    r_, g_, b_ = hex_rgb(c)
    return (b_, g_, r_)


def _ease(x):
    x = min(max(x, 0.0), 1.0)
    return x * x * (3 - 2 * x)


def plan_zoom(meta, sb, theme):
    coupes = [0.0] + list(meta["coupes"]) + [meta["duree"] + 1]
    niveau_coupes = float((sb.get("montage") or {}).get("zoom_coupes", theme["montage"]["zoom_coupes"]))
    evts = sb.get("zooms") or []

    def echelle(t):
        s = 1.0
        if niveau_coupes > 1.0:
            for i in range(len(coupes) - 1):
                if coupes[i] <= t < coupes[i + 1]:
                    s *= niveau_coupes if i % 2 == 1 else 1.0
                    break
        for z in evts:
            d, f, e = float(z["debut"]), float(z.get("fin", z["debut"] + 1.0)), float(z.get("echelle", 1.2))
            if not d <= t <= f:
                continue
            if z.get("type", "punch") == "lent":
                s *= 1 + (e - 1) * _ease((t - d) / max(f - d, 1e-3))
            else:
                montee = _ease((t - d) / 0.14)
                descente = 1 - _ease((t - (f - 0.12)) / 0.12) if z.get("retour", True) else 1
                s *= 1 + (e - 1) * min(montee, descente)
        return s
    return echelle


def liste_transitions(meta, sb, theme):
    tr = []
    mode = (sb.get("montage") or {}).get("transition_coupes", theme["montage"]["transition_coupes"])
    tous = int((sb.get("montage") or {}).get("toutes_les_n_coupes", theme["montage"].get("toutes_les_n_coupes", 3)))
    if mode in TRANSITIONS:
        for i, c in enumerate(meta["coupes"]):
            if (i + 1) % max(1, tous) == 0:
                tr.append({"t": c, "type": mode})
    for t in sb.get("transitions") or []:
        if t.get("type") not in TRANSITIONS:
            raise ErreurReelkit(f"Unknown transition: {t.get('type')} ({', '.join(TRANSITIONS)})")
        tr.append(t)
    defauts = {"flash": 0.3, "secousse": 0.35, "flou": 0.3, "zoom": 0.4, "glissement": 0.35, "balayage": 0.45,
               "rotation": 0.4, "pixel": 0.35, "glitch": 0.3, "cercle": 0.5, "lumiere": 0.6, "noir": 0.4}
    for t in tr:
        t["duree"] = float(t.get("duree", defauts[t["type"]]))
        t["t"] = float(t["t"])
    return tr


# ---------------- étalonnage ----------------
def stats_image(video: Path, n=8):
    proc = subprocess.Popen(["ffmpeg", "-v", "error", "-i", str(video), "-vf", "fps=1,scale=180:320",
                             "-f", "rawvideo", "-pix_fmt", "bgr24", "-"], stdout=subprocess.PIPE)
    data = proc.stdout.read()
    proc.wait()
    imgs = np.frombuffer(data, np.uint8)
    imgs = imgs[: len(imgs) // (180 * 320 * 3) * 180 * 320 * 3].reshape(-1, 320, 180, 3)
    return mesurer_images(imgs)


def mesurer_images(imgs):
    lab = np.concatenate([cv2.cvtColor(i, cv2.COLOR_BGR2LAB).reshape(-1, 3) for i in imgs]).astype(np.float32)
    hsv = np.concatenate([cv2.cvtColor(i, cv2.COLOR_BGR2HSV).reshape(-1, 3) for i in imgs]).astype(np.float32)
    return {"luminosite": float(lab[:, 0].mean() / 255), "contraste": float(lab[:, 0].std() / 255),
            "saturation": float(hsv[:, 1].mean() / 255), "chaleur": float((lab[:, 2].mean() - 128) / 128),
            "teinte_verte": float((lab[:, 1].mean() - 128) / 128)}


def reglages_etalonnage(et: dict, video: Path) -> dict:
    et = dict(et)
    cible = et.get("cible")
    if cible:   # reproduire le rendu couleur d'un reel de référence
        src = stats_image(video)
        et["contraste"] = float(np.clip(cible["contraste"] / max(src["contraste"], 1e-3), 0.8, 1.45))
        et["luminosite"] = float(np.clip(cible["luminosite"] - src["luminosite"], -0.15, 0.15))
        et["saturation"] = float(np.clip(cible["saturation"] / max(src["saturation"], 1e-3), 0.55, 1.6))
        et["chaleur"] = float(np.clip((cible["chaleur"] - src["chaleur"]) * 2.2, -0.3, 0.3))
        info(f"Grade matched to reference: contrast×{et['contraste']:.2f}, "
             f"brightness {et['luminosite']:+.2f}, saturation×{et['saturation']:.2f}, warmth {et['chaleur']:+.2f}")
    return et


class Etalonneur:
    def __init__(self, et: dict):
        x = np.arange(256, dtype=np.float32) / 255
        c, l, ch = float(et.get("contraste", 1)), float(et.get("luminosite", 0)), float(et.get("chaleur", 0))
        base = np.clip((x - 0.5) * c + 0.5 + l, 0, 1)
        r = np.clip(base + ch * 0.18 * (1 - base) * base * 4 * 0.5, 0, 1)
        b = np.clip(base - ch * 0.18 * (1 - base) * base * 4 * 0.5, 0, 1)
        self.lut = np.dstack([(b * 255).astype(np.uint8), (base * 255).astype(np.uint8),
                              (r * 255).astype(np.uint8)]).reshape(1, 256, 3)
        self.neutre = c == 1 and l == 0 and ch == 0
        self.sat = float(et.get("saturation", 1))
        v = float(et.get("vignette", 0))
        self.vignette = None
        if v > 0:
            yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
            d = np.sqrt(((xx - W / 2) / (W * 0.62)) ** 2 + ((yy - H / 2) / (H * 0.62)) ** 2)
            m = 1 - v * np.clip(d - 0.35, 0, 1) ** 1.6 / 0.65 ** 1.6
            self.vignette = cv2.merge([(np.clip(m, 0, 1) * 255).astype(np.uint8)] * 3)
        lb = float(et.get("lignes_balayage", 0))   # effet écran cathodique
        self.balayage = None
        if lb > 0:
            m = np.full((H, W), 255, np.uint8)
            m[::4] = int(255 * (1 - lb))
            m[1::4] = int(255 * (1 - lb * 0.5))
            self.balayage = cv2.merge([m] * 3)
        g = float(et.get("grain", 0))
        self.grain = None
        if g > 0:
            rng = np.random.default_rng(3)
            self.grain = [cv2.resize(rng.normal(128, 40, (H // 2, W // 2)).clip(0, 255).astype(np.uint8),
                                     (W, H), interpolation=cv2.INTER_LINEAR) for _ in range(6)]
            self.grain = [cv2.merge([x] * 3) for x in self.grain]
            self.force_grain = g * 1.6

    def __call__(self, img, n):
        if not self.neutre:
            img = cv2.LUT(img, self.lut)
        if abs(self.sat - 1) > 1e-3:
            gris = cv2.cvtColor(cv2.cvtColor(img, cv2.COLOR_BGR2GRAY), cv2.COLOR_GRAY2BGR)
            img = cv2.addWeighted(img, self.sat, gris, 1 - self.sat, 0)
        if self.vignette is not None:
            img = cv2.multiply(img, self.vignette, scale=1 / 255)
        if self.balayage is not None:
            img = cv2.multiply(img, self.balayage, scale=1 / 255)
        if self.grain is not None:
            img = cv2.addWeighted(img, 1, self.grain[n % 6], self.force_grain, -128 * self.force_grain)
        return img


# ---------------- médias incrustés (photos / vidéos) ----------------
class Media:
    def __init__(self, cfg, projet: Path, cache: Path, idx: int):
        self.debut, self.fin = float(cfg["debut"]), float(cfg["fin"])
        self.mode = cfg.get("mode", "plein")                 # plein | fenetre
        self.mouvement = cfg.get("mouvement", "avant")       # avant | arriere | aucun
        fichier = Path(cfg["fichier"])
        fichier = fichier if fichier.is_absolute() else (projet / fichier)
        if not fichier.exists():
            raise ErreurReelkit(f"Media not found: {fichier}")
        if self.mode == "fenetre":
            self.tw, self.th = 900, int(cfg.get("hauteur", 620))
            self.x0, self.y0 = (W - self.tw) // 2, int(cfg.get("y", 330))
        else:
            self.tw, self.th, self.x0, self.y0 = W, H, 0, 0
        ext = fichier.suffix.lower()
        self.est_video = ext in (".mp4", ".mov", ".m4v", ".webm", ".mkv")
        self.proc = None
        marge = 1.12 if self.mouvement != "aucun" else 1.0
        if self.est_video:
            self.vid = cache / f"media_{idx}.mp4"
            vw, vh = int(self.tw * marge) // 2 * 2, int(self.th * marge) // 2 * 2
            lancer(["ffmpeg", "-v", "error", "-y", "-ss", str(cfg.get("depart", 0)), "-i", str(fichier),
                    "-t", f"{self.fin - self.debut + 0.2:.2f}", "-an", "-vf",
                    f"scale={vw}:{vh}:force_original_aspect_ratio=increase,crop={vw}:{vh},fps={FPS}",
                    "-c:v", "libx264", "-preset", "veryfast", "-crf", "16", str(self.vid)])
            self.vw, self.vh = vw, vh
            self.derniere = None
        else:
            img = cv2.imread(str(fichier), cv2.IMREAD_COLOR)
            if img is None:
                raise ErreurReelkit(f"Unreadable image: {fichier}")
            h, w = img.shape[:2]
            s = max(self.tw * marge / w, self.th * marge / h)
            self.img = cv2.resize(img, (int(w * s) + 1, int(h * s) + 1), interpolation=cv2.INTER_AREA)
        if self.mode == "fenetre":
            m = np.zeros((self.th, self.tw), np.uint8)
            cv2.rectangle(m, (28, 0), (self.tw - 28, self.th), 255, -1)
            cv2.rectangle(m, (0, 28), (self.tw, self.th - 28), 255, -1)
            for cx, cy in ((28, 28), (self.tw - 29, 28), (28, self.th - 29), (self.tw - 29, self.th - 29)):
                cv2.circle(m, (cx, cy), 28, 255, -1, cv2.LINE_AA)
            self.masque = cv2.merge([m] * 3)
            ombre = np.zeros((H, W), np.uint8)
            cv2.rectangle(ombre, (self.x0 + 10, self.y0 + 24), (self.x0 + self.tw - 10, self.y0 + self.th + 24), 150, -1)
            ombre = cv2.GaussianBlur(ombre, (0, 0), 22)
            self.ombre = cv2.merge([255 - ombre] * 3)

    def actif(self, t):
        return self.debut <= t < self.fin

    def _image(self, t):
        p = (t - self.debut) / max(self.fin - self.debut, 1e-3)
        if self.est_video:
            if self.proc is None:
                self.proc = subprocess.Popen(["ffmpeg", "-v", "error", "-i", str(self.vid), "-f", "rawvideo",
                                              "-pix_fmt", "bgr24", "-"], stdout=subprocess.PIPE)
            buf = self.proc.stdout.read(self.vw * self.vh * 3)
            if len(buf) == self.vw * self.vh * 3:
                self.derniere = np.frombuffer(buf, np.uint8).reshape(self.vh, self.vw, 3)
            src = self.derniere
        else:
            src = self.img
        sh, sw = src.shape[:2]
        z = 1.0 if self.mouvement == "aucun" else 1 + 0.1 * (p if self.mouvement == "avant" else 1 - p)
        k = min(sw / self.tw, sh / self.th)          # plus grand cadrage au bon format
        vw, vh = self.tw * k / z, self.th * k / z    # on zoome lentement dedans (effet Ken Burns)
        x, y = (sw - vw) / 2, (sh - vh) * 0.4
        M = np.float32([[self.tw / vw, 0, -x * self.tw / vw], [0, self.th / vh, -y * self.th / vh]])
        return cv2.warpAffine(src, M, (self.tw, self.th), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT)

    def composer(self, fond, t):
        im = self._image(t)
        entree = _ease((t - self.debut) / 0.22)
        sortie = _ease((self.fin - t) / 0.18)
        a = min(entree, sortie)
        if self.mode == "plein":
            return im if a >= 1 else cv2.addWeighted(im, a, fond, 1 - a, 0)
        out = cv2.multiply(fond, self.ombre, scale=1 / 255) if a > 0.5 else fond.copy()
        dy = int((1 - entree) * 80)
        y0 = self.y0 + dy
        y1 = min(H, y0 + self.th)
        zone = out[y0:y1, self.x0:self.x0 + self.tw]
        im, m = im[: y1 - y0], self.masque[: y1 - y0]
        melange = cv2.add(cv2.multiply(im, m, scale=1 / 255), cv2.multiply(zone, 255 - m, scale=1 / 255))
        out[y0:y1, self.x0:self.x0 + self.tw] = melange if a >= 1 else cv2.addWeighted(melange, a, zone, 1 - a, 0)
        return out

    def fermer(self):
        if self.proc:
            self.proc.kill()


# ---------------- habillage ASS ----------------
def construire_habillage(projet: Path, sb: dict, theme: dict, duree: float, cache: Path,
                         effets_objs=None) -> dict:
    doc = DocumentASS()
    blocs = []
    st = sb.get("sous_titres") or {}
    from .visages import suivre
    vis_path = cache / "visages.json"
    visages = suivre(cache / "montage.mov", vis_path) if (cache / "montage.mov").exists() else []
    if st.get("activer", True):
        mots = lire_json(projet / "mots_montage.json", {"mots": []})["mots"]
        if mots:
            reg = {k: v for k, v in st.items() if k != "activer"}
            if st.get("eviter_visage", theme["sous_titres"].get("eviter_visage", True)):
                reg["_visages"] = visages
            blocs = captions.generer(doc, mots, theme, reg, duree)
    zones = graphics.generer(doc, sb.get("graphiques") or [], theme, duree, sb.get("langue", "fr"))
    if effets_objs:
        zones += fx.ajouter_ass(doc, effets_objs)
        for e in effets_objs:
            if getattr(fx, "AvantApres", None) and isinstance(e, fx.AvantApres):
                for ev in doc.evenements:
                    if ev.style == "Cap" or ev.style == "CapBoite":
                        if ev.debut >= e.debut + 0.9 and ev.fin <= e.fin:
                            ev.texte = "{\\clip(%d,0,%d,%d)}" % (W // 2, W, H) + ev.texte
    doc.ecrire(cache / "habillage.ass")
    ecrire_json(cache / "habillage.json", {"sous_titres": blocs, "graphiques": zones})
    return {"sous_titres": blocs, "graphiques": zones}


def evenements_sons(sb, theme, transitions, medias_cfg):
    cfg = {**theme["sons"], **(sb.get("sons_reglages") or {})}
    if not cfg.get("activer", True):
        return [], 0
    ev = []
    for t in transitions:
        ev.append((t["t"], "impact" if t["type"] in ("flash", "secousse", "glitch") else "whoosh"))
    for g in sb.get("graphiques") or []:
        d = float(g.get("debut", 0))
        typ = g.get("type")
        if typ in ("accroche", "encart"):
            ev.append((d, "whoosh"))
        elif typ == "chiffre":
            ev.append((d + min(1.0, (float(g.get("fin", d + 2.5)) - d) * 0.5), "ding"))
        elif typ == "liste":
            n = len(g.get("elements", []))
            fin = float(g.get("fin", d + 2.5))
            inter = float(g.get("intervalle", min(0.8, (fin - d) / (n + 1))))
            for k in range(n):
                ev.append((d + (k + (1 if g.get("titre") else 0.3)) * inter, "pop"))
        elif typ in ("cta", "texte"):
            ev.append((d, "pop"))
    for m in medias_cfg:
        ev.append((float(m["debut"]), "whoosh"))
    for e in sb.get("effets") or []:
        d = float(e.get("debut", 0))
        son = {"texte_derriere": "whoosh", "affiche": "impact", "grille_fin": "whoosh", "verre": "whoosh",
               "prompt_ia": "clic", "stats": "whoosh", "machine_a_ecrire": "clic", "collage": "pop",
               "studio": "impact", "avant_apres": "whoosh", "immobilier": "whoosh",
               "ecran": "clic", "documentaire": "whoosh", "fenetres": "whoosh", "fil": "whoosh", "survol": "whoosh",
               "storyboard": "whoosh", "lignes_lumiere": "whoosh", "tampon": "impact", "carte_fin": "pop", "titre_anime": "whoosh",
               "composeur": "clic", "conversation": "whoosh", "accueil": "clic", "prompt": "clic", "etapes": "whoosh"}.get(e.get("type"))
        if son:
            ev.append((d, son))
        if e.get("type") == "affiche":
            ev.append((float(e.get("fin", d + 1.8)), "whoosh"))
    for s in sb.get("sons") or []:
        ev.append((float(s["t"]), s["type"]))
    return ev, float(cfg.get("volume", 0.6))


# ---------------- rendu ----------------
def rendre(projet: Path, sb: dict, theme: dict, brouillon: bool = False) -> Path:
    cache = projet / ".cache"
    meta = lire_json(cache / "montage.json")
    video = cache / "montage.mov"
    if not video.exists():
        raise ErreurReelkit("No edit yet: run “reelkit cut” first.")
    duree = meta["duree"]
    sortie_dir = projet / "out"
    sortie_dir.mkdir(exist_ok=True)

    ctx = fx.Contexte(projet, video, duree)
    effets = fx.construire(sb.get("effets"), theme, ctx)
    habillage = construire_habillage(projet, sb, theme, duree, cache, effets)
    effets_image = [e for e in effets if e.image]
    fonts = cache / "fonts"
    if fonts.exists():
        shutil.rmtree(fonts)
    shutil.copytree(POLICES, fonts)

    echelle = plan_zoom(meta, sb, theme)
    transitions = liste_transitions(meta, sb, theme)
    et = reglages_etalonnage({**theme["etalonnage"], **(sb.get("etalonnage") or {})}, video)
    etalonner = Etalonneur(et)
    medias_cfg = sb.get("medias") or []
    medias = [Media(m, projet, cache, i) for i, m in enumerate(medias_cfg)]
    visage = suivi_visage(video, duree)

    ev, vol = evenements_sons(sb, theme, transitions, medias_cfg)
    sfx = None
    if ev:
        sfx = cache / "bruitages.wav"
        sons.piste_bruitages(ev, duree, vol, sfx)

    musique = sb.get("musique")
    nom = sb.get("nom_sortie", "reel") + ("_brouillon" if brouillon else "")
    sortie = sortie_dir / f"{nom}.mp4"

    cmd = ["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{W}x{H}",
           "-r", str(FPS), "-i", "-", "-i", str(video)]
    entrees_audio = ["[1:a]aformat=sample_rates=48000:channel_layouts=stereo[voix]"]
    mix = ["[voixm]"]
    k = 2
    if sfx:
        cmd += ["-i", str(sfx)]
        entrees_audio.append(f"[{k}:a]aformat=sample_rates=48000:channel_layouts=stereo[sfx]")
        mix.append("[sfx]")
        k += 1
    if musique:
        mf = Path(musique["fichier"])
        mf = mf if mf.is_absolute() else projet / mf
        if not mf.exists():
            raise ErreurReelkit(f"Music not found: {mf}")
        cmd += ["-stream_loop", "-1", "-i", str(mf)]
        mv = float(musique.get("volume", 0.18))
        entrees_audio.append(f"[{k}:a]aformat=sample_rates=48000:channel_layouts=stereo,volume={mv},"
                             f"atrim=0:{duree},afade=t=out:st={max(0, duree - 1.2)}:d=1.2[mus]")
        entrees_audio.append("[voix]asplit=2[voixm][voixsc]")
        entrees_audio.append("[mus][voixsc]sidechaincompress=threshold=0.02:ratio=6:attack=15:release=350[musd]")
        mix.append("[musd]")
    else:
        entrees_audio.append("[voix]anull[voixm]")
    fc = (f"[0:v]ass=habillage.ass:fontsdir=fonts,format=yuv420p[v];" + ";".join(entrees_audio) + ";"
          + "".join(mix) + f"amix=inputs={len(mix)}:normalize=0:duration=first,"
          "loudnorm=I=-14:TP=-1.5:LRA=11,aresample=48000[a]")
    crf, preset = ("26", "ultrafast") if brouillon else ("18", "medium")
    cmd += ["-filter_complex", fc, "-map", "[v]", "-map", "[a]", "-t", f"{duree:.3f}",
            "-c:v", "libx264", "-preset", preset, "-crf", crf, "-profile:v", "high", "-r", str(FPS),
            "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", str(sortie.resolve())]

    lecteur = subprocess.Popen(["ffmpeg", "-v", "error", "-i", str(video), "-f", "rawvideo",
                                "-pix_fmt", "bgr24", "-"], stdout=subprocess.PIPE)
    encodeur = subprocess.Popen(cmd, stdin=subprocess.PIPE, stderr=subprocess.PIPE, cwd=str(cache))
    taille = W * H * 3
    blanc = np.full((H, W, 3), 255, np.uint8)
    n, debut_chrono = 0, time.time()
    total = int(duree * FPS)
    try:
        while True:
            buf = lecteur.stdout.read(taille)
            if len(buf) < taille:
                break
            img = np.frombuffer(buf, np.uint8).reshape(H, W, 3)
            t = n / FPS
            ctx.brut = img

            for m in medias:
                if m.actif(t) and m.mode == "plein":
                    img = m.composer(img, t)

            s = echelle(t)
            dx = dy = 0.0
            flou = 0
            flash = 0.0
            for tr in transitions:
                p = (t - tr["t"]) / tr["duree"]
                if not -0.5 <= p <= 1:
                    continue
                if tr["type"] == "flash":
                    flash = max(flash, 0.85 * (1 - p) if p >= 0 else 0.85 * _ease(1 + 2 * p))
                elif tr["type"] == "secousse" and p >= 0:
                    a = 26 * (1 - p) ** 2
                    dx += a * math.sin(t * 91.0)
                    dy += a * math.cos(t * 67.0)
                    s *= 1.05
                elif tr["type"] == "flou":
                    q = _ease(1 + 2 * p) if p < 0 else 1 - _ease(p)   # 0 → 1 (coupe) → 0
                    flou = max(flou, int(80 * q))
                    dx += 150 * q * (-1 if p < 0 else 1)             # panoramique filé
                    s *= 1 + 0.06 * q
                elif tr["type"] == "zoom":
                    s *= 1 + 0.28 * (_ease(1 + 2 * p) if p < 0 else 1 - _ease(p))

            rot = 0.0
            post = []
            for tr in transitions:
                p = (t - tr["t"]) / tr["duree"]
                if not -0.5 <= p <= 1:
                    continue
                q = _ease(1 + 2 * p) if p < 0 else 1 - _ease(p)       # 0 → 1 (sur la coupe) → 0
                ty = tr["type"]
                if ty == "glissement":
                    dx += (-1 if p < 0 else 1) * W * 0.35 * q * (1 if p >= 0 else 0.4)
                    flou = max(flou, int(50 * q))
                elif ty == "rotation":
                    rot = (-1 if p < 0 else 1) * 25 * q
                    s *= 1 + 0.3 * q
                elif ty in ("balayage", "pixel", "glitch", "cercle", "lumiere", "noir"):
                    post.append((ty, p, q, tr))
            if abs(s - 1) > 1e-3 or dx or dy or rot:
                cx, cy = visage(t)
                px, py = cx * W, cy * H
                if rot:
                    M = cv2.getRotationMatrix2D((px, py), rot, s)
                    M[0, 2] += dx
                    M[1, 2] += dy
                else:
                    M = np.float32([[s, 0, px - s * px + dx], [0, s, py - s * py + dy]])
                img = cv2.warpAffine(img, M, (W, H), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT)
            if flou > 2:
                img = cv2.blur(img, (flou | 1, 1))
            if post and not img.flags.writeable:
                img = img.copy()
            for ty, p, q, tr in post:
                if ty == "balayage":           # une bande de couleur traverse l'écran
                    xb = int((p + 0.5) / 1.5 * (W + 600)) - 300
                    col = bgr_hex(tr.get("couleur", theme["graphiques"]["accent"]))
                    cv2.rectangle(img, (xb - 300, 0), (xb + 300, H), col, -1)
                elif ty == "pixel" and q > 0.05:
                    k = max(1, int(1 + q * 40))
                    img = cv2.resize(cv2.resize(img, (W // k, H // k), interpolation=cv2.INTER_AREA), (W, H),
                                     interpolation=cv2.INTER_NEAREST)
                elif ty == "glitch" and q > 0.05:
                    sh = int(q * 30)
                    b_, g_, r_ = cv2.split(img)
                    img = cv2.merge([np.roll(b_, -sh, 1), g_, np.roll(r_, sh, 1)])
                    rng = np.random.default_rng(int(t * 100))
                    for _ in range(int(q * 8)):
                        y0_ = int(rng.integers(0, H - 80))
                        hh_ = int(rng.integers(20, 80))
                        img[y0_:y0_ + hh_] = np.roll(img[y0_:y0_ + hh_], int(rng.integers(-120, 120)), 1)
                elif ty == "cercle":           # iris : le cercle se ferme puis se rouvre
                    rmax = math.hypot(W, H) / 2
                    rr_ = int(rmax * (1 - q))
                    m_ = np.zeros((H, W), np.uint8)
                    cv2.circle(m_, (W // 2, int(H * 0.42)), max(rr_, 0), 255, -1, cv2.LINE_AA)
                    img = cv2.bitwise_and(img, cv2.merge([m_] * 3))
                elif ty == "lumiere":          # fuite de lumière chaude
                    voile = np.zeros((H // 8, W // 8, 3), np.uint8)
                    cx_ = int(W * (0.2 + 0.6 * (p + 0.5) / 1.5)) // 8
                    cv2.circle(voile, (cx_, int(H * 0.3) // 8), 88, (90, 170, 255), -1)
                    voile = cv2.resize(cv2.GaussianBlur(voile, (0, 0), 15), (W, H))
                    img = cv2.add(img, (voile * min(1.0, q * 1.3)).astype(np.uint8))
                elif ty == "noir":
                    img = (img * (1 - q)).astype(np.uint8)

            for m in medias:
                if m.actif(t) and m.mode == "fenetre":
                    img = m.composer(img, t)

            for e in effets_image:
                if e.actif(t) and not getattr(e, "apres_etalonnage", False):
                    img = e.appliquer(img, t, n)

            img = etalonner(img, n)
            for e in effets_image:
                if e.actif(t) and getattr(e, "apres_etalonnage", False):
                    img = e.appliquer(img, t, n)
            if flash > 0.01:
                img = cv2.addWeighted(img, 1 - flash, blanc, flash, 0)

            encodeur.stdin.write(np.ascontiguousarray(img).tobytes())
            n += 1
            if n % (FPS * 5) == 0:
                v = n / max(time.time() - debut_chrono, 1e-3)
                info(f"Rendu {n}/{total} images ({v:.0f} img/s)")
    except BrokenPipeError:
        pass
    finally:
        for m in medias:
            m.fermer()
        lecteur.stdout.close()
        lecteur.wait()
        try:
            encodeur.stdin.close()
        except BrokenPipeError:
            pass
        err = encodeur.stderr.read().decode(errors="replace")
        encodeur.wait()
    if encodeur.returncode != 0:
        raise ErreurReelkit(f"Encoding failed:\n{err[-2000:]}")
    info(f"Video ready: {sortie} ({duree:.1f} s, rendered in {time.time() - debut_chrono:.0f} s)")
    ecrire_json(cache / "rendu.json", {"sortie": str(sortie), "transitions": transitions,
                                       "etalonnage": {k: v for k, v in et.items() if k != "cible"},
                                       **habillage})
    return sortie

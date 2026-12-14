"""ReelKit Lite: effects of the free version.

The full version (133 effects, 13 themes, faceless animations, style copying) is
available on request: see the README."""
from __future__ import annotations

import math
import random
import subprocess
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

from .ass import (DocumentASS, rect)  # noqa: F401
from .util import (ErreurReelkit, FPS, H, MODELES, W, ass_alpha, ass_couleur, couper_lignes, echapper_ass, fichier_police, hex_rgb, largeur_texte)  # noqa: F401

TYPES = ('texte_derriere', 'titre_anime', 'tampon', 'grille_fin', 'legende', 'notification', 'pastille', 'post_it', 'viseur', 'progression')


class Segmenteur:
    """Masque de la personne (modèle selfie segmentation, Apache 2.0, ~20 ms/image)."""

    def __init__(self):
        chemin = MODELES / "selfie_segmentation.tflite"
        if not chemin.exists():
            raise ErreurReelkit("Segmentation model missing (models/selfie_segmentation.tflite).")
        self.net = cv2.dnn.readNetFromTFLite(str(chemin))
        self.prec = None
        self.n_prec = -10

    def masque(self, img, n) -> np.ndarray:
        x = cv2.resize(img, (256, 256), interpolation=cv2.INTER_AREA)[:, :, ::-1].astype(np.float32) / 255
        self.net.setInput(x.transpose(2, 0, 1)[None].copy())
        m = self.net.forward().reshape(256, 256)
        m = cv2.resize(m, (W // 2, H // 2), interpolation=cv2.INTER_LINEAR)
        if self.prec is not None and n - self.n_prec == 1:
            m = 0.6 * m + 0.4 * self.prec            # lissage temporel (moins de scintillement)
        self.prec, self.n_prec = m, n
        m = np.clip((m - 0.35) / 0.3, 0, 1)
        m = cv2.GaussianBlur(m, (0, 0), 1.2)
        return cv2.resize((m * 255).astype(np.uint8), (W, H), interpolation=cv2.INTER_LINEAR)


class Effet:
    image = False      # retouche les images ?

    def __init__(self, cfg, theme, ctx):
        self.cfg = cfg
        self.debut = float(cfg.get("debut", 0))
        self.fin = float(cfg.get("fin", self.debut + 3))
        self.g = theme["graphiques"]
        self.theme = theme
        self.ctx = ctx

    def actif(self, t):
        return self.debut <= t < self.fin

    def ass(self, doc: DocumentASS):
        pass

    def appliquer(self, img, t, n):
        return img

    def zone(self):
        return None


class Contexte:
    def __init__(self, projet, video, duree):
        self.projet, self.video, self.duree = projet, video, duree
        self._seg = None
        self.brut = None     # image d'origine (avant zooms, effets et étalonnage)

    def segmenteur(self):
        if self._seg is None:
            self._seg = Segmenteur()
        return self._seg


def construire(cfgs, theme, ctx) -> list[Effet]:
    out = []
    for i, c in enumerate(cfgs or []):
        typ = c.get("type")
        if typ not in CLASSES:
            raise ErreurReelkit(f"Effect #{i+1}: unknown type “{typ}” ({', '.join(TYPES)})")
        out.append(CLASSES[typ](c, theme, ctx))
    return out


def ajouter_ass(doc: DocumentASS, effets: list[Effet]):
    doc.style("Papier", "Anton", 100, "#FFFFFF", "#FFFFFF", 14, 0, "#000000", 0x90, 3, 5)
    zones = []
    for i, e in enumerate(effets):
        e.ass(doc)
        z = e.zone()
        if z:
            zones.append({"n": 100 + i, "type": e.cfg["type"], "debut": e.debut, "fin": e.fin,
                          "boite": [round(v) for v in z]})
    return zones


def _ease(x):
    x = min(max(x, 0.0), 1.0)
    return x * x * (3 - 2 * x)


def _bgr(c):
    r, g, b = hex_rgb(c)
    return (b, g, r)


def _texte_pil(texte, police, taille_max, largeur_max, couleur, interligne=0.92, majuscules=True, lignes_max=3):
    """Bloc de texte en très gros, ajusté à la largeur. Renvoie une image RGBA recadrée."""
    texte = texte.upper() if majuscules else texte
    f = str(fichier_police(police))
    taille = taille_max
    while taille > 40:
        fnt = ImageFont.truetype(f, taille)
        mots, lignes, cur = texte.split(), [], ""
        for m in mots:
            essai = f"{cur} {m}".strip()
            if cur and fnt.getlength(essai) > largeur_max:
                lignes.append(cur)
                cur = m
            else:
                cur = essai
        lignes.append(cur)
        if max(fnt.getlength(l) for l in lignes) <= largeur_max and len(lignes) <= lignes_max:
            break
        taille -= 8
    asc, desc = fnt.getmetrics()
    hl = int((asc + desc) * interligne)
    img = Image.new("RGBA", (int(largeur_max) + 40, hl * len(lignes) + desc + 40), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    for i, l in enumerate(lignes):
        w = fnt.getlength(l)
        d.text(((img.width - w) / 2, 20 + i * hl), l, font=fnt, fill=couleur)
    bb = img.getbbox() or (0, 0, img.width, img.height)
    return img.crop(bb)


def _composer(fond, dessus, alpha_u8):
    """dessus par-dessus fond avec un masque 0-255 (1 canal)."""
    a3 = cv2.merge([alpha_u8] * 3)
    return cv2.add(cv2.multiply(dessus, a3, scale=1 / 255), cv2.multiply(fond, 255 - a3, scale=1 / 255))


class TexteDerriere(Effet):
    """Grand titre placé derrière la personne (détourage). Option fond « carte » colorée et
    découpe finale (les deux moitiés du titre se séparent)."""
    image = True

    def __init__(self, cfg, theme, ctx):
        super().__init__(cfg, theme, ctx)
        couleur = cfg.get("couleur", self.g["accent"])
        self.fond = cfg.get("fond", "aucun")            # aucun | carte
        self.couleur_fond = cfg.get("couleur_fond", "#2D4BFF")
        r, g_, b = hex_rgb(couleur)
        txt = _texte_pil(cfg["texte"], cfg.get("police", self.g["police_titre"]),
                         int(cfg.get("taille", 330)), W - 60, (r, g_, b, 255),
                         majuscules=cfg.get("majuscules", True))
        self.y_centre = int(float(cfg.get("position", 0.30)) * H)
        self.calque = np.zeros((H, W, 4), np.uint8)
        a = np.array(txt)
        x0 = (W - a.shape[1]) // 2
        y0 = max(0, self.y_centre - a.shape[0] // 2)
        h = min(a.shape[0], H - y0)
        self.calque[y0:y0 + h, x0:x0 + a.shape[1]] = a[:h]
        self.calque = cv2.cvtColor(self.calque, cv2.COLOR_RGBA2BGRA)
        self.coupe = cfg.get("coupe", True)
        self.boite = (y0, y0 + h)
        if self.fond == "carte":
            fond = np.full((H, W, 3), _bgr(self.couleur_fond), np.uint8)
            clair = tuple(min(255, int(c * 1.25) + 20) for c in _bgr(self.couleur_fond))
            for x in range(0, W, 60):
                cv2.line(fond, (x, 0), (x, H), clair, 1, cv2.LINE_AA)
            for y in range(0, H, 60):
                cv2.line(fond, (0, y), (W, y), clair, 1, cv2.LINE_AA)
            self.carte = fond

    def zone(self):
        return [30, self.boite[0], W - 30, self.boite[1]]

    def ass(self, doc):
        """Petite ligne en capitales espacées au-dessus du grand titre (option `sur_titre`)."""
        st = self.cfg.get("sur_titre")
        if st:
            st = echapper_ass(st).upper()
            fs = min(46, int(46 * (W - 200) / max(1, largeur_texte(st, "Archivo Black", 46) + len(st) * 10)))
            doc.ajouter(self.debut + 0.1, self.fin - 0.05, f"{{\\an2\\pos({W // 2},{self.boite[0] - 8})\\fnArchivo Black\\fs{fs}\\fsp10\\bord0\\shad3\\4a&H30&\\1c&HFFFFFF&\\fad(250,200)}}{st}", "G", 58)

    def appliquer(self, img, t, n):
        p = (t - self.debut) / max(self.fin - self.debut, 1e-3)
        entree = _ease((t - self.debut) / 0.45)
        sortie = _ease((self.fin - t) / 0.3)
        masque = self.ctx.segmenteur().masque(img, n)
        fond = img
        if self.fond == "carte":
            a = min(_ease((t - self.debut) / 0.25), sortie)
            fond = cv2.addWeighted(self.carte, a, img, 1 - a, 0) if a < 1 else self.carte
        # le titre monte derrière la tête
        dy = int((1 - entree) * 260)
        cal = self.calque if dy == 0 else np.roll(self.calque, dy, axis=0)
        if dy:
            cal[:dy] = 0
        alpha = (cal[:, :, 3].astype(np.float32) * min(entree * 1.4, 1, sortie * 1.0)).astype(np.uint8)
        rgb = cal[:, :, :3]
        if self.coupe and t > self.fin - 0.55:   # découpe : une ligne tranche le titre, les moitiés s'écartent
            q = _ease((t - (self.fin - 0.55)) / 0.4)
            haut = np.zeros_like(alpha)
            yc = self.y_centre
            dec = int(q * 140)
            haut[: yc] = alpha[: yc]
            bas = np.zeros_like(alpha)
            bas[yc:] = alpha[yc:]
            haut = np.roll(haut, -dec, axis=1)
            bas = np.roll(bas, dec, axis=1)
            rgb_h, rgb_b = np.roll(rgb, -dec, axis=1), np.roll(rgb, dec, axis=1)
            fond = _composer(fond, rgb_h, haut)
            fond = _composer(fond, rgb_b, bas)
            if q < 0.6:
                cv2.line(fond, (0, yc), (W, yc), (255, 255, 255), 6, cv2.LINE_AA)
        else:
            fond = _composer(fond, rgb, alpha)
        return _composer(fond, img, masque)


class TitreAnime(Effet):
    """10 animations de titre : rebond, vague, zoom_flou, eclat, glissement, lettre_a_lettre,
    surligneur, masque, clignotant, decoupe."""
    ANIMS = ("rebond", "vague", "zoom_flou", "eclat", "glissement", "lettre_a_lettre", "surligneur", "masque",
             "clignotant", "decoupe")

    def zone(self):
        y = int(float(self.cfg.get("position", 0.24)) * H)
        return [70, y - 110, W - 70, y + 110]

    def ass(self, doc):
        g = self.g
        anim = self.cfg.get("animation", "rebond")
        if anim not in self.ANIMS:
            raise ErreurReelkit(f"Unknown title animation: {anim} ({', '.join(self.ANIMS)})")
        texte = echapper_ass(self.cfg["texte"])
        if self.cfg.get("majuscules", g.get("majuscules_titres", True)):
            texte = texte.upper()
        pol = self.cfg.get("police", g["police_titre"])
        taille = int(self.cfg.get("taille", 170))
        y = int(float(self.cfg.get("position", 0.24)) * H)
        coul = ass_couleur(self.cfg.get("couleur", g["texte"]))
        acc = ass_couleur(self.cfg.get("couleur_accent", g["accent"]))
        d, f = self.debut, self.fin
        lignes = couper_lignes(texte, pol, taille, W - 160)
        base = f"\\fn{pol}\\fs{taille}\\bord6\\3c&H000000&\\shad4\\4c&H000000&\\4a&H90&\\1c{coul}"
        sortie = "\\fad(0,200)"
        hl = taille * 1.12
        y0 = y - (len(lignes) - 1) * hl / 2
        if anim in ("rebond", "vague", "lettre_a_lettre", "eclat"):
            k = 0
            for li, l in enumerate(lignes):
                larg = largeur_texte(l, pol, taille)
                x = W / 2 - larg / 2
                yl = int(y0 + li * hl)
                for ch in l:
                    w = largeur_texte(ch, pol, taille)
                    cx = x + w / 2
                    t0 = d + k * (0.035 if anim != "lettre_a_lettre" else 0.05)
                    if anim == "rebond":
                        a_ = (f"\\move({cx:.0f},{yl - 240},{cx:.0f},{yl},0,260)\\t(260,330,\\fscy82\\fscx112)"
                              f"\\t(330,420,\\fscy100\\fscx100)")
                    elif anim == "vague":
                        vag = "".join(f"\\t({j * 300},{j * 300 + 300},\\frz{6 if j % 2 == 0 else -6})" for j in range(int((f - t0) / 0.3)))
                        a_ = f"\\pos({cx:.0f},{yl})\\fad(120,0){vag}"
                    elif anim == "eclat":
                        a_ = f"\\pos({cx:.0f},{yl})\\fscx400\\fscy400\\alpha&HFF&\\t(0,220,\\fscx100\\fscy100\\alpha&H00&)"
                    else:
                        a_ = f"\\pos({cx:.0f},{yl})\\alpha&HFF&\\t(0,200,\\alpha&H00&)\\blur6\\t(0,260,\\blur0)"
                    if ch.strip():
                        doc.ajouter(t0, f, f"{{\\an5{base}{a_}{sortie}}}{ch}", "G", 60)
                    x += w
                    k += 1
            return
        for li, l in enumerate(lignes):
            yl = int(y0 + li * hl)
            t0 = d + li * 0.15
            larg = largeur_texte(l, pol, taille)
            if anim == "zoom_flou":
                a_ = "\\fscx140\\fscy140\\blur18\\alpha&HFF&\\t(0,350,\\fscx100\\fscy100\\blur0\\alpha&H00&)"
                doc.ajouter(t0, f, f"{{\\an5\\pos({W//2},{yl}){base}{a_}{sortie}}}{l}", "G", 60)
            elif anim == "glissement":
                sens = -1 if li % 2 == 0 else 1
                a_ = f"\\move({W//2 + sens * 1100},{yl},{W//2},{yl},0,380)"
                doc.ajouter(t0, f, f"{{\\an5{a_}{base}{sortie}}}{l}", "G", 60)
            elif anim == "surligneur":
                x0 = int(W / 2 - larg / 2 - 20)
                clip = f"\\clip({x0},0,{x0},{H})\\t(150,550,\\clip({x0},0,{int(x0 + larg + 40)},{H}))"
                doc.ajouter(t0, f, f"{{\\an7\\pos({x0},{int(yl - taille * 0.32)})\\p1\\bord0\\shad0\\1c{acc}{clip}{sortie}}}"
                                   f"{rect(larg + 40, taille * 0.62, 8)}", "G", 59)
                doc.ajouter(t0, f, f"{{\\an5\\pos({W//2},{yl}){base}\\bord0\\shad0\\1c&H111111&\\fad(120,200)}}{l}", "G", 60)
            elif anim == "masque":
                clip_bas = int(yl + taille * 0.55)
                a_ = (f"\\move({W//2},{yl + int(taille)},{W//2},{yl},0,380)\\clip(0,{int(yl - taille * 0.7)},{W},{clip_bas})")
                doc.ajouter(t0, f, f"{{\\an5{a_}{base}\\shad0{sortie}}}{l}", "G", 60)
            elif anim == "clignotant":
                fl = "".join(f"\\t({ms},{ms + 1},\\alpha&H{'FF' if j % 2 == 0 else '00'}&)" for j, ms in enumerate((60, 120, 170, 260, 300, 420)))
                doc.ajouter(t0, f, f"{{\\an5\\pos({W//2},{yl}){base}\\3c{acc}\\blur5\\bord5{fl}{sortie}}}{l}", "G", 60)
            elif anim == "decoupe":
                demi = int(taille * 0.0)
                for haut in (True, False):
                    clip = (f"\\clip(0,0,{W},{yl + demi})" if haut else f"\\clip(0,{yl + demi},{W},{H})")
                    dx = -260 if haut else 260
                    a_ = f"\\move({W//2 + dx},{yl},{W//2},{yl},0,420){clip}"
                    doc.ajouter(t0, f, f"{{\\an5{a_}{base}\\shad0{sortie}}}{l}", "G", 60)


class Tampon(Effet):
    """Un tampon encreur s'écrase sur l'écran (« VALIDÉ », « VU », « TOP »…) avec impact."""
    image = True

    def __init__(self, cfg, theme, ctx):
        super().__init__(cfg, theme, ctx)
        texte = cfg.get("texte", "APPROVED").upper()
        col = hex_rgb(cfg.get("couleur", "#D7263D"))
        f = ImageFont.truetype(str(fichier_police("Archivo Black")), 150)
        lw = int(f.getlength(texte)) + 120
        im = Image.new("RGBA", (lw, 300), (0, 0, 0, 0))
        d = ImageDraw.Draw(im)
        d.rounded_rectangle([10, 10, lw - 10, 290], 30, outline=col + (255,), width=16)
        d.text((lw / 2, 150), texte, font=f, fill=col + (255,), anchor="mm")
        a = np.array(im)
        rng = np.random.default_rng(3)
        trous = rng.random(a.shape[:2]) < 0.18          # encre irrégulière
        a[:, :, 3][trous] = (a[:, :, 3][trous] * 0.25).astype(np.uint8)
        im = Image.fromarray(a).rotate(float(cfg.get("angle", -12)), expand=True, resample=Image.BICUBIC)
        self.tampon = cv2.cvtColor(np.array(im), cv2.COLOR_RGBA2BGRA)
        self.pos = (int(W * float(cfg.get("x", 0.5))), int(H * float(cfg.get("position", 0.3))))

    def zone(self):
        h, w = self.tampon.shape[:2]
        return [self.pos[0] - w // 2, self.pos[1] - h // 2, self.pos[0] + w // 2, self.pos[1] + h // 2]

    def appliquer(self, img, t, n):
        tl = t - self.debut
        if tl < 0.18:
            s = 3.0 - 2.0 * (tl / 0.18) ** 2
            al = tl / 0.18
        else:
            s, al = 1.0, min(1.0, _ease((self.fin - t) / 0.25))
        out = img
        if 0.18 <= tl < 0.45:      # secousse à l'impact
            q = 1 - (tl - 0.18) / 0.27
            M = np.float32([[1.02, 0, -W * 0.01 + math.sin(tl * 90) * 14 * q], [0, 1.02, -H * 0.01 + math.cos(tl * 70) * 14 * q]])
            out = cv2.warpAffine(img, M, (W, H), borderMode=cv2.BORDER_REFLECT)
        tp = cv2.resize(self.tampon, (max(2, int(self.tampon.shape[1] * s)), max(2, int(self.tampon.shape[0] * s))))
        h, w = tp.shape[:2]
        x0, y0 = self.pos[0] - w // 2, self.pos[1] - h // 2
        xa, ya, xb, yb = max(0, x0), max(0, y0), min(W, x0 + w), min(H, y0 + h)
        if xb <= xa or yb <= ya:
            return out
        out = out.copy()
        sub = tp[ya - y0:yb - y0, xa - x0:xb - x0]
        alpha = (sub[:, :, 3].astype(np.float32) * al).astype(np.uint8)
        out[ya:yb, xa:xb] = _composer(out[ya:yb, xa:xb], sub[:, :, :3], alpha)
        return out


def _rebond(x):
    """Montée avec léger dépassement (overshoot)."""
    x = min(max(x, 0.0), 1.0)
    c = 1.70158
    return 1 + (c + 1) * (x - 1) ** 3 + c * (x - 1) ** 2


class GrilleFin(Effet):
    """Écran de fin : « Commente MOT » au-dessus d'une grille numérotée de vignettes qui se
    remplit case par case."""
    image = True

    def __init__(self, cfg, theme, ctx):
        super().__init__(cfg, theme, ctx)
        self.n = int(cfg.get("cases", 9))
        self.cols = 3
        self.vignettes = None
        self.fond = np.full((H, W, 3), _bgr(cfg.get("couleur_fond", "#2D4BFF")), np.uint8)
        clair = tuple(min(255, int(c * 1.2) + 25) for c in _bgr(cfg.get("couleur_fond", "#2D4BFF")))
        for x in range(0, W, 54):
            cv2.line(self.fond, (x, 0), (x, H), clair, 1, cv2.LINE_AA)
        for y in range(0, H, 54):
            cv2.line(self.fond, (0, y), (W, y), clair, 1, cv2.LINE_AA)
        self.tw, self.th = 270, 400
        self.marge = 36
        lignes = math.ceil(self.n / self.cols)
        self.x0 = (W - (self.cols * self.tw + (self.cols - 1) * self.marge)) // 2
        self.y0 = 560 if lignes <= 3 else 470

    def _charger(self):
        imgs = []
        for f in self.cfg.get("images", []):
            p = Path(f) if Path(f).is_absolute() else self.ctx.projet / f
            im = cv2.imread(str(p))
            if im is not None:
                imgs.append(im)
        video, duree = self.ctx.video, self.ctx.duree
        k = 0
        while len(imgs) < self.n:
            t = duree * (k + 0.5) / self.n
            r = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{t:.2f}", "-i", str(video), "-frames:v", "1",
                                "-vf", f"scale={self.tw}:{self.th}:force_original_aspect_ratio=increase,"
                                       f"crop={self.tw}:{self.th}", "-f", "rawvideo", "-pix_fmt", "bgr24", "-"],
                               capture_output=True)
            if len(r.stdout) == self.tw * self.th * 3:
                imgs.append(np.frombuffer(r.stdout, np.uint8).reshape(self.th, self.tw, 3))
            k += 1
            if k > self.n * 2:
                break
        out = []
        from .util import detecteur_visage
        det = detecteur_visage()
        for im in imgs[: self.n]:
            h, w = im.shape[:2]
            s = max(self.tw / w, self.th / h)
            vis = det.detectMultiScale(cv2.cvtColor(im, cv2.COLOR_BGR2GRAY), 1.1, 5, minSize=(40, 40)) if max(h, w) > 500 else []
            fx = (vis[0][0] + vis[0][2] / 2) / w if len(vis) else 0.5      # cadrage centré sur le visage
            fy = (vis[0][1] + vis[0][3] / 2) / h if len(vis) else 0.4
            im = cv2.resize(im, (int(w * s) + 1, int(h * s) + 1), interpolation=cv2.INTER_AREA)
            x = int(np.clip(fx * im.shape[1] - self.tw / 2, 0, im.shape[1] - self.tw))
            y = int(np.clip(fy * im.shape[0] - self.th * 0.4, 0, im.shape[0] - self.th))
            v = im[y:y + self.th, x:x + self.tw].copy()
            cv2.rectangle(v, (0, 0), (self.tw - 1, self.th - 1), (255, 255, 255), 8)
            out.append(v)
        self.vignettes = out

    def appliquer(self, img, t, n):
        if self.vignettes is None:
            self._charger()
        a = _ease((t - self.debut) / 0.25)
        out = self.fond.copy()
        for i, v in enumerate(self.vignettes):
            t0 = self.debut + 0.35 + i * 0.14
            if t < t0:
                break
            s = _rebond((t - t0) / 0.28)
            r, c = divmod(i, self.cols)
            cx = self.x0 + c * (self.tw + self.marge) + self.tw // 2
            cy = self.y0 + r * (self.th + self.marge) + self.th // 2
            w, h = max(2, int(self.tw * s)), max(2, int(self.th * s))
            vv = cv2.resize(v, (w, h), interpolation=cv2.INTER_LINEAR)
            x1, y1 = cx - w // 2, cy - h // 2
            xa, ya = max(0, x1), max(0, y1)
            xb, yb = min(W, x1 + w), min(H, y1 + h)
            out[ya:yb, xa:xb] = vv[ya - y1:yb - y1, xa - x1:xb - x1]
            cv2.circle(out, (x1 + 34, y1 + 34), 24, _bgr(self.g["accent"]), -1, cv2.LINE_AA)
            cv2.putText(out, str(i + 1), (x1 + 34 - (9 if i < 9 else 17), y1 + 45), cv2.FONT_HERSHEY_DUPLEX,
                        0.95, _bgr(self.g["texte_sur_accent"]), 2, cv2.LINE_AA)
        return out if a >= 1 else cv2.addWeighted(out, a, img, 1 - a, 0)

    def ass(self, doc):
        g = self.g
        y = 330
        texte = echapper_ass(self.cfg.get("texte", "Comment “REEL”"))
        doc.ajouter(self.debut + 0.1, self.fin,
                    f"{{\\an5\\pos({W//2},{y})\\fn{g['police_titre']}\\fs96\\bord0\\shad6\\4c&H000000&\\4a&H90&"
                    f"\\1c&HFFFFFF&\\fscx60\\fscy60\\t(0,200,\\fscx100\\fscy100)\\fad(120,0)}}{texte}", "G", 60)
        if self.cfg.get("sous_texte"):
            st = echapper_ass(self.cfg["sous_texte"])
            larg = largeur_texte(st, g["police_corps"], 44) + 60
            doc.ajouter(self.debut + 0.3, self.fin,
                        f"{{\\an5\\pos({W//2},{y + 110})\\p1\\bord0\\shad0\\1c{ass_couleur(g['accent'])}\\fad(120,0)}}"
                        f"{rect(larg, 76, 38)}", "G", 60)
            doc.ajouter(self.debut + 0.3, self.fin,
                        f"{{\\an5\\pos({W//2},{y + 110})\\fn{g['police_corps']}\\fs44\\bord0"
                        f"\\1c{ass_couleur(g['texte_sur_accent'])}\\fad(120,0)}}{st}", "G", 61)


class Legende(Effet):
    """Petite légende en capitales très espacées, blanche, en haut de l'écran (apparition en fondu)."""

    def ass(self, doc):
        y = int(float(self.cfg.get("position", 0.07)) * H)
        txt = echapper_ass(self.cfg.get("texte", "")).upper()
        fs = min(34, int(34 * (W - 120) / max(1, largeur_texte(txt, "Archivo Black", 34) + len(txt) * 10)))
        doc.ajouter(self.debut, self.fin, f"{{\\an5\\pos({W//2},{y})\\fnArchivo Black\\fs{fs}\\fsp10\\bord0\\shad3\\4a&H70&\\1c&HFFFFFF&\\fad(300,250)}}{txt}", "G", 60)


OR = "&H6AB5D9&"


class Notification(Effet):
    """Bannière de notification d'app qui descend du haut (icône, nom de l'app, étiquette, message)."""

    def ass(self, doc):
        d0, d1 = self.debut, self.fin
        y = int(float(self.cfg.get("position", 0.05)) * H)
        lc, hc = W - 120, 150 if self.cfg.get("message") else 100
        x0 = 60
        mv = f"\\move({x0},{y - 260},{x0},{y},0,350)"
        doc.ajouter(d0, d1, f"{{\\an7{mv}\\p1\\bord0\\shad6\\4a&HA0&\\1c&HF7F7F7&}}{rect(lc, hc, 26)}", "G", 60)
        doc.ajouter(d0, d1, f"{{\\an7\\move({x0 + 36},{y + 36 - 260},{x0 + 36},{y + 36},0,350)\\p1\\bord0\\shad0\\1c&H3D79E0&}}{rect(28, 28, 6)}", "G", 61)
        doc.ajouter(d0, d1, f"{{\\an4\\move({x0 + 82},{y + 50 - 260},{x0 + 82},{y + 50},0,350)\\fnPoppins Bold\\fs33\\bord0\\shad0\\1c&H333333&}}{echapper_ass(self.cfg.get('app', 'ReelKit'))}", "G", 61)
        doc.ajouter(d0, d1, f"{{\\an6\\move({x0 + lc - 34},{y + 50 - 260},{x0 + lc - 34},{y + 50},0,350)\\fnPoppins Bold\\fs20\\fsp4\\bord0\\shad0\\1c{OR}}}{echapper_ass(self.cfg.get('etiquette', 'AI assistant')).upper()}", "G", 61)
        if self.cfg.get("message"):
            doc.ajouter(d0, d1, f"{{\\an4\\move({x0 + 34},{y + 108 - 260},{x0 + 34},{y + 108},0,350)\\fnPoppins Bold\\fs30\\bord0\\shad0\\1c&H222222&}}{echapper_ass(self.cfg['message'])}", "G", 61)


class Pastille(Effet):
    """Petite pastille blanche arrondie (texte noir, petite flèche) qui surgit avec un rebond."""

    def ass(self, doc):
        d0, d1 = self.debut, self.fin
        txt = echapper_ass(self.cfg.get("texte", "let's go"))
        fl = self.cfg.get("fleche", True)
        x = int(float(self.cfg.get("x", 0.5)) * W)
        y = int(float(self.cfg.get("position", 0.58)) * H)
        l = largeur_texte(txt, "Poppins Bold", 46) + 64 + (46 if fl else 0)
        h = 88
        pop = "\\fscx40\\fscy40\\t(0,180,\\fscx108\\fscy108)\\t(180,280,\\fscx100\\fscy100)"
        doc.ajouter(d0, d1, f"{{\\an5\\pos({x},{y})\\org({x},{y})\\p1\\bord0\\shad4\\4a&HA0&\\1c&HFFFFFF&{pop}\\fad(80,200)}}{rect(l, h, 18)}", "G", 64)
        tx = x - l / 2 + 30
        doc.ajouter(d0, d1, f"{{\\an4\\pos({tx:.0f},{y})\\org({x},{y})\\fnPoppins Bold\\fs46\\bord0\\shad0\\1c&H181818&{pop}\\fad(80,200)}}{txt}", "G", 65)
        if fl:
            ax = x + l / 2 - 44
            dessin = "m 8 0 l 16 0 l 16 18 l 24 18 l 12 32 l 0 18 l 8 18"
            doc.ajouter(d0, d1, f"{{\\an7\\pos({ax:.0f},{y - 16})\\org({x},{y})\\p1\\bord0\\shad0\\1c&H3AA6F2&{pop}\\fad(80,200)}}{dessin}", "G", 65)


def _pop(ms=220):
    return f"\\fscx10\\fscy10\\t(0,{int(ms * 0.7)},\\fscx110\\fscy110)\\t({int(ms * 0.7)},{ms},\\fscx100\\fscy100)"


def _p(x, y):
    return f"\\pos({int(x)},{int(y)})"


class PostIt(Effet):
    """Post-it collés avec du scotch (titre en capitales + petite ligne manuscrite), qui apparaissent l'un après l'autre."""

    def ass(self, doc):
        d0, d1 = self.debut, self.fin
        notes = self.cfg.get("notes", [{"titre": "Prompts", "texte": "copy and paste", "couleur": "#FFE97A"},
                                       {"titre": "Skills", "texte": "copy these too", "couleur": "#F7A8C8"}])
        y = int(float(self.cfg.get("position", 0.08)) * H)
        places = [(80, y, -5), (W - 380, y + 30, 6), (80, y + 360, 4), (W - 380, y + 390, -6)]
        for k, n in enumerate(notes[:4]):
            x, yy, a = places[k]
            t0 = d0 + k * 0.35
            org = f"\\org({x + 150},{yy + 140})"
            doc.ajouter(t0, d1, f"{{\\an7{_p(x, yy)}{org}\\frz{a}\\p1\\bord0\\shad6\\4a&HA0&\\1c{ass_couleur(n.get('couleur', '#FFE97A'))}{_pop(260)}}}{rect(300, 280, 4)}", "G", 60)
            doc.ajouter(t0, d1, f"{{\\an7{_p(x + 100, yy - 18)}{org}\\frz{a}\\p1\\bord0\\shad0\\1c&HD8CBB0&\\1a&H40&{_pop(260)}}}{rect(110, 38)}", "G", 61)
            doc.ajouter(t0, d1, f"{{\\an5{_p(x + 150, yy + 110)}{org}\\frz{a}\\fnArchivo Black\\fs48\\bord0\\shad0\\1c&H1A1A1A&{_pop(260)}}}{echapper_ass(n.get('titre', '')).upper()}", "G", 62)
            if n.get("texte"):
                doc.ajouter(t0, d1, f"{{\\an5{_p(x + 150, yy + 180)}{org}\\frz{a}\\fnPermanent Marker\\fs28\\bord0\\shad0\\1c&H333333&{_pop(260)}}}{echapper_ass(n['texte'])}", "G", 62)


class Viseur(Effet):
    """Cadre de caméra : quatre coins blancs, « ● REC » qui clignote en haut à gauche et un compteur
    « EFFET 01 » en haut à droite dont le chiffre défile à chaque nouvelle étape (liste `etapes`)."""

    def ass(self, doc):
        mx, y0, y1 = 70, int(H * 0.12), int(H * 0.79)
        L, ep = 70, 5
        d0, d1 = self.debut, self.fin
        coins = [(mx, y0, 1, 1), (W - mx, y0, -1, 1), (mx, y1, 1, -1), (W - mx, y1, -1, -1)]
        for x, y, sx, sy in coins:
            dessin = (f"m 0 0 l {sx * L} 0 l {sx * L} {sy * ep} l {sx * ep} {sy * ep} l {sx * ep} {sy * L} "
                      f"l 0 {sy * L}")
            doc.ajouter(d0, d1, f"{{\\an7\\pos({x},{y})\\p1\\bord0\\shad3\\4a&H60&\\1c&HFFFFFF&\\fad(250,250)}}{dessin}", "G", 70)
        # REC
        ty = y0 + 48
        doc.ajouter(d0, d1, f"{{\\an4\\pos({mx + 62},{ty})\\fnArchivo Black\\fs36\\fsp5\\bord0\\shad3\\4a&H50&\\1c&HFFFFFF&\\fad(250,250)}}REC", "G", 71)
        t = d0
        while t < d1:
            doc.ajouter(t, min(d1, t + 0.55), f"{{\\an5\\pos({mx + 40},{ty})\\p1\\bord0\\shad0\\1c&H2A2AE8&}}"
                        "m -9 0 b -9 -12 9 -12 9 0 b 9 12 -9 12 -9 0", "G", 71)
            t += 1.0
        if self.cfg.get("mise_au_point"):
            # petit cadre de mise au point (coins fins) qui se resserre sur le visage
            fy = int(H * float(self.cfg.get("mise_au_point_y", 0.33)))
            for k, (x, y, sx, sy) in enumerate(((W // 2 - 200, fy - 230, 1, 1), (W // 2 + 200, fy - 230, -1, 1),
                                                 (W // 2 - 200, fy + 230, 1, -1), (W // 2 + 200, fy + 230, -1, -1))):
                d = f"m 0 0 l {sx * 46} 0 l {sx * 46} {sy * 3} l {sx * 3} {sy * 3} l {sx * 3} {sy * 46} l 0 {sy * 46}"
                doc.ajouter(d0 + 0.2, d1, f"{{\\an7\\move({x - sx * 60},{y - sy * 60},{x},{y},0,300)\\p1\\bord0\\shad1\\1c&HFFFFFF&\\fad(200,200)}}{d}", "G", 70)
        if self.cfg.get("timecode"):
            xr = W - mx - 30
            t, k = d0, 0
            while t < d1:
                b = min(d1, t + 1 / 10)
                f = int((t - d0) * 30)
                tc = f"00:00:{f // 30 % 60:02d}:{f % 30:02d}"
                doc.ajouter(t, b, f"{{\\an6\\pos({xr},{ty})\\fnSpace Mono\\fs34\\bord0\\shad3\\4a&H50&\\1c&HFFFFFF&}}{tc}", "G", 72)
                t, k = b, k + 1
            return
        # compteur
        etiq = echapper_ass(self.cfg.get("etiquette", "EFFECT")).upper()
        dep = int(self.cfg.get("depart", 1))
        etapes = [d0] + [float(x) for x in self.cfg.get("etapes", []) if d0 < float(x) < d1] + [d1]
        xr = W - mx - 30
        doc.ajouter(d0, d1, f"{{\\an6\\pos({xr - 100},{ty})\\fnArchivo Black\\fs34\\fsp6\\bord0\\shad3\\4a&H50&\\1c&HFFFFFF&\\fad(250,250)}}{etiq}", "G", 71)
        for k in range(len(etapes) - 1):
            a, b = etapes[k], etapes[k + 1]
            num = f"{dep + k:02d}"
            entree = "" if k == 0 else f"\\move({xr},{ty + 40},{xr},{ty},0,220)"
            sortie_fin = b < d1
            pos = f"\\pos({xr},{ty})" if k == 0 else ""
            fad = "\\fad(250,0)" if k == 0 else "\\fad(150,0)"
            if sortie_fin:
                doc.ajouter(a, b - 0.2, f"{{\\an6{pos}{entree}\\fnArchivo Black\\fs50\\bord0\\shad3\\4a&H50&\\1c&H7EC6E8&{fad}}}{num}", "G", 72)
                doc.ajouter(b - 0.2, b, f"{{\\an6\\move({xr},{ty},{xr},{ty - 40})\\fnArchivo Black\\fs50\\bord0\\shad0\\1c&H7EC6E8&\\fad(0,200)}}{num}", "G", 72)
            else:
                doc.ajouter(a, b, f"{{\\an6{pos}{entree}\\fnArchivo Black\\fs50\\bord0\\shad3\\4a&H50&\\1c&H7EC6E8&{fad}\\fad(150,250)}}{num}", "G", 72)


def _etoile(x, y, r, branches=8):
    pts = []
    for k in range(branches * 2):
        ang = math.pi * k / branches
        rr = r if k % 2 == 0 else r * 0.28
        pts.append(f"{round(x + math.cos(ang) * rr)} {round(y + math.sin(ang) * rr)}")
    return "m " + pts[0] + " l " + " ".join(pts[1:])


class Progression(Effet):
    """Pastille sombre arrondie : étoile, « Montage en cours… », pourcentage qui monte et barre
    dorée qui se remplit."""

    def ass(self, doc):
        d0, d1 = self.debut, self.fin
        y = int(float(self.cfg.get("position", 0.66)) * H)
        lw, lh = W - 150, 120
        x0 = (W - lw) // 2
        acc = "&H6AB5D9&"
        doc.ajouter(d0, d1, f"{{\\an7\\pos({x0},{y})\\p1\\bord2\\3c&H404040&\\shad4\\4a&H90&\\1c&H141414&\\1a&H10&\\fad(200,200)}}{rect(lw, lh, 22)}", "G", 66)
        doc.ajouter(d0, d1, f"{{\\an7\\pos(0,0)\\p1\\bord0\\shad0\\1c&H5A78E0&\\fad(200,200)}}{_etoile(x0 + 40, y + 42, 13)}", "G", 67)
        doc.ajouter(d0, d1, f"{{\\an4\\pos({x0 + 66},{y + 42})\\fnPoppins Bold\\fs30\\bord0\\shad0\\1c&HFFFFFF&\\fad(200,200)}}{echapper_ass(self.cfg.get('texte', 'Editing in progress…'))}", "G", 67)
        doc.ajouter(d0, d1, f"{{\\an7\\pos({x0 + 30},{y + 80})\\p1\\bord0\\shad0\\1c&H3A3A3A&\\fad(200,200)}}{rect(lw - 60, 12, 6)}", "G", 67)
        v0, v1 = float(self.cfg.get("depart", 0)), float(self.cfg.get("arrivee", 100))
        pas = 1 / 15
        t = d0
        while t < d1:
            u = min(1.0, (t - d0) / max(0.3, (d1 - d0) * 0.85))
            v = v0 + (v1 - v0) * u
            b = min(d1, t + pas)
            doc.ajouter(t, b, f"{{\\an6\\pos({x0 + lw - 30},{y + 42})\\fnPoppins Bold\\fs32\\bord0\\shad0\\1c&HFFFFFF&}}{int(v)} %", "G", 68)
            if v > 0.5:
                doc.ajouter(t, b, f"{{\\an7\\pos({x0 + 30},{y + 80})\\p1\\bord0\\shad0\\1c{acc}}}{rect(max(12, (lw - 60) * v / 100), 12, 6)}", "G", 68)
            t = b


CLASSES = {"texte_derriere": TexteDerriere, "titre_anime": TitreAnime, "tampon": Tampon, "grille_fin": GrilleFin, "legende": Legende, "notification": Notification, "pastille": Pastille, "post_it": PostIt, "viseur": Viseur, "progression": Progression}

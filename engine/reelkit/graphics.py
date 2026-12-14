"""Habillage graphique animé : accroche, texte, chiffre clé, encart, liste, appel à l'action,
barre de progression. Tous les temps sont sur la timeline du montage final."""
from __future__ import annotations

from .ass import DocumentASS, rect
from .util import (FPS, H, W, ErreurReelkit, ass_alpha, ass_couleur, couper_lignes, echapper_ass,
                   largeur_texte)

TYPES = ("accroche", "texte", "chiffre", "encart", "liste", "cta", "progression")


def _y(val, defaut):
    if val is None:
        return int(defaut * H)
    if isinstance(val, str):
        val = {"haut": 0.22, "milieu": 0.45, "bas": 0.62}.get(val, defaut)
    return int(val * H) if val <= 1 else int(val)


def _ease(x):
    return 1 - (1 - x) ** 3


def _format_nombre(v: float, decimales: int, langue: str) -> str:
    s = f"{v:,.{decimales}f}"
    if langue.startswith("fr"):
        s = s.replace(",", " ").replace(".", ",")
    return s


def _boite_texte(doc, g, texte, debut, fin, y, police, taille, majuscules, style_visuel,
                 couleur=None, entree=True):
    texte = echapper_ass(texte)
    if majuscules:
        texte = texte.upper()
    lignes = couper_lignes(texte, police, taille, W - 2 * 130)
    contenu = "\\N".join(lignes)
    h_ligne = taille * 1.15
    anim = f"\\fad(120,160)\\move({W//2},{y+50},{W//2},{y},0,240)" if entree else "\\fad(0,160)"
    anim += "\\fscx85\\fscy85\\t(0,200,\\fscx100\\fscy100)" if entree else ""
    if style_visuel == "boite":
        nom = f"Boite{abs(hash((police, taille, g['accent']))) % 10000}"
        doc.style(nom, police, taille, g["texte_sur_accent"], g["accent"], 20, 0, "#000000", 0xFF, 3, 5)
        doc.ajouter(debut, fin, f"{{\\an5\\pos({W//2},{y}){anim}}}{contenu}", nom, 40)
    else:
        nom = f"Titre{abs(hash((police, taille))) % 10000}"
        doc.style(nom, police, taille, couleur or g["texte"], g["contour"], 6, 3, "#000000", 0x70, 1, 5)
        c = f"\\1c{ass_couleur(couleur)}" if couleur else ""
        doc.ajouter(debut, fin, f"{{\\an5\\pos({W//2},{y}){c}{anim}}}{contenu}", nom, 40)
    larg = max(largeur_texte(l, police, taille) for l in lignes)
    haut = h_ligne * len(lignes)
    return [W / 2 - larg / 2 - 20, y - haut / 2 - 20, W / 2 + larg / 2 + 20, y + haut / 2 + 20]


def generer(doc: DocumentASS, graphiques: list[dict], theme: dict, duree: float,
            langue: str = "fr") -> list[dict]:
    g = theme["graphiques"]
    doc.style("G", g["police_corps"], 60, g["texte"], g["contour"], 0, 0, "#000000", 0xFF, 1, 7)
    zones = []
    for i, gr in enumerate(graphiques or []):
        typ = gr.get("type")
        if typ not in TYPES:
            raise ErreurReelkit(f"Graphic #{i+1}: unknown type “{typ}” ({', '.join(TYPES)})")
        debut = float(gr.get("debut", 0))
        fin = float(gr.get("fin", duree if typ == "progression" else debut + 2.5))
        fin = min(fin, duree)
        if fin <= debut:
            continue
        maj = gr.get("majuscules", g.get("majuscules_titres", True))
        boite = None

        if typ == "accroche":
            boite = _boite_texte(doc, g, gr["texte"], debut, fin, _y(gr.get("position"), 0.22),
                                 gr.get("police", g["police_titre"]), int(gr.get("taille", 100)),
                                 maj, gr.get("style", "boite"))

        elif typ == "texte":
            police = {"titre": g["police_titre"], "corps": g["police_corps"]}.get(
                gr.get("police", "titre"), gr.get("police", g["police_titre"]))
            boite = _boite_texte(doc, g, gr["texte"], debut, fin, _y(gr.get("position"), 0.45),
                                 police, int(gr.get("taille", 92)), maj, gr.get("style", "contour"),
                                 gr.get("couleur"))

        elif typ == "chiffre":
            y = _y(gr.get("position"), 0.40)
            valeur = float(gr["valeur"])
            dec = int(gr.get("decimales", 0 if float(valeur).is_integer() else 1))
            pre, suf = gr.get("prefixe", ""), gr.get("suffixe", "")
            taille = int(gr.get("taille", 230))
            pol = g["police_titre"]
            doc.style("Chiffre", pol, taille, g["accent"], g["contour"], 8, 5, "#000000", 0x60, 1, 5)
            d_compte = min(1.0, (fin - debut) * 0.5)
            n = max(1, int(d_compte * FPS))
            depart = float(gr.get("depart", 0))
            for k in range(n):
                t0 = debut + k / FPS
                v = depart + (valeur - depart) * _ease((k + 1) / n)
                txt = f"{pre}{_format_nombre(v, dec, langue)}{suf}"
                intro = "\\fad(100,0)" if k == 0 else ""
                doc.ajouter(t0, t0 + 1 / FPS + 0.001, f"{{\\an5\\pos({W//2},{y}){intro}}}{txt}", "Chiffre", 40)
            t_fin_compte = debut + n / FPS
            txt = f"{pre}{_format_nombre(valeur, dec, langue)}{suf}"
            doc.ajouter(t_fin_compte, fin, f"{{\\an5\\pos({W//2},{y})\\fad(0,160)\\t(0,90,\\fscx112\\fscy112)"
                                          f"\\t(90,200,\\fscx100\\fscy100)}}{txt}", "Chiffre", 40)
            larg = largeur_texte(txt, pol, taille)
            boite = [W / 2 - larg / 2, y - taille * 0.6, W / 2 + larg / 2, y + taille * 0.6]
            if gr.get("legende"):
                yl = int(y + taille * 0.62 + 40)
                b2 = _boite_texte(doc, g, gr["legende"], t_fin_compte - 0.1, fin, yl, g["police_corps"],
                                  int(gr.get("taille_legende", 80)), False, "contour")
                boite = [min(boite[0], b2[0]), boite[1], max(boite[2], b2[2]), b2[3]]

        elif typ == "encart":
            y = _y(gr.get("position"), 0.22)
            titre = echapper_ass(gr.get("titre", ""))
            sous = echapper_ass(gr.get("sous_titre", ""))
            tt, ts = int(gr.get("taille", 68)), int(gr.get("taille", 68) * 0.74)
            pol = g["police_corps"]
            larg = max(largeur_texte(titre, pol, tt), largeur_texte(sous, pol, ts) if sous else 0) + 90
            larg = min(larg, W - 140)
            haut = tt * 1.25 + (ts * 1.3 if sous else 0) + 40
            x0, y0 = 70, int(y - haut / 2)
            clip = f"\\clip({x0},0,{x0},{H})\\t(0,380,\\clip({x0},0,{W},{H}))"
            fond_alpha = ass_alpha(gr.get("opacite_fond", 0.78))
            doc.ajouter(debut, fin, f"{{\\an7\\pos({x0},{y0})\\p1\\bord0\\shad0\\1c{ass_couleur(g['fond'])}"
                                    f"\\1a{fond_alpha}{clip}\\fad(0,200)}}{rect(larg, haut, 14)}", "G", 30)
            doc.ajouter(debut, fin, f"{{\\an7\\pos({x0},{y0})\\p1\\bord0\\shad0\\1c{ass_couleur(g['accent'])}"
                                    f"{clip}\\fad(0,200)}}{rect(12, haut, 0)}", "G", 31)
            ty = y0 + 20 + tt * 0.62
            doc.ajouter(debut + 0.12, fin, f"{{\\an4\\pos({x0+40},{int(ty)})\\fn{pol}\\fs{tt}\\bord0"
                                           f"\\1c{ass_couleur(g['texte'])}{clip}\\fad(0,200)}}{titre}", "G", 32)
            if sous:
                sy = ty + tt * 0.62 + ts * 0.65
                doc.ajouter(debut + 0.2, fin, f"{{\\an4\\pos({x0+40},{int(sy)})\\fn{pol}\\fs{ts}\\bord0"
                                              f"\\1c{ass_couleur(g['accent'])}{clip}\\fad(0,200)}}{sous}", "G", 32)
            boite = [x0, y0, x0 + larg, y0 + haut]

        elif typ == "liste":
            elements = gr.get("elements", [])
            y = _y(gr.get("position"), 0.24)
            taille = int(gr.get("taille", 78))
            pol = g["police_corps"]
            inter = float(gr.get("intervalle", min(0.8, (fin - debut) / (len(elements) + 1))))
            x0 = 110
            cy = y
            if gr.get("titre"):
                tit = echapper_ass(gr["titre"])
                tit = tit.upper() if maj else tit
                doc.ajouter(debut, fin, f"{{\\an4\\pos({x0},{cy})\\fn{g['police_titre']}\\fs{int(taille*1.3)}"
                                        f"\\bord6\\3c{ass_couleur(g['contour'])}\\1c{ass_couleur(g['accent'])}"
                                        f"\\fad(150,160)}}{tit}", "G", 40)
                cy += int(taille * 1.6)
            for k, el in enumerate(elements):
                t0 = debut + (k + (1 if gr.get("titre") else 0.3)) * inter
                lignes = couper_lignes(echapper_ass(el), pol, taille, W - x0 - 140)
                puce = f"{{\\1c{ass_couleur(g['accent'])}}}{k+1}.{{\\1c{ass_couleur(g['texte'])}}} "
                contenu = puce + "\\N   ".join(lignes)
                hb = taille * 1.2 * len(lignes)
                doc.ajouter(t0, fin, f"{{\\an4\\pos({x0},{int(cy + hb/2 - taille*0.6)})\\fn{pol}\\fs{taille}"
                                     f"\\bord5\\3c{ass_couleur(g['contour'])}\\shad2"
                                     f"\\move({x0-60},{int(cy + hb/2 - taille*0.6)},{x0},{int(cy + hb/2 - taille*0.6)},0,220)"
                                     f"\\fad(160,160)}}{contenu}", "G", 40)
                cy += int(hb + taille * 0.45)
            boite = [x0 - 10, y - taille, W - 100, cy]

        elif typ == "cta":
            y = _y(gr.get("position"), 0.24)
            texte = echapper_ass(gr["texte"])
            texte = texte.upper() if maj else texte
            taille = int(gr.get("taille", 84))
            pol = g["police_titre"]
            larg = min(largeur_texte(texte, pol, taille) + 110, W - 120)
            haut = taille * 1.7
            pulse = "".join(f"\\t({k*800},{k*800+400},\\fscx106\\fscy106)\\t({k*800+400},{k*800+800},"
                            f"\\fscx100\\fscy100)" for k in range(int((fin - debut) / 0.8) + 1))
            intro = "\\fscx40\\fscy40\\t(0,220,\\fscx100\\fscy100)\\fad(100,160)"
            doc.ajouter(debut, fin, f"{{\\an5\\pos({W//2},{y})\\p1\\bord0\\shad0\\1c{ass_couleur(g['accent'])}"
                                    f"{intro}}}{rect(larg, haut, haut/2)}", "G", 40)
            doc.ajouter(debut + 0.22, fin, f"{{\\an5\\pos({W//2},{y})\\fn{pol}\\fs{taille}\\bord0"
                                           f"\\1c{ass_couleur(g['texte_sur_accent'])}\\fad(80,160){pulse}}}{texte}", "G", 41)
            doc.ajouter(debut + 0.22, fin, f"{{\\an5\\pos({W//2},{y})\\p1\\bord0\\shad0\\1c{ass_couleur(g['accent'])}"
                                           f"\\fad(0,160){pulse}}}{rect(larg, haut, haut/2)}", "G", 39)
            boite = [W / 2 - larg / 2, y - haut / 2, W / 2 + larg / 2, y + haut / 2]

        elif typ == "progression":
            y = int(gr.get("y", 240))
            ep = int(gr.get("epaisseur", 10))
            ms = int((fin - debut) * 1000)
            doc.ajouter(debut, fin, f"{{\\an7\\pos(0,{y})\\p1\\bord0\\shad0\\1c&HFFFFFF&\\1a&HA0&}}{rect(W, ep)}", "G", 45)
            doc.ajouter(debut, fin, f"{{\\an7\\pos(0,{y})\\p1\\bord0\\shad0\\1c{ass_couleur(g['accent'])}"
                                    f"\\clip(0,0,0,{H})\\t(0,{ms},\\clip(0,0,{W},{H}))}}{rect(W, ep)}", "G", 46)
            boite = None  # volontairement hors zone sûre (bordure haute)

        if boite:
            zones.append({"n": i + 1, "type": typ, "debut": debut, "fin": fin,
                          "boite": [round(v) for v in boite]})
    return zones

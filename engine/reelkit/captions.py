"""Sous-titres animés mot à mot (FR/EN) à partir des mots horodatés."""
from __future__ import annotations

import re
import unicodedata

from .ass import DocumentASS
from .util import W, H, ass_alpha, ass_couleur, couper_lignes, echapper_ass, largeur_texte

ANIMATIONS = ("pop", "karaoke", "surlignage", "boite", "apparition", "simple")
POSITIONS = {"haut": 0.30, "milieu": 0.52, "bas": 0.70}


def _norm(m: str) -> str:
    m = unicodedata.normalize("NFD", m.lower())
    m = "".join(c for c in m if unicodedata.category(c) != "Mn")
    return re.sub(r"[^\w'’-]", "", m)


def decouper_blocs(mots: list[dict], n: int, car_max: int, coupure_silence: float = 0.45):
    blocs, cur = [], []
    for i, m in enumerate(mots):
        texte_cur = " ".join(x["mot"] for x in cur)
        if cur and len(texte_cur) + 1 + len(m["mot"]) > car_max:
            blocs.append(cur)
            cur = []
        cur.append(m)
        suivant = mots[i + 1] if i + 1 < len(mots) else None
        ponct = m["mot"].rstrip()[-1:] in ".!?;:…,"
        trou = (suivant["debut"] - m["fin"]) if suivant else 99
        if len(cur) >= n or ponct or trou > coupure_silence:
            blocs.append(cur)
            cur = []
    if cur:
        blocs.append(cur)
    return blocs


def generer(doc: DocumentASS, mots: list[dict], theme: dict, reglages: dict | None = None,
            duree_totale: float | None = None) -> list[dict]:
    """Ajoute les sous-titres au document. Retourne la liste des blocs (pour le contrôle qualité)."""
    st = {**theme["sous_titres"], **(reglages or {})}
    anim = st.get("animation", "pop")
    if anim not in ANIMATIONS:
        anim = "pop"
    taille = int(st["taille"])
    police = st["police"]
    maj = bool(st.get("majuscules"))
    pos = st.get("position", st.get("position_y", 0.70))
    y = POSITIONS.get(pos, pos) if isinstance(pos, str) else float(pos)
    y_px = int(y * H) if y <= 1 else int(y)
    cles = {_norm(k) for k in st.get("mots_cles", []) or []}
    c_base, c_act = st["couleur"], st["couleur_active"]
    c_cle = st.get("couleur_mot_cle", c_act)
    ech_act = float(st.get("echelle_active", 1.0))
    halo = st.get("halo") if not st.get("fond_ligne") else None
    largeur_max = W - 2 * 110

    fond_ligne = st.get("fond_ligne")          # bandeau de couleur derrière toute la ligne
    if fond_ligne:
        st = {**st, "contour": fond_ligne, "flou": 0, "halo": None}
        doc.style("Cap", police, taille, c_base, fond_ligne, 20, 0, "#000000", 0xFF, 3, 5, 0,
                  st.get("espacement", 0))
    else:
        doc.style("Cap", police, taille, c_base, st["contour"], st["epaisseur_contour"], st["ombre"],
                  st.get("couleur_ombre", "#000000"), 0x60, 1, 5, 0, st.get("espacement", 0),
                  italique=1 if st.get("italique") else 0)
    alpha_fond = ass_alpha(float(st.get("opacite_fond", 1.0))) if fond_ligne else None
    if anim == "boite":
        doc.style("CapBoite", police, taille, c_base, st["boite"], 16, 0, "#000000", 0xFF, 3, 5, 0,
                  st.get("espacement", 0))

    mots = [dict(m) for m in mots if m.get("mot", "").strip()]
    blocs = decouper_blocs(mots, int(st["mots_par_bloc"]), int(st["caracteres_max"]))
    rapport = []
    for bi, bloc in enumerate(blocs):
        debut = bloc[0]["debut"]
        fin_bloc = bloc[-1]["fin"] + 0.25
        if bi + 1 < len(blocs):
            fin_bloc = min(fin_bloc, blocs[bi + 1][0]["debut"])
        if duree_totale:
            fin_bloc = min(fin_bloc, duree_totale)
        fin_bloc = max(fin_bloc, bloc[-1]["fin"])

        textes = [echapper_ass(m["mot"].strip()) for m in bloc]
        if maj:
            textes = [t.upper() for t in textes]
        lignes = couper_lignes(" ".join(textes), police, taille, largeur_max, st.get("espacement", 0))
        # indices des mots qui commencent une nouvelle ligne
        sauts, k = set(), 0
        for li, ligne in enumerate(lignes):
            if li > 0:
                sauts.add(k)
            k += len(ligne.split())
        # éviter le visage : si le bloc le recouvre, on le déplace sous ou au-dessus du visage
        y_bloc, deplace = y_px, False
        visages = st.get("_visages")
        if visages:
            from .visages import boites_entre, chevauche
            larg_b = max(largeur_texte(l, police, taille) for l in lignes) + 40
            haut_b = taille * 1.25 * len(lignes)
            boites = boites_entre(visages, debut, fin_bloc)

            def touche(yc):
                bb = (W / 2 - larg_b / 2, yc - haut_b / 2, W / 2 + larg_b / 2, yc + haut_b / 2)
                return any(chevauche(bb, f) for f in boites)
            if boites and touche(y_px):
                bas_v = max(f[3] for f in boites)
                haut_v = min(f[1] for f in boites)
                for yc in (bas_v + haut_b / 2 + 40, haut_v - haut_b / 2 - 40, H * 0.76, H * 0.25):
                    if 300 + haut_b / 2 <= yc <= 1460 - haut_b / 2 and not touche(yc):
                        y_bloc, deplace = int(yc), True
                        break
        rapport.append({"debut": round(debut, 2), "fin": round(fin_bloc, 2),
                        "texte": " ".join(textes), "lignes": len(lignes), "y": y_bloc, "deplace": deplace})

        for wi, m in enumerate(bloc):
            t0 = debut if wi == 0 else m["debut"]
            t1 = bloc[wi + 1]["debut"] if wi + 1 < len(bloc) else fin_bloc
            if t1 <= t0:
                continue
            premier = wi == 0
            morceaux, morceaux_boite, morceaux_halo = [], [], []
            for j, txt in enumerate(textes):
                est_cle = _norm(bloc[j]["mot"]) in cles
                actif = j == wi
                passe = j < wi
                couleur = c_cle if est_cle else c_base
                ech = 1.0
                tags = []
                if anim == "pop":
                    if actif:
                        couleur, ech = (c_cle if est_cle else c_act), ech_act
                elif anim == "karaoke":
                    if actif or passe:
                        couleur = c_cle if est_cle else c_act
                    if actif:
                        ech = ech_act
                elif anim == "surlignage":
                    if actif:
                        couleur, ech = (c_cle if est_cle else c_act), ech_act
                elif anim == "boite":
                    if actif:
                        couleur = st["couleur_active"]
                elif anim == "apparition":
                    if j > wi:
                        tags.append("\\alpha&HFF&")
                    elif actif:
                        tags.append("\\alpha&HFF&\\t(0,90,\\alpha&H00&)")
                    else:
                        tags.append("\\alpha&H00&")
                tags.insert(0, f"\\1c{ass_couleur(couleur)}")
                if st.get("flou"):
                    tags.append(f"\\3c{ass_couleur(st['contour'])}\\blur{st['flou']}")
                else:
                    tags.append(f"\\3c{ass_couleur(st['contour'])}\\blur0")
                s = int(round(100 * ech))
                if premier and anim in ("pop", "boite", "karaoke", "surlignage"):
                    s0 = int(s * 0.72)
                    tags.append(f"\\fscx{s0}\\fscy{s0}\\t(0,90,\\fscx{int(s*1.07)}\\fscy{int(s*1.07)})"
                                f"\\t(90,170,\\fscx{s}\\fscy{s})")
                else:
                    tags.append(f"\\fscx{s}\\fscy{s}")
                sep = "\\N" if j in sauts else (" " if j else "")
                morceaux.append(f"{sep}{{{''.join(tags)}}}{txt}")
                if halo:
                    lum = actif or (anim == "karaoke" and passe)
                    sc = "".join(t for t in tags if t.startswith("\\fsc") or t.startswith("\\t("))
                    morceaux_halo.append(f"{sep}{{\\1a&HFF&\\3c{ass_couleur(halo)}\\bord14\\blur12"
                                         f"\\3a{'&H30&' if lum else '&HFF&'}{sc}}}{txt}")
                if anim == "boite":
                    a_box = "&H00&" if actif else "&HFF&"
                    sc = "".join(t for t in tags if t.startswith("\\fsc"))
                    morceaux_boite.append(f"{sep}{{\\1a&HFF&\\3a{a_box}{sc}}}{txt}")
            entete = f"{{\\an5\\pos({W // 2},{y_bloc}){'\\3a' + alpha_fond if alpha_fond else ''}}}"
            if premier and anim == "simple":
                entete = f"{{\\an5\\pos({W // 2},{y_bloc})\\fad(80,0)}}"
            doc.ajouter(t0, t1, entete + "".join(morceaux), "Cap", 20)
            if anim == "boite":
                entete_b = f"{{\\an5\\pos({W // 2},{y_bloc - int(taille * 0.07)})}}"
                doc.ajouter(t0, t1, entete_b + "".join(morceaux_boite), "CapBoite", 19)
            if halo:
                doc.ajouter(t0, t1, entete + "".join(morceaux_halo), "Cap", 18)
    return rapport

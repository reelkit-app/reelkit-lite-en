"""Chargement des thèmes (styles visuels complets d'un reel)."""
from __future__ import annotations

import copy
from pathlib import Path

from .util import THEMES, ErreurReelkit, lire_json

# Valeurs par défaut : tout thème hérite de ceci puis surcharge.
BASE = {
    "nom": "base",
    "description": "",
    "sous_titres": {
        "police": "Poppins Black",
        "taille": 82,
        "majuscules": False,
        "couleur": "#FFFFFF",
        "couleur_active": "#FFD43B",
        "couleur_mot_cle": "#FFD43B",
        "contour": "#000000",
        "epaisseur_contour": 6,
        "ombre": 0,
        "couleur_ombre": "#000000",
        "flou": 0,
        "boite": "#000000",
        "opacite_boite": 1.0,
        "animation": "pop",            # pop | karaoke | surlignage | boite | apparition | simple
        "mots_par_bloc": 3,
        "caracteres_max": 22,
        "position_y": 0.70,
        "espacement": 0,
        "echelle_active": 1.0,
    },
    "graphiques": {
        "police_titre": "Anton",
        "police_corps": "Poppins ExtraBold",
        "accent": "#FFD43B",
        "texte": "#FFFFFF",
        "texte_sur_accent": "#111111",
        "fond": "#111111",
        "contour": "#000000",
        "majuscules_titres": True,
    },
    "montage": {
        "silence_max": 0.40,
        "marge": 0.10,
        "zoom_coupes": 1.12,           # punch-in alterné à chaque coupe (1 = désactivé)
        "transition_coupes": "aucune", # aucune | flash | secousse | flou | zoom
        "toutes_les_n_coupes": 3,
    },
    "etalonnage": {
        "luminosite": 0.0, "contraste": 1.0, "saturation": 1.0, "chaleur": 0.0,
        "vignette": 0.0, "grain": 0.0, "cible": None,
    },
    "sons": {"activer": True, "volume": 0.6},
}


def fusion(base: dict, ajout: dict) -> dict:
    out = copy.deepcopy(base)
    for k, v in (ajout or {}).items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = fusion(out[k], v)
        else:
            out[k] = copy.deepcopy(v)
    return out


def chemin_theme(nom: str, projet: Path | None = None) -> Path:
    candidats = []
    if projet:
        candidats += [projet / f"{nom}.json", projet / "themes" / f"{nom}.json"]
    candidats += [Path(nom), THEMES / f"{nom}.json"]
    for c in candidats:
        if c.is_file():
            return c
    dispo = ", ".join(sorted(p.stem for p in THEMES.glob("*.json")))
    raise ErreurReelkit(f"Theme “{nom}” not found. Available: {dispo}")


def charger_theme(nom_ou_dict, projet: Path | None = None) -> dict:
    if isinstance(nom_ou_dict, dict):
        donnees = nom_ou_dict
    else:
        donnees = lire_json(chemin_theme(nom_ou_dict or "impact", projet))
    parent = donnees.get("herite")
    base = charger_theme(parent, projet) if parent else BASE
    return fusion(base, donnees)


def lister_themes() -> list[dict]:
    out = []
    for p in sorted(THEMES.glob("*.json")):
        d = lire_json(p)
        out.append({"nom": p.stem, "description": d.get("description", "")})
    return out

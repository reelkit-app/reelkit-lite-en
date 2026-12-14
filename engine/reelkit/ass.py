"""Écriture d'un fichier de sous-titres ASS (rendu par libass dans ffmpeg)."""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from .util import H, W, ass_couleur_style


def t_ass(t: float) -> str:
    t = max(0.0, t)
    cs = int(round(t * 100))
    h, cs = divmod(cs, 360000)
    m, cs = divmod(cs, 6000)
    s, cs = divmod(cs, 100)
    return f"{h}:{m:02d}:{s:02d}.{cs:02d}"


@dataclass
class Evenement:
    debut: float
    fin: float
    texte: str
    style: str = "Base"
    calque: int = 0


@dataclass
class DocumentASS:
    styles: dict[str, str] = field(default_factory=dict)
    evenements: list[Evenement] = field(default_factory=list)

    def style(self, nom, police, taille, couleur="#FFFFFF", contour="#000000", ep_contour=0,
              ombre=0, couleur_ombre="#000000", alpha_ombre=0x80, bord_style=1, alignement=5,
              gras=0, espacement=0, marges=(60, 60, 0), italique=0):
        prim = ass_couleur_style(couleur)
        out = ass_couleur_style(contour)
        back = ass_couleur_style(couleur_ombre, alpha_ombre)
        self.styles[nom] = (
            f"Style: {nom},{police},{taille},{prim},{prim},{out},{back},{-1 if gras else 0},{-1 if italique else 0},0,0,"
            f"100,100,{espacement},0,{bord_style},{ep_contour},{ombre},{alignement},"
            f"{marges[0]},{marges[1]},{marges[2]},1")

    def ajouter(self, debut, fin, texte, style="Base", calque=0):
        if fin - debut >= 0.005:
            self.evenements.append(Evenement(debut, fin, texte, style, calque))

    def ecrire(self, chemin: Path):
        if "Base" not in self.styles:
            self.style("Base", "Poppins Bold", 60)
        lignes = [
            "[Script Info]", "ScriptType: v4.00+", f"PlayResX: {W}", f"PlayResY: {H}",
            "WrapStyle: 2", "ScaledBorderAndShadow: yes", "YCbCr Matrix: TV.709", "",
            "[V4+ Styles]",
            "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, "
            "BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, "
            "BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding",
            *self.styles.values(), "",
            "[Events]",
            "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text",
        ]
        for e in sorted(self.evenements, key=lambda e: (e.debut, e.calque)):
            lignes.append(f"Dialogue: {e.calque},{t_ass(e.debut)},{t_ass(e.fin)},{e.style},,0,0,0,,{e.texte}")
        Path(chemin).write_text("\n".join(lignes) + "\n", encoding="utf-8")


def rect(l: float, h: float, r: float = 0) -> str:
    """Dessin vectoriel ASS d'un rectangle (coins arrondis si r>0), origine en haut à gauche."""
    l, h = round(l), round(h)
    if r <= 0:
        return f"m 0 0 l {l} 0 {l} {h} 0 {h}"
    r = round(min(r, l / 2, h / 2))
    k = round(r * 0.45)
    return (f"m {r} 0 l {l - r} 0 b {l - k} 0 {l} {k} {l} {r} l {l} {h - r} "
            f"b {l} {h - k} {l - k} {h} {l - r} {h} l {r} {h} b {k} {h} 0 {h - k} 0 {h - r} "
            f"l 0 {r} b 0 {k} {k} 0 {r} 0")

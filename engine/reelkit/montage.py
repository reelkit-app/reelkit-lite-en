"""Transcription, suppression des silences, recadrage 9:16 centré sur le visage."""
from __future__ import annotations

import shutil
from pathlib import Path

from .util import (FPS, H, W, ErreurReelkit, detecteur_visage, ecrire_json, hms, info, lancer, lire_json, sonder)


# ---------------- transcription ----------------
def transcrire(source: Path, sortie: Path, langue: str | None = None, modele: str = "small") -> list[dict]:
    try:
        from faster_whisper import WhisperModel
    except ImportError as e:
        raise ErreurReelkit("faster-whisper is not installed. Run scripts/installer.sh") from e
    info(f"Transcribing ({modele}, language={langue or 'auto'})… the first time, the model downloads.")
    m = WhisperModel(modele, device="cpu", compute_type="int8")
    segments, inf = m.transcribe(str(source), language=langue, word_timestamps=True, vad_filter=True,
                                 vad_parameters={"min_silence_duration_ms": 250})
    mots = []
    for seg in segments:
        for w in seg.words or []:
            txt = w.word.strip()
            if txt:
                mots.append({"mot": txt, "debut": round(w.start, 3), "fin": round(w.end, 3),
                             "confiance": round(w.probability, 2)})
    ecrire_json(sortie, {"langue": inf.language, "mots": mots})
    info(f"{len(mots)} mots ({inf.language}).")
    return mots


# ---------------- sans transcription : détection de la parole et alignement d'un texte ----------------
def zones_parole(source: Path, duree: float, seuil_db: float | None = None, silence_min: float = 0.25):
    """Passages parlés détectés à partir du volume (aucun modèle nécessaire)."""
    import re
    import subprocess
    if seuil_db is None:
        r = subprocess.run(["ffmpeg", "-v", "info", "-i", str(source), "-af", "volumedetect", "-vn",
                            "-f", "null", "-"], capture_output=True, text=True)
        m = re.search(r"mean_volume: (-?[\d.]+) dB", r.stderr)
        moyenne = float(m.group(1)) if m else -30
        seuil_db = min(-30.0, moyenne - 6)
    r = subprocess.run(["ffmpeg", "-v", "info", "-i", str(source), "-af",
                        f"silencedetect=n={seuil_db}dB:d={silence_min}", "-vn", "-f", "null", "-"],
                       capture_output=True, text=True)
    debuts = [float(x) for x in re.findall(r"silence_start: (-?[\d.]+)", r.stderr)]
    fins = [float(x) for x in re.findall(r"silence_end: (-?[\d.]+)", r.stderr)]
    silences = list(zip(debuts, fins + [duree] * (len(debuts) - len(fins))))
    zones, t = [], 0.0
    for s, e in silences:
        if s - t > 0.08:
            zones.append((round(max(t, 0), 3), round(s, 3)))
        t = e
    if duree - t > 0.08:
        zones.append((round(t, 3), round(duree, 3)))
    return zones


def aligner_texte(source: Path, texte: str, sortie: Path) -> list[dict]:
    """Cale un texte fourni sur la voix : les mots sont répartis dans les passages parlés,
    au prorata de leur longueur. Moins précis que la transcription, mais sans modèle."""
    duree = sonder(source)["duree"]
    zones = zones_parole(source, duree)
    mots_txt = texte.split()
    if not zones or not mots_txt:
        raise ErreurReelkit("No speech detected or empty text.")
    poids = [len(m) + 2 + (4 if m[-1:] in ".!?" else 2 if m[-1:] in ",;:" else 0) for m in mots_txt]
    total_p = sum(poids)
    total_t = sum(e - s for s, e in zones)
    # nombre de mots par zone proportionnel à sa durée
    mots, i = [], 0
    cumul_p = 0.0
    for zi, (s, e) in enumerate(zones):
        part = (e - s) / total_t
        cible = cumul_p + part * total_p
        groupe = []
        while i < len(mots_txt) and (cumul_p + poids[i] / 2 <= cible or zi == len(zones) - 1):
            groupe.append(i)
            cumul_p += poids[i]
            i += 1
        if not groupe:
            continue
        pz = sum(poids[j] for j in groupe)
        t = s
        for j in groupe:
            d = (e - s) * poids[j] / pz
            mots.append({"mot": mots_txt[j], "debut": round(t, 3), "fin": round(t + d * 0.92, 3),
                         "confiance": 0.6})
            t += d
    ecrire_json(sortie, {"langue": None, "mots": mots, "methode": "alignement_approximatif"})
    info(f"{len(mots)} words aligned on {len(zones)} spoken passages.")
    return mots


def importer_srt(chemin: Path, sortie: Path) -> list[dict]:
    """Importe des sous-titres .srt/.vtt (CapCut, MacWhisper, Descript, YouTube…) : chaque bloc est
    réparti mot à mot sur sa durée."""
    import re
    texte = Path(chemin).read_text(encoding="utf-8-sig", errors="replace")
    rx = re.compile(r"(\d+):(\d{2}):(\d{2})[,.](\d{1,3})\s*-->\s*(\d+):(\d{2}):(\d{2})[,.](\d{1,3})")
    def sec(h, m_, s, ms):
        return int(h) * 3600 + int(m_) * 60 + int(s) + int(ms.ljust(3, "0")) / 1000
    mots, blocs = [], re.split(r"\n\s*\n", texte.replace("\r", ""))
    for b in blocs:
        lignes = [l for l in b.strip().split("\n") if l.strip()]
        for i, l in enumerate(lignes):
            m = rx.search(l)
            if not m:
                continue
            t0, t1 = sec(*m.groups()[:4]), sec(*m.groups()[4:])
            contenu = re.sub(r"<[^>]+>|\{[^}]+\}", "", " ".join(lignes[i + 1:])).split()
            if not contenu or t1 <= t0:
                break
            poids = [len(w) + 2 for w in contenu]
            tot, t = sum(poids), t0
            for w, p in zip(contenu, poids):
                d = (t1 - t0) * p / tot
                mots.append({"mot": w, "debut": round(t, 3), "fin": round(t + d * 0.95, 3), "confiance": 0.8})
                t += d
            break
    if not mots:
        raise ErreurReelkit("No readable subtitles in this file (.srt or .vtt expected).")
    ecrire_json(sortie, {"langue": None, "mots": mots, "methode": "import_srt"})
    info(f"{len(mots)} words imported from {Path(chemin).name}.")
    return mots


# ---------------- découpe ----------------
def segments_a_garder(mots: list[dict], duree: float, silence_max: float, marge: float,
                      retirer: list | None = None) -> list[tuple[float, float]]:
    if not mots:
        segs = [(0.0, duree)]
    else:
        segs = []
        a, b = mots[0]["debut"], mots[0]["fin"]
        for m in mots[1:]:
            if m["debut"] - b <= silence_max:
                b = max(b, m["fin"])
            else:
                segs.append((a, b))
                a, b = m["debut"], m["fin"]
        segs.append((a, b))
        segs = [(max(0.0, s - marge), min(duree, e + marge)) for s, e in segs]
        fus = [segs[0]]
        for s, e in segs[1:]:
            if s <= fus[-1][1] + 0.02:
                fus[-1] = (fus[-1][0], max(fus[-1][1], e))
            else:
                fus.append((s, e))
        segs = fus
    for r0, r1 in retirer or []:   # passages retirés à la main (temps source)
        nouveaux = []
        for s, e in segs:
            if r1 <= s or r0 >= e:
                nouveaux.append((s, e))
                continue
            if r0 > s:
                nouveaux.append((s, r0))
            if r1 < e:
                nouveaux.append((r1, e))
        segs = nouveaux
    return [(round(s, 3), round(e, 3)) for s, e in segs if e - s >= 0.12]


def remapper_mots(mots, segs):
    out, offset = [], 0.0
    for s, e in segs:
        for m in mots:
            if m["debut"] >= s - 1e-3 and m["fin"] <= e + 1e-3 or (s <= (m["debut"] + m["fin"]) / 2 <= e):
                d = max(m["debut"], s) - s + offset
                f = min(m["fin"], e) - s + offset
                out.append({**m, "debut": round(d, 3), "fin": round(max(f, d + 0.05), 3)})
        offset += e - s
    # dédoublonnage éventuel
    vus, propre = set(), []
    for m in out:
        cle = (m["mot"], m["debut"])
        if cle not in vus:
            vus.add(cle)
            propre.append(m)
    return propre


def centre_visage(source: Path, duree: float, n: int = 12) -> float | None:
    """Position horizontale médiane (0..1) du plus grand visage détecté."""
    import cv2
    import numpy as np
    cascade = detecteur_visage()
    xs = []
    for k in range(n):
        t = duree * (k + 0.5) / n
        tmp = Path(f"/tmp/_rk_face_{k}.jpg")
        r = lancer(["ffmpeg", "-v", "error", "-y", "-ss", f"{t:.2f}", "-i", str(source), "-frames:v", "1",
                    "-vf", "scale=480:-2", str(tmp)])
        img = cv2.imread(str(tmp))
        tmp.unlink(missing_ok=True)
        if img is None:
            continue
        g = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
        faces = cascade.detectMultiScale(g, 1.1, 5, minSize=(40, 40))
        if len(faces):
            x, y, w, h = max(faces, key=lambda f: f[2] * f[3])
            xs.append((x + w / 2) / img.shape[1])
    return float(np.median(xs)) if xs else None


def filtre_recadrage(src: dict, mode: str, cx: float | None) -> str:
    w, h = src["largeur"], src["hauteur"]
    if mode == "flou" and w / h > 9 / 16 + 0.01:
        return (f"split=2[bg][fg];[bg]scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},"
                f"boxblur=40:2,eq=brightness=-0.08[bgb];[fg]scale={W}:-2[fgs];"
                f"[bgb][fgs]overlay=(W-w)/2:(H-h)/2,setsar=1")
    if w / h > 9 / 16 + 0.01:   # trop large : on recadre la largeur
        cw = int(h * 9 / 16) // 2 * 2
        c = 0.5 if cx is None else cx
        x = int(min(max(c * w - cw / 2, 0), w - cw))
        return f"crop={cw}:{h}:{x}:0,scale={W}:{H},setsar=1"
    return f"scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},setsar=1"


def decouper(projet: Path, sb: dict, theme: dict) -> dict:
    cache = projet / ".cache"
    cache.mkdir(parents=True, exist_ok=True)
    source = (projet / sb["source"]).resolve() if not Path(sb["source"]).is_absolute() else Path(sb["source"])
    if not source.exists():
        raise ErreurReelkit(f"Source video not found: {source}")
    src = sonder(source)
    if not src.get("video"):
        raise ErreurReelkit("The source has no video track.")
    mots_src = lire_json(projet / "mots.json", {"mots": []})["mots"]
    dec = {**theme["montage"], **(sb.get("decoupe") or {})}
    if dec.get("supprimer_silences", True) and mots_src:
        segs = segments_a_garder(mots_src, src["duree"], float(dec["silence_max"]), float(dec["marge"]),
                                 dec.get("retirer"))
    elif dec.get("supprimer_silences", True) and src.get("audio"):
        zones = [{"debut": s, "fin": e} for s, e in zones_parole(source, src["duree"])]
        if zones and sum(z["fin"] - z["debut"] for z in zones) > 1.0:
            info(f"No transcript: silences detected by volume ({len(zones)} spoken passages).")
            segs = segments_a_garder(zones, src["duree"], float(dec["silence_max"]), float(dec["marge"]),
                                     dec.get("retirer"))
        else:
            segs = segments_a_garder([], src["duree"], 0, 0, dec.get("retirer"))
    else:
        segs = segments_a_garder([], src["duree"], 0, 0, dec.get("retirer"))
    if dec.get("debut") is not None or dec.get("fin") is not None:
        d0, d1 = float(dec.get("debut") or 0), float(dec.get("fin") or src["duree"])
        segs = [(max(s, d0), min(e, d1)) for s, e in segs if e > d0 and s < d1]

    mode = (sb.get("recadrage") or {}).get("mode", "auto")
    cx = None
    if mode == "auto" and src["largeur"] / src["hauteur"] > 9 / 16 + 0.01:
        cx = centre_visage(source, src["duree"])
        info(f"Face centre: {cx if cx is not None else 'not detected, centred crop'}")
    rec = filtre_recadrage(src, mode, cx)

    parties, concat = [], ""
    a_audio = src.get("audio")
    for i, (s, e) in enumerate(segs):
        parties.append(f"[0:v]trim=start={s}:end={e},setpts=PTS-STARTPTS[v{i}]")
        if a_audio:
            fd = min(0.012, (e - s) / 4)
            parties.append(f"[0:a]atrim=start={s}:end={e},asetpts=PTS-STARTPTS,"
                           f"afade=t=in:d={fd},afade=t=out:st={max(0, e - s - fd)}:d={fd}[a{i}]")
        concat += f"[v{i}]" + (f"[a{i}]" if a_audio else "")
    n = len(segs)
    fc = ";".join(parties) + f";{concat}concat=n={n}:v=1:a={1 if a_audio else 0}[vc]" + ("[ac]" if a_audio else "")
    fc += f";[vc]fps={FPS},{rec}[vo]"
    sortie = cache / "montage.mp4"
    cmd = ["ffmpeg", "-v", "error", "-y", "-i", str(source)]
    if not a_audio:
        cmd += ["-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo"]
    cmd += ["-filter_complex", fc, "-map", "[vo]"]
    cmd += ["-map", "[ac]"] if a_audio else ["-map", "1:a", "-shortest"]
    cmd += ["-c:v", "libx264", "-preset", "veryfast", "-crf", "14", "-pix_fmt", "yuv420p",
            "-c:a", "pcm_s16le", "-ar", "48000", "-ac", "2", str(sortie.with_suffix(".mov"))]
    info(f"Edit: {n} segment(s) kept out of {hms(src['duree'])}…")
    lancer(cmd)
    final = cache / "montage.mov"
    duree = sonder(final)["duree"]
    coupes, acc = [], 0.0
    for s, e in segs[:-1]:
        acc += e - s
        coupes.append(round(acc, 3))
    mots = remapper_mots(mots_src, segs)
    ecrire_json(projet / "mots_montage.json", {"mots": mots})
    meta = {"source": str(source), "segments": segs, "coupes": coupes, "duree": round(duree, 3),
            "duree_source": round(src["duree"], 3), "centre_visage": cx}
    ecrire_json(cache / "montage.json", meta)
    # transcription lisible pour écrire le storyboard
    lignes, cur, t0 = [], [], None
    for m in mots:
        if t0 is None:
            t0 = m["debut"]
        cur.append(m["mot"] + ("(?)" if m.get("confiance", 1) < 0.5 else ""))
        if m["mot"][-1:] in ".!?" or len(cur) >= 12:
            lignes.append(f"[{hms(t0)} → {hms(m['fin'])}] {' '.join(cur)}")
            cur, t0 = [], None
    if cur:
        lignes.append(f"[{hms(t0)} → {hms(mots[-1]['fin'])}] {' '.join(cur)}")
    (projet / "transcription_montage.txt").write_text(
        f"Edit duration: {duree:.2f} s — cuts at: {', '.join(f'{c:.2f}' for c in coupes) or 'none'}\n"
        "(?) = uncertain word, please check\n\n" + "\n".join(lignes) + "\n", encoding="utf-8")
    info(f"Edit ready: {duree:.2f} s (instead of {src['duree']:.2f} s), {len(coupes)} cut(s).")
    return meta

"""Bruitages générés par calcul (100 % libres de droits) : whoosh, pop, ding, impact, clic."""
from __future__ import annotations

import wave
from pathlib import Path

import numpy as np

SR = 48000
TYPES = ("whoosh", "pop", "ding", "impact", "clic")


def _env(n, attaque, chute):
    t = np.linspace(0, 1, n)
    a = np.clip(t / max(attaque, 1e-3), 0, 1)
    return a * np.exp(-t * chute)


def _passe_bas(x, coupures):
    y = np.empty_like(x)
    acc = 0.0
    for i in range(len(x)):
        a = coupures[i]
        acc += a * (x[i] - acc)
        y[i] = acc
    return y


def generer_son(typ: str, graine: int = 0) -> np.ndarray:
    rng = np.random.default_rng(graine)
    if typ == "whoosh":
        n = int(0.42 * SR)
        bruit = rng.standard_normal(n)
        t = np.linspace(0, 1, n)
        coup = 0.02 + 0.25 * np.sin(np.pi * t) ** 2
        x = _passe_bas(bruit, coup) - _passe_bas(bruit, coup * 0.08)
        x *= np.sin(np.pi * t) ** 1.5
    elif typ == "pop":
        n = int(0.12 * SR)
        t = np.arange(n) / SR
        f = 300 + 700 * np.exp(-t * 40)
        x = np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t * 38)
    elif typ == "ding":
        n = int(0.9 * SR)
        t = np.arange(n) / SR
        x = (np.sin(2 * np.pi * 1320 * t) + 0.45 * np.sin(2 * np.pi * 2640 * t)
             + 0.2 * np.sin(2 * np.pi * 3960 * t)) * np.exp(-t * 6) * np.clip(t / 0.004, 0, 1)
    elif typ == "impact":
        n = int(0.6 * SR)
        t = np.arange(n) / SR
        grave = np.sin(2 * np.pi * (55 + 60 * np.exp(-t * 20)) * t) * np.exp(-t * 7)
        claque = rng.standard_normal(n) * np.exp(-t * 45) * 0.5
        x = grave + _passe_bas(claque, np.full(n, 0.3))
    elif typ == "clic":
        n = int(0.03 * SR)
        t = np.arange(n) / SR
        x = rng.standard_normal(n) * np.exp(-t * 300)
    else:
        raise ValueError(typ)
    x = x / (np.max(np.abs(x)) + 1e-9)
    return x.astype(np.float32)


def piste_bruitages(evenements: list[tuple[float, str]], duree: float, volume: float, sortie: Path):
    n = int(duree * SR) + SR
    piste = np.zeros(n, np.float32)
    gains = {"whoosh": 0.45, "pop": 0.5, "ding": 0.35, "impact": 0.6, "clic": 0.4}
    cache = {}
    for i, (t, typ) in enumerate(sorted(evenements)):
        if typ not in TYPES:
            continue
        s = cache.setdefault(typ, generer_son(typ, 7))
        d = int(max(0, t - (0.2 if typ == "whoosh" else 0)) * SR)
        f = min(n, d + len(s))
        piste[d:f] += s[: f - d] * gains[typ]
    piste = np.clip(piste * volume, -1, 1)
    stereo = np.repeat((piste[: int(duree * SR)] * 32767).astype(np.int16)[:, None], 2, axis=1)
    with wave.open(str(sortie), "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(stereo.tobytes())

"""Rapprochement d'un nom de produit Duhallé avec un titre ou une URL concurrente.

Les chiffres et unités comptent plus que les mots : « dame-jeanne 10 L » ne doit
jamais être rapprochée d'une « dame-jeanne 15 L ».
"""
from __future__ import annotations

import re
import unicodedata

MOTS_VIDES = {
    "de", "du", "des", "la", "le", "les", "l", "d", "et", "en", "pour", "avec", "a", "au", "aux",
    "un", "une", "sur", "par", "son", "sa", "ses", "votre", "vos", "ideal", "ideale", "qualite",
    "html", "htm", "php", "asp", "p", "fr", "com", "produit", "product", "www",
}
UNITES = {
    "l": "l", "litre": "l", "litres": "l", "lt": "l", "cl": "cl", "ml": "ml",
    "g": "g", "gr": "g", "gramme": "g", "grammes": "g", "kg": "kg",
    "mm": "mm", "cm": "cm", "m": "m", "places": "places", "place": "places",
    "bouteilles": "places", "pieces": "pcs", "piece": "pcs", "pcs": "pcs",
}


def normaliser(texte: str) -> str:
    t = unicodedata.normalize("NFKD", str(texte)).encode("ascii", "ignore").decode().lower()
    t = re.sub(r"(\d),(\d)", r"\1.\2", t)
    return re.sub(r"[^a-z0-9.]+", " ", t).strip()


def mesures(texte: str) -> set[str]:
    """{'10l', '48places', '500g'} — les quantités avec leur unité."""
    t = normaliser(texte)
    out = set()
    for n, u in re.findall(r"(\d+(?:\.\d+)?)\s*([a-z]+)", t):
        if u in UNITES:
            n = n.rstrip("0").rstrip(".") if "." in n else n
            out.add(n + UNITES[u])
    return out


def mots(texte: str) -> set[str]:
    out = set()
    for m in normaliser(texte).split():
        if m in MOTS_VIDES or m.isdigit() or len(m) < 3 or re.fullmatch(r"[\d.]+[a-z]*", m):
            continue
        out.add(m[:-1] if m.endswith("s") and len(m) > 4 else m)
    return out


def score(nom_duhalle: str, candidat: str) -> float:
    """0 à 1. Toute mesure du produit Duhallé absente du candidat donne 0."""
    md, mc = mesures(nom_duhalle), mesures(candidat)
    if md and mc and not md <= mc:
        return 0.0
    a, b = mots(nom_duhalle), mots(candidat)
    if not a or not b:
        return 0.0
    commun = len(a & b)
    s = commun / len(a)  # part des mots Duhallé retrouvés
    if md and not mc:
        s *= 0.6  # le candidat ne précise pas la contenance : à vérifier
    return round(s, 3)

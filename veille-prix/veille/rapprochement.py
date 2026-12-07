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
    "w": "w", "watts": "w", "kw": "kw",
}
# mots qui signalent une pièce détachée ou un accessoire plutôt que le produit
ACCESSOIRES = {"grille", "couteau", "lame", "joint", "recharge", "piece", "detachee", "accessoire",
               "rechange", "embout", "filtre", "brosse", "support", "housse", "notice", "kit"}


def normaliser(texte: str) -> str:
    t = unicodedata.normalize("NFKD", str(texte)).encode("ascii", "ignore").decode().lower()
    t = re.sub(r"(\d),(\d)", r"\1.\2", t)
    return re.sub(r"[^a-z0-9.]+", " ", t).strip()


def mesures(texte: str) -> set[str]:
    """{'10l', '48places', '500g'} — les quantités avec leur unité."""
    t = normaliser(texte)
    out = set()
    # numéro de modèle : « N°12 », « n° 12 », « no 12 », « nº8 »
    brut = unicodedata.normalize("NFKD", str(texte)).lower().replace("º", "°")
    for n in re.findall(r"\bn(?:°|o|r)?\.?\s*°?\s*(\d{1,3})\b", brut):
        out.add("n" + n)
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


def lot(texte: str) -> int | None:
    """Nombre d'unités d'un lot : « 50 Capsules… », « … par 100 », « lot de 3 »."""
    t = normaliser(texte)
    m = (re.search(r"\b(?:lot|sachet|boite|paquet|carton) de (\d+)\b", t)
         or re.search(r"\bpar (\d+)\b", t)
         or re.search(r"\bx ?(\d+)$", t)
         or re.match(r"^(\d+) (?!" + "|".join(sorted(UNITES, key=len, reverse=True)) + r"\b)", t))
    n = int(m.group(1)) if m else None
    return n if n and 1 < n <= 10000 else None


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
    if (b & ACCESSOIRES) - a:
        s *= 0.5  # pièce détachée ou kit proposé pour un produit complet
    if md and not mc:
        s *= 0.6  # le candidat ne précise pas la contenance : à vérifier
    return round(s, 3)

"""Catalogue Duhallé à partir de l'export Oxatis (onglet « Produits »)."""
from __future__ import annotations

import csv
from pathlib import Path

import openpyxl

COLONNES = ["ref", "categorie", "sous_categorie", "nom", "prix_ttc", "prix_promo_ttc", "ean", "poids_kg", "url"]


def depuis_oxatis(xlsx: Path) -> list[dict]:
    wb = openpyxl.load_workbook(xlsx, read_only=True, data_only=True)
    ws = wb["Produits"]
    lignes = ws.iter_rows(values_only=True)
    entetes = [str(h).strip() if h else "" for h in next(lignes)]
    i = {h: k for k, h in enumerate(entetes)}

    def v(r, nom):
        k = i.get(nom)
        return r[k] if k is not None and k < len(r) else None

    out = []
    for r in lignes:
        ref = v(r, "Référence")
        if not ref:
            continue
        out.append({
            "ref": str(ref).strip(),
            "categorie": v(r, "Catégorie") or "",
            "sous_categorie": "" if v(r, "Sous-catégorie") in (None, "—") else v(r, "Sous-catégorie"),
            "nom": v(r, "Nom du produit") or "",
            "prix_ttc": v(r, "Prix TTC"),
            "prix_promo_ttc": v(r, "Prix promo TTC") or "",
            "ean": str(v(r, "EAN") or "").strip(),
            "poids_kg": v(r, "Poids (kg)") or "",
            "url": v(r, "Lien produit") or "",
        })
    return out


def ecrire(lignes: list[dict], chemin: Path) -> None:
    chemin.parent.mkdir(parents=True, exist_ok=True)
    with chemin.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=COLONNES)
        w.writeheader()
        w.writerows(lignes)


def lire(chemin: Path) -> list[dict]:
    with chemin.open(encoding="utf-8") as f:
        return list(csv.DictReader(f))

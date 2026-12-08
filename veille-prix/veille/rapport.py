"""Synthèse d'un relevé : position de prix, mouvements, alertes.

Sorties :
- rapports/veille_AAAA-MM-JJ.xlsx (lisible par Antoine) ;
- rapports/produits.csv et rapports/offres.csv, au même format que ceux du
  tableau de bord de la veille du 03/12, pour le mettre à jour.
"""
from __future__ import annotations

import csv
import statistics
from collections import defaultdict
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

SEUIL_ECART = 5.0       # % : en dessous, « Aligné »
SEUIL_MOUVEMENT = 3.0   # % : variation d'un concurrent signalée d'une semaine à l'autre
ROUGE, VERT, GRIS = "F8D7DA", "D4EDDA", "EEEEEE"


def _f(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def verdict(ecart: float | None) -> str:
    if ecart is None:
        return "Pas de concurrent relevé"
    if ecart <= -SEUIL_ECART:
        return "Moins cher"
    if ecart >= SEUIL_ECART:
        return "Plus cher"
    return "Aligné"


def releve_precedent(historique: list[dict], date: str) -> dict[tuple, dict]:
    """Dernier prix connu avant `date`, par (ref, enseigne, url)."""
    out = {}
    for h in sorted(historique, key=lambda h: h["date"]):
        if h["date"] < date and h.get("statut") == "ok":
            out[(h["ref"], h["enseigne"], h["url"])] = h
    return out


def analyser(catalogue: list[dict], releves: list[dict], historique: list[dict], date: str):
    cat = {p["ref"]: p for p in catalogue}
    avant = releve_precedent(historique, date)
    par_ref = defaultdict(list)
    for r in releves:
        # prix ramené au lot Duhallé (ex. 0,31 € l'unité x 50 pour un sachet de 50)
        ratio = _f(r.get("ratio")) or 1.0
        if r.get("enseigne") != "Duhallé" and ratio != 1.0 and _f(r.get("prix")) is not None:
            r = {**r, "prix_affiche": r["prix"], "prix": round(_f(r["prix"]) * ratio, 2)}
        par_ref[r["ref"]].append(r)

    produits, offres, mouvements, alertes, a_verifier = [], [], [], [], []
    for ref, p in cat.items():
        lignes = par_ref.get(ref, [])
        prix_d = _f(p.get("prix_promo_ttc")) or _f(p.get("prix_ttc"))
        # prix Duhallé relu sur le site s'il a été relevé
        for l in lignes:
            if l["enseigne"] == "Duhallé" and l.get("statut") == "ok" and _f(l.get("prix")):
                if prix_d and abs(_f(l["prix"]) - prix_d) > 0.01:
                    alertes.append({"ref": ref, "produit": p["nom"], "type": "Prix site ≠ export Oxatis",
                                    "detail": f"site {l['prix']} € / export {prix_d} €"})
                prix_d = _f(l["prix"])
        conc = [l for l in lignes if l["enseigne"] != "Duhallé"]
        ok = [l for l in conc if l.get("statut") == "ok" and _f(l.get("prix"))
              and l.get("comparable", "oui") not in ("non", "pas comparable")]
        for l in conc:
            if l.get("statut") != "ok":
                a_verifier.append({"ref": ref, "produit": p["nom"], "enseigne": l["enseigne"],
                                   "url": l["url"], "statut": l.get("statut"), "detail": l.get("detail", "")})
            offres.append({"ref": ref, "enseigne": l["enseigne"], "offre": (l.get("titre") or "") + (
                               f" (prix affiché {l['prix_affiche']} €, ramené au lot Duhallé)" if l.get("prix_affiche") else ""),
                           "prix": l.get("prix") or "", "port": l.get("port") or "",
                           "comparable": l.get("comparable", ""), "retenu": "oui" if l in ok else "non"})
            prec = avant.get((ref, l["enseigne"], l["url"]))
            if l in ok and prec and _f(prec.get("prix")):
                var = (_f(l["prix"]) - _f(prec["prix"])) / _f(prec["prix"]) * 100
                if abs(var) >= SEUIL_MOUVEMENT:
                    mouvements.append({"ref": ref, "produit": p["nom"], "enseigne": l["enseigne"],
                                       "avant": _f(prec["prix"]), "apres": _f(l["prix"]),
                                       "variation_pct": round(var, 1), "date_avant": prec["date"]})

        prix = sorted(_f(l["prix"]) for l in ok)
        med = statistics.median(prix) if prix else None
        ecart = round((prix_d - med) / med * 100, 1) if (prix_d and med) else None
        moins_cher = [l for l in ok if prix_d and _f(l["prix"]) < prix_d - 0.01]
        for l in moins_cher:
            alertes.append({"ref": ref, "produit": p["nom"], "type": "Concurrent moins cher",
                            "detail": f"{l['enseigne']} à {l['prix']} € (Duhallé {prix_d} €)"})
        produits.append({
            "ref": ref, "famille": p.get("categorie", ""), "produit": p["nom"],
            "nom_court": p["nom"].split(" - ")[0][:60],
            "prix_duhalle": prix_d, "mediane_marche": round(med, 2) if med else "",
            "ecart_pct": ecart if ecart is not None else "", "verdict": verdict(ecart),
            "nb_offres": len(prix), "prix_min": prix[0] if prix else "", "prix_max": prix[-1] if prix else "",
            "revendeurs_duhalle": ", ".join(sorted({l["enseigne"] for l in ok
                                                     if l.get("comparable") == "produit Duhallé revendu"})),
            "commentaire": "",
        })
    return produits, offres, mouvements, alertes, a_verifier


def _feuille(wb: Workbook, titre: str, lignes: list[dict], colonnes: list[str] | None = None, couleur=None):
    ws = wb.create_sheet(titre)
    colonnes = colonnes or (list(lignes[0].keys()) if lignes else ["(vide)"])
    ws.append(colonnes)
    for c in ws[1]:
        c.font = Font(bold=True)
        c.fill = PatternFill("solid", fgColor="DDDDDD")
    for l in lignes:
        ws.append([l.get(c, "") for c in colonnes])
        if couleur:
            fond = couleur(l)
            if fond:
                for c in ws[ws.max_row]:
                    c.fill = PatternFill("solid", fgColor=fond)
    for i, c in enumerate(colonnes, 1):
        larg = max([len(str(c))] + [len(str(l.get(c, ""))) for l in lignes[:300]])
        ws.column_dimensions[get_column_letter(i)].width = min(max(10, larg + 2), 70)
    ws.freeze_panes = "A2"
    ws.auto_filter.ref = ws.dimensions
    return ws


def ecrire(dossier: Path, date: str, produits, offres, mouvements, alertes, a_verifier) -> Path:
    dossier.mkdir(parents=True, exist_ok=True)
    wb = Workbook()
    ws = wb.active
    ws.title = "Synthèse"
    compte = defaultdict(int)
    for p in produits:
        compte[p["verdict"]] += 1
    lignes = [
        ("Veille prix Duhallé", date),
        ("Produits suivis", len(produits)),
        ("Prix concurrents relevés", sum(p["nb_offres"] for p in produits)),
        ("Duhallé moins cher (≤ -5 % de la médiane)", compte["Moins cher"]),
        ("Aligné (± 5 %)", compte["Aligné"]),
        ("Duhallé plus cher (≥ +5 %)", compte["Plus cher"]),
        ("Sans concurrent relevé", compte["Pas de concurrent relevé"]),
        ("Mouvements de prix concurrents (≥ 3 %)", len(mouvements)),
        ("Alertes", len(alertes)),
        ("Pages à vérifier (bloquées, disparues, prix illisible)", len(a_verifier)),
    ]
    for l in lignes:
        ws.append(l)
    ws["A1"].font = Font(bold=True, size=14)
    ws.column_dimensions["A"].width = 55
    ws.column_dimensions["B"].width = 14
    for row in ws.iter_rows(min_row=2):
        row[1].alignment = Alignment(horizontal="right")

    def coul(p):
        return {"Plus cher": ROUGE, "Moins cher": VERT}.get(p.get("verdict"), GRIS)

    _feuille(wb, "Par produit", sorted(produits, key=lambda p: -(p["ecart_pct"] or -999)
                                       if p["ecart_pct"] != "" else 999), couleur=coul)
    _feuille(wb, "Mouvements", sorted(mouvements, key=lambda m: m["variation_pct"]),
             couleur=lambda m: ROUGE if m["variation_pct"] < 0 else None)
    _feuille(wb, "Alertes", alertes)
    _feuille(wb, "Détail des offres", offres)
    _feuille(wb, "À vérifier", a_verifier)
    chemin = dossier / f"veille_{date}.xlsx"
    wb.save(chemin)

    for nom, lignes, cols in (
        ("produits.csv", produits, list(produits[0].keys()) if produits else []),
        ("offres.csv", offres, ["ref", "enseigne", "offre", "prix", "port", "comparable", "retenu"]),
    ):
        with (dossier / nom).open("w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=cols)
            w.writeheader()
            w.writerows(lignes)
    return chemin

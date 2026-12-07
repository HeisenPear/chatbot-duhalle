"""Outil de veille prix Duhallé.

    python -m veille catalogue  Export_Oxatis.xlsx      # met à jour le catalogue
    python -m veille sites                              # liste les concurrents suivis
    python -m veille decouvrir  [--site lajocondienne.fr]  # propose des pages concurrentes
    python -m veille rechercher [--max 50]              # idem via l'API Google Shopping (payant)
    python -m veille valider                            # reprend les « oui » du fichier de candidats
    python -m veille releve     [--essai 20]            # relevé hebdomadaire + rapport Excel
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import os
import sys
from pathlib import Path

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Font, PatternFill
from openpyxl.worksheet.datavalidation import DataValidation

from . import catalogue as cat
from . import rapport
from .collecte import domaine, relever
from .decouverte import candidats_serpapi, candidats_sitemap, urls_du_site

BASE = Path(os.environ.get("VEILLE_DOSSIER", Path(__file__).resolve().parent.parent))
DONNEES = BASE / "donnees"
RAPPORTS = BASE / "rapports"
CATALOGUE = DONNEES / "catalogue.csv"
SITES = DONNEES / "sites.csv"
CORRESP = DONNEES / "correspondances.csv"
HISTO = DONNEES / "historique.csv"
CANDIDATS = DONNEES / "candidats_a_valider.xlsx"

COL_CORRESP = ["ref", "enseigne", "url", "comparable", "ratio", "actif", "note"]
COL_HISTO = ["date", "ref", "enseigne", "url", "statut", "prix", "port", "disponible", "titre",
             "gtin", "source", "detail", "alertes"]


def lire_csv(p: Path) -> list[dict]:
    if not p.exists():
        return []
    with p.open(encoding="utf-8") as f:
        return list(csv.DictReader(f))


def ecrire_csv(p: Path, lignes: list[dict], colonnes: list[str], ajout: bool = False) -> None:
    neuf = not p.exists() or not ajout
    with p.open("a" if ajout else "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=colonnes, extrasaction="ignore")
        if neuf:
            w.writeheader()
        w.writerows(lignes)


def cmd_catalogue(a):
    lignes = cat.depuis_oxatis(Path(a.export))
    cat.ecrire(lignes, CATALOGUE)
    print(f"{len(lignes)} produits enregistrés dans {CATALOGUE}")


def cmd_sites(a):
    for s in lire_csv(SITES):
        print(f"{s['mode']:<10} {s['enseigne']:<28} {s['domaine']}")


def cmd_decouvrir(a):
    produits = lire_csv(CATALOGUE)
    deja = {(c["ref"], c["enseigne"]) for c in lire_csv(CORRESP)}
    sites = [s for s in lire_csv(SITES) if s["mode"] == "direct" and s["domaine"]]
    if a.site:
        sites = [s for s in sites if a.site in s["domaine"]]
    tous = []
    for s in sites:
        print(f"Lecture du plan du site {s['domaine']}…", flush=True)
        urls = urls_du_site(s["domaine"])
        print(f"  {len(urls)} pages publiées")
        a_chercher = [p for p in produits if (p["ref"], s["enseigne"]) not in deja]
        tous += candidats_sitemap(a_chercher, s["enseigne"], urls, seuil=a.seuil)
    _ecrire_candidats(tous, garder_autres=[s["enseigne"] for s in sites])
    print(f"{len(tous)} pages proposées dans {CANDIDATS}. Mettez « oui » ou « non » dans la colonne "
          f"« valider », puis lancez : python -m veille valider")


def cmd_rechercher(a):
    produits = lire_csv(CATALOGUE)
    suivis = {c["ref"] for c in lire_csv(CORRESP)}
    a_chercher = [p for p in produits if a.tous or p["ref"] not in suivis][: a.max]
    tous = []
    for i, p in enumerate(a_chercher, 1):
        requete = p["nom"].split(" - ")[0].split(" – ")[0][:80]
        print(f"[{i}/{len(a_chercher)}] {requete}", flush=True)
        tous += [c for c in candidats_serpapi(p, requete) if c["score"] >= a.seuil]
    _ecrire_candidats(tous)
    print(f"{len(tous)} pages proposées dans {CANDIDATS}.")


def _lire_candidats() -> list[dict]:
    if not CANDIDATS.exists():
        return []
    rows = load_workbook(CANDIDATS, read_only=True).active.iter_rows(values_only=True)
    ent = list(next(rows))
    return [dict(zip(ent, r)) for r in rows]


def _ecrire_candidats(lignes: list[dict], garder_autres: list[str] | None = None) -> None:
    """Écrit le fichier à valider. Avec garder_autres, conserve les lignes (et les « oui »
    déjà saisis) des enseignes qui ne sont pas dans cette liste."""
    anciennes = []
    if garder_autres is not None:
        anciennes = [l for l in _lire_candidats() if l.get("enseigne") not in garder_autres]
    wb = Workbook()
    ws = wb.active
    ws.title = "À valider"
    cols = ["valider", "comparable", "ratio", "ref", "nom_duhalle", "enseigne", "titre_concurrent", "score", "url", "source"]
    ws.append(cols)
    for c in ws[1]:
        c.font = Font(bold=True)
        c.fill = PatternFill("solid", fgColor="DDDDDD")
    for l in anciennes:
        ws.append([l.get(c, "") for c in cols])
    for l in sorted(lignes, key=lambda l: (l["ref"], -l["score"])):
        ws.append(["", "équivalent", l.get("ratio", 1)] + [l.get(c, "") for c in cols[3:]])
    dv = DataValidation(type="list", formula1='"oui,non"', allow_blank=True)
    dv2 = DataValidation(type="list", formula1='"identique,équivalent,produit Duhallé revendu,pas comparable"',
                         allow_blank=True)
    ws.add_data_validation(dv)
    ws.add_data_validation(dv2)
    dv.add(f"A2:A{max(2, ws.max_row)}")
    dv2.add(f"B2:B{max(2, ws.max_row)}")
    for col, w in zip("ABCDEFGHIJ", (9, 22, 7, 12, 50, 20, 50, 7, 60, 9)):
        ws.column_dimensions[col].width = w
    ws.freeze_panes = "A2"
    ws.auto_filter.ref = ws.dimensions
    CANDIDATS.parent.mkdir(parents=True, exist_ok=True)
    wb.save(CANDIDATS)


def cmd_valider(a):
    if not CANDIDATS.exists():
        sys.exit("Aucun fichier de candidats : lancez d'abord « python -m veille decouvrir ».")
    ws = load_workbook(CANDIDATS, read_only=True).active
    rows = ws.iter_rows(values_only=True)
    ent = list(next(rows))
    existantes = lire_csv(CORRESP)
    cles = {(c["ref"], c["url"]) for c in existantes}
    nouv = 0
    for r in rows:
        d = dict(zip(ent, r))
        if str(d.get("valider") or "").strip().lower() != "oui":
            continue
        if (str(d["ref"]), d["url"]) in cles:
            continue
        existantes.append({"ref": str(d["ref"]), "enseigne": d["enseigne"], "url": d["url"],
                           "comparable": d.get("comparable") or "équivalent",
                           "ratio": d.get("ratio") or 1, "actif": "oui", "note": ""})
        nouv += 1
    ecrire_csv(CORRESP, existantes, COL_CORRESP)
    print(f"{nouv} correspondances ajoutées ({len(existantes)} au total).")


def cmd_releve(a):
    date = a.date or dt.date.today().isoformat()
    produits = lire_csv(CATALOGUE)
    corresp = [c for c in lire_csv(CORRESP) if c.get("actif", "oui") == "oui"]
    a_lire = list(corresp)
    if not a.sans_duhalle:
        a_lire += [{"ref": p["ref"], "enseigne": "Duhallé", "url": p["url"], "comparable": "identique"}
                   for p in produits if p.get("url")]
    if a.essai:
        a_lire = a_lire[: a.essai]
    print(f"{len(a_lire)} pages à lire sur {len({domaine(l['url']) for l in a_lire})} sites…", flush=True)
    res = relever(a_lire, pause=a.pause)
    for r in res:
        r["date"] = date
    historique = lire_csv(HISTO)
    ecrire_csv(HISTO, res, COL_HISTO, ajout=True)
    analyse = rapport.analyser(produits, res, historique, date)
    chemin = rapport.ecrire(RAPPORTS, date, *analyse)
    ok = sum(r["statut"] == "ok" for r in res)
    print(f"{ok}/{len(res)} prix lus. Rapport : {chemin}")


def main(argv=None):
    p = argparse.ArgumentParser(prog="veille", description="Veille prix Duhallé")
    sp = p.add_subparsers(dest="cmd", required=True)
    s = sp.add_parser("catalogue")
    s.add_argument("export")
    s.set_defaults(f=cmd_catalogue)
    sp.add_parser("sites").set_defaults(f=cmd_sites)
    s = sp.add_parser("decouvrir")
    s.add_argument("--site")
    s.add_argument("--seuil", type=float, default=0.5)
    s.set_defaults(f=cmd_decouvrir)
    s = sp.add_parser("rechercher")
    s.add_argument("--max", type=int, default=50, help="nombre de recherches (1 recherche = 1 crédit API)")
    s.add_argument("--seuil", type=float, default=0.4)
    s.add_argument("--tous", action="store_true", help="aussi les produits déjà suivis")
    s.set_defaults(f=cmd_rechercher)
    sp.add_parser("valider").set_defaults(f=cmd_valider)
    s = sp.add_parser("releve")
    s.add_argument("--essai", type=int, help="ne lire que les N premières pages")
    s.add_argument("--pause", type=float, default=6.0)
    s.add_argument("--date")
    s.add_argument("--sans-duhalle", action="store_true")
    s.set_defaults(f=cmd_releve)
    a = p.parse_args(argv)
    a.f(a)


if __name__ == "__main__":
    main()

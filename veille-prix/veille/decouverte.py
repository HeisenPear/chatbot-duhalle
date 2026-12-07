"""Trouver, une fois, la page de chaque produit Duhallé chez chaque concurrent.

Deux sources, au choix :
1. Plan du site (sitemap.xml) des concurrents « directs » : gratuit. On récupère
   les URL produit publiées par le site lui-même et on les rapproche des noms
   Duhallé par leurs mots et leurs mesures (10 L, 48 places, 500 g…).
2. API de recherche Google Shopping (SerpApi) pour les grandes plateformes ou
   les produits non trouvés : payant, clé dans la variable SERPAPI_KEY.

Le résultat est un fichier de candidats à valider à la main, jamais une
correspondance définitive : c'est Antoine qui coche « oui » ou « non ».
"""
from __future__ import annotations

import gzip
import os
import re
import time
from defusedxml import ElementTree as ET
from defusedxml.common import DefusedXmlException

import requests

from .collecte import USER_AGENT, domaine
from .rapprochement import score

MAX_SITEMAPS = 60
MAX_URLS = 50000
MOTS_NON_PRODUIT = re.compile(r"/(blog|actualite|news|cms|content|page|categorie|category|tag|marque|brand)s?/", re.I)


def _get(session: requests.Session, url: str) -> bytes | None:
    try:
        r = session.get(url, timeout=30)
    except requests.RequestException:
        return None
    if not r.ok:
        return None
    data = r.content
    if url.endswith(".gz") or data[:2] == b"\x1f\x8b":
        try:
            data = gzip.decompress(data)
        except OSError:
            return None
    return data


def urls_du_site(dom: str, pause: float = 2.0) -> list[str]:
    """Toutes les URL publiées dans les sitemaps du site (index compris)."""
    s = requests.Session()
    s.headers["User-Agent"] = USER_AGENT
    a_lire: list[str] = []
    robots = _get(s, f"https://{dom}/robots.txt") or b""
    for ligne in robots.decode("utf-8", "ignore").splitlines():
        if ligne.lower().startswith("sitemap:"):
            a_lire.append(ligne.split(":", 1)[1].strip())
    if not a_lire:
        a_lire = [f"https://{dom}/sitemap.xml", f"https://{dom}/sitemap_index.xml"]

    vus, urls = set(), []
    while a_lire and len(vus) < MAX_SITEMAPS and len(urls) < MAX_URLS:
        sm = a_lire.pop(0)
        if sm in vus:
            continue
        vus.add(sm)
        data = _get(s, sm)
        time.sleep(pause)
        if not data:
            continue
        try:
            racine = ET.fromstring(data)
        except (ET.ParseError, DefusedXmlException):
            continue
        balise = racine.tag.split("}")[-1]
        locs = [e.text.strip() for e in racine.iter() if e.tag.endswith("loc") and e.text]
        if balise == "sitemapindex":
            # les sitemaps produits d'abord
            a_lire.extend(sorted(locs, key=lambda u: 0 if re.search(r"product|produit", u, re.I) else 1))
        else:
            urls.extend(u for u in locs if not MOTS_NON_PRODUIT.search(u))
    return urls


def texte_url(url: str) -> str:
    chemin = url.split("?", 1)[0].rstrip("/").rsplit("/", 1)[-1]
    chemin = re.sub(r"\.(html?|php|aspx?)$", "", chemin)
    chemin = re.sub(r"^\d+[-_]", "", chemin)  # identifiant PrestaShop « 123-nom »
    return chemin.replace("-", " ").replace("_", " ")


def candidats_sitemap(catalogue: list[dict], enseigne: str, urls: list[str],
                      seuil: float = 0.5, par_produit: int = 3) -> list[dict]:
    textes = [(u, texte_url(u)) for u in urls]
    out = []
    for p in catalogue:
        notes = sorted(((score(p["nom"], t), u) for u, t in textes), reverse=True)
        for sc, u in notes[:par_produit]:
            if sc >= seuil:
                out.append({"ref": p["ref"], "nom_duhalle": p["nom"], "enseigne": enseigne,
                            "url": u, "titre_concurrent": texte_url(u), "score": sc,
                            "prix_vu": "", "source": "sitemap"})
    return out


def candidats_serpapi(produit: dict, requete: str, cle: str | None = None) -> list[dict]:
    """Une recherche Google Shopping France via SerpApi."""
    cle = cle or os.environ.get("SERPAPI_KEY")
    if not cle:
        raise RuntimeError("SERPAPI_KEY manquante")
    r = requests.get("https://serpapi.com/search.json", timeout=60, params={
        "engine": "google_shopping", "q": requete, "gl": "fr", "hl": "fr",
        "location": "France", "api_key": cle,
    })
    r.raise_for_status()
    out = []
    for it in r.json().get("shopping_results", []):
        url = it.get("link") or it.get("product_link") or ""
        titre = it.get("title", "")
        out.append({"ref": produit["ref"], "nom_duhalle": produit["nom"],
                    "enseigne": it.get("source", domaine(url)), "url": url,
                    "titre_concurrent": titre, "score": score(produit["nom"], titre),
                    "prix_vu": it.get("extracted_price", ""), "source": "serpapi"})
    return out

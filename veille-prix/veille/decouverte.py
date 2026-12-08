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
import sys
import time
from urllib.parse import urlsplit
from defusedxml import ElementTree as ET
from defusedxml.common import DefusedXmlException

import requests

from .collecte import USER_AGENT, domaine
from .rapprochement import lot, score

MAX_SITEMAPS = 60
MAX_URLS = 50000
MOTS_NON_PRODUIT = re.compile(r"/(blog|actualite|news|cms|content|page|categorie|category|tag|marque|brand)s?/", re.I)


EXTENSIONS_MEDIA = re.compile(r"\.(jpe?g|png|gif|webp|svg|pdf|mp4|avif)(\?|$)", re.I)
SEGMENT_LANGUE = re.compile(r"^[a-z]{2}(-[a-z]{2})?$", re.I)


def _get(session: requests.Session, url: str, essais: int = 2) -> bytes | None:
    for i in range(essais):
        try:
            r = session.get(url, timeout=60)
        except requests.RequestException as e:
            print(f"  ! {url} : {type(e).__name__}" + (" (nouvel essai)" if i + 1 < essais else ""),
                  file=sys.stderr, flush=True)
            time.sleep(5)
            continue
        if r.status_code in (403, 429) or b"Just a moment" in r.content[:3000]:
            print(f"  ! {url} : HTTP {r.status_code}, site protégé contre les robots "
                  f"(passer ce site en mode api dans sites.csv)", file=sys.stderr, flush=True)
            return None
        if not r.ok:
            print(f"  ! {url} : HTTP {r.status_code}", file=sys.stderr, flush=True)
            return None
        break
    else:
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
        # seulement <url><loc> et <sitemap><loc>, pas <image:loc> ni <video:loc>
        locs = [e.text.strip() for e in racine.iter()
                if e.tag.split("}")[-1] == "loc" and not re.search(r"image|video|news", e.tag.split("}")[0])
                and e.text]
        if balise == "sitemapindex":
            # les sitemaps produits d'abord
            a_lire.extend(sorted(locs, key=lambda u: 0 if re.search(r"product|produit", u, re.I) else 1))
        else:
            urls.extend(u for u in locs if page_produit(u))
    return list(dict.fromkeys(urls))


def page_produit(url: str) -> bool:
    if MOTS_NON_PRODUIT.search(url) or EXTENSIONS_MEDIA.search(url):
        return False
    segments = [x for x in urlsplit(url).path.split("/") if x]
    # version d'une autre langue ou d'un autre pays (/en/, /fr-se/…) : on garde la française
    if segments and SEGMENT_LANGUE.match(segments[0]) and segments[0].lower() not in ("fr", "fr-fr"):
        return False
    return True


def texte_url(url: str) -> str:
    chemin = url.split("?", 1)[0].rstrip("/").rsplit("/", 1)[-1]
    chemin = re.sub(r"\.(html?|php|aspx?)$", "", chemin)
    chemin = re.sub(r"^\d+[-_]", "", chemin)  # identifiant PrestaShop « 123-nom »
    return chemin.replace("-", " ").replace("_", " ")


def ratio(nom_duhalle: str, titre: str) -> float:
    """Multiplicateur à appliquer au prix concurrent pour le ramener au lot Duhallé."""
    a, b = lot(nom_duhalle) or 1, lot(titre) or 1
    return round(a / b, 4)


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
                            "ratio": ratio(p["nom"], texte_url(u)), "prix_vu": "", "source": "sitemap"})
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
                    "ratio": ratio(produit["nom"], titre),
                    "prix_vu": it.get("extracted_price", ""), "source": "serpapi"})
    return out

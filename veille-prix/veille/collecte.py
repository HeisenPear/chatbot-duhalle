"""Relevé poli des pages produit des concurrents.

Règles (non négociables) :
- on respecte robots.txt ;
- une page à la fois par site, avec une pause entre deux pages ;
- on se présente honnêtement (User-Agent « VeillePrixDuhalle ») ;
- un site qui répond 403/429 ou un captcha est marqué « bloqué » pour ce
  relevé : on n'insiste pas et on ne contourne pas la protection.
"""
from __future__ import annotations

import time
import urllib.robotparser
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict
from urllib.parse import urlsplit

import requests

from .extraction import lire_page

USER_AGENT = "Mozilla/5.0 (compatible; VeillePrixDuhalle/1.0; +https://www.duhalle-boutique.fr)"
PAUSE_PAR_SITE = 6.0  # secondes entre deux pages d'un même site
DELAI = 25
MARQUES_BLOCAGE = ("captcha", "cf-chl", "datadome", "px-captcha", "access denied", "are you a robot")


def domaine(url: str) -> str:
    return urlsplit(url).netloc.lower().removeprefix("www.")


class Site:
    def __init__(self, dom: str, session: requests.Session):
        self.dom = dom
        self.session = session
        self.bloque: str | None = None
        self.robots = urllib.robotparser.RobotFileParser()
        try:
            r = session.get(f"https://{dom}/robots.txt", timeout=DELAI)
            self.robots.parse(r.text.splitlines() if r.ok else [])
        except requests.RequestException:
            self.robots.parse([])

    def autorise(self, url: str) -> bool:
        return self.robots.can_fetch(USER_AGENT, url)


def _lire(site: Site, url: str) -> dict:
    if site.bloque:
        return {"statut": "bloqué", "detail": site.bloque}
    if not site.autorise(url):
        return {"statut": "interdit robots.txt"}
    try:
        r = site.session.get(url, timeout=DELAI, allow_redirects=True)
    except requests.RequestException as e:
        return {"statut": "erreur", "detail": type(e).__name__}
    debut = r.text[:20000].lower()
    if r.status_code in (403, 429, 503) or any(m in debut for m in MARQUES_BLOCAGE):
        site.bloque = f"HTTP {r.status_code}"
        return {"statut": "bloqué", "detail": site.bloque}
    if r.status_code == 404 or r.status_code == 410:
        return {"statut": "page disparue"}
    if not r.ok:
        return {"statut": "erreur", "detail": f"HTTP {r.status_code}"}
    rel = lire_page(r.text)
    d = asdict(rel)
    d["alertes"] = "; ".join(rel.alertes)
    d["statut"] = "ok" if rel.prix is not None else "prix illisible"
    d["url_finale"] = r.url
    return d


def relever(lignes: list[dict], pause: float = PAUSE_PAR_SITE) -> list[dict]:
    """lignes : dicts avec au moins 'url'. Renvoie les mêmes dicts complétés."""
    par_site: dict[str, list[dict]] = {}
    for l in lignes:
        par_site.setdefault(domaine(l["url"]), []).append(l)

    def un_site(dom: str, items: list[dict]) -> list[dict]:
        s = requests.Session()
        s.headers.update({"User-Agent": USER_AGENT, "Accept-Language": "fr-FR,fr;q=0.9"})
        site = Site(dom, s)
        out = []
        for i, l in enumerate(items):
            if i:
                time.sleep(pause)
            out.append({**l, **_lire(site, l["url"])})
        return out

    resultats: list[dict] = []
    # les sites sont lus en parallèle, les pages d'un même site l'une après l'autre
    with ThreadPoolExecutor(max_workers=8) as ex:
        for r in ex.map(lambda kv: un_site(*kv), par_site.items()):
            resultats.extend(r)
    return resultats

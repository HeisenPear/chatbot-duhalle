"""Lecture du prix, du port et de la disponibilité sur une page produit.

On lit d'abord les données structurées que la plupart des boutiques publient
pour Google (JSON-LD schema.org Product/Offer), puis les balises microdata et
Open Graph. Pas de lecture « au pixel » : si une page ne publie rien de tout
ça, on renvoie None et la correspondance est signalée pour vérification.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field

from bs4 import BeautifulSoup


@dataclass
class Releve:
    prix: float | None = None
    devise: str | None = None
    port: float | None = None
    disponible: bool | None = None
    titre: str | None = None
    gtin: str | None = None
    source: str | None = None  # jsonld, microdata, opengraph
    alertes: list[str] = field(default_factory=list)


def nombre(v) -> float | None:
    """'1 234,50 €' -> 1234.5 ; 12 -> 12.0 ; None/'' -> None."""
    if v is None:
        return None
    if isinstance(v, (int, float)):
        return float(v)
    s = str(v).strip().replace(" ", "").replace(" ", "")
    s = re.sub(r"[^\d,.\-]", "", s)
    if not s:
        return None
    if "," in s and "." in s:
        # le dernier séparateur est le décimal
        if s.rfind(",") > s.rfind("."):
            s = s.replace(".", "").replace(",", ".")
        else:
            s = s.replace(",", "")
    else:
        s = s.replace(",", ".")
    try:
        return float(s)
    except ValueError:
        return None


def _types(o) -> set[str]:
    t = o.get("@type") if isinstance(o, dict) else None
    if isinstance(t, list):
        return {str(x).split("/")[-1] for x in t}
    return {str(t).split("/")[-1]} if t else set()


def _parcourir(o):
    """Tous les objets JSON-LD, y compris dans @graph et les listes."""
    if isinstance(o, list):
        for x in o:
            yield from _parcourir(x)
    elif isinstance(o, dict):
        yield o
        for k in ("@graph", "mainEntity", "itemListElement", "hasVariant"):
            if k in o:
                yield from _parcourir(o[k])


def _dispo(v) -> bool | None:
    if not v:
        return None
    v = str(v).lower()
    if any(k in v for k in ("instock", "limitedavailability", "onlineonly", "preorder")):
        return True
    if any(k in v for k in ("outofstock", "soldout", "discontinued")):
        return False
    return None


def _offre(offres) -> dict | None:
    """La première offre exploitable (une AggregateOffer donne son lowPrice)."""
    for o in _parcourir(offres):
        if not isinstance(o, dict):
            continue
        if "AggregateOffer" in _types(o) and nombre(o.get("lowPrice")) is not None:
            return {**o, "price": o.get("lowPrice")}
        p = o.get("price")
        if p is None and isinstance(o.get("priceSpecification"), (dict, list)):
            ps = o["priceSpecification"]
            ps = ps[0] if isinstance(ps, list) and ps else ps
            p = ps.get("price") if isinstance(ps, dict) else None
            if p is not None:
                o = {**o, "price": p, "priceCurrency": o.get("priceCurrency") or ps.get("priceCurrency")}
        if nombre(p) is not None:
            return o
    return None


def _port(offre: dict) -> float | None:
    sd = offre.get("shippingDetails")
    for s in _parcourir(sd) if sd else []:
        r = s.get("shippingRate") if isinstance(s, dict) else None
        if isinstance(r, dict):
            v = nombre(r.get("value"))
            if v is not None:
                return v
    return None


def depuis_jsonld(soup: BeautifulSoup) -> Releve | None:
    for script in soup.find_all("script", type=re.compile("ld\\+json", re.I)):
        texte = script.string or script.get_text() or ""
        try:
            data = json.loads(texte)
        except (json.JSONDecodeError, TypeError):
            # certaines boutiques laissent des virgules finales
            try:
                data = json.loads(re.sub(r",\s*([}\]])", r"\1", texte))
            except (json.JSONDecodeError, TypeError):
                continue
        for o in _parcourir(data):
            if not (_types(o) & {"Product", "ProductGroup", "IndividualProduct"}):
                continue
            offre = _offre(o.get("offers")) if o.get("offers") else None
            if not offre:
                continue
            return Releve(
                prix=nombre(offre.get("price")),
                devise=offre.get("priceCurrency"),
                port=_port(offre),
                disponible=_dispo(offre.get("availability")),
                titre=o.get("name"),
                gtin=str(o.get("gtin13") or o.get("gtin") or o.get("ean") or "") or None,
                source="jsonld",
            )
    return None


def depuis_microdata(soup: BeautifulSoup) -> Releve | None:
    el = soup.find(attrs={"itemprop": "price"})
    if not el:
        return None
    prix = nombre(el.get("content") or el.get_text())
    if prix is None:
        return None
    dev = soup.find(attrs={"itemprop": "priceCurrency"})
    dispo = soup.find(attrs={"itemprop": "availability"})
    nom = soup.find(attrs={"itemprop": "name"})
    gtin = soup.find(attrs={"itemprop": re.compile("^gtin")})
    return Releve(
        prix=prix,
        devise=(dev.get("content") or dev.get_text().strip()) if dev else None,
        disponible=_dispo((dispo.get("href") or dispo.get("content")) if dispo else None),
        titre=nom.get_text(" ", strip=True) if nom else None,
        gtin=(gtin.get("content") or gtin.get_text().strip()) if gtin else None,
        source="microdata",
    )


def depuis_opengraph(soup: BeautifulSoup) -> Releve | None:
    def meta(*noms):
        for n in noms:
            m = soup.find("meta", attrs={"property": n}) or soup.find("meta", attrs={"name": n})
            if m and m.get("content"):
                return m["content"]
        return None

    prix = nombre(meta("product:price:amount", "og:price:amount"))
    if prix is None:
        return None
    return Releve(
        prix=prix,
        devise=meta("product:price:currency", "og:price:currency"),
        disponible=_dispo(meta("product:availability", "og:availability")),
        titre=meta("og:title"),
        source="opengraph",
    )


def lire_page(html: str) -> Releve:
    soup = BeautifulSoup(html, "html.parser")
    for f in (depuis_jsonld, depuis_microdata, depuis_opengraph):
        r = f(soup)
        if r and r.prix is not None:
            if r.devise and r.devise.upper() != "EUR":
                r.alertes.append(f"devise {r.devise}")
            if r.prix <= 0:
                r.alertes.append("prix nul")
            return r
    return Releve(alertes=["aucun prix lisible sur la page"])

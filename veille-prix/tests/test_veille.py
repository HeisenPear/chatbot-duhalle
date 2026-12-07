import http.server
import threading

import pytest

from veille.extraction import lire_page, nombre
from veille.rapprochement import mesures, score
from veille import rapport, collecte


def test_nombre():
    assert nombre("1 234,50 €") == 1234.5
    assert nombre("12.90") == 12.9
    assert nombre("1.234,5") == 1234.5
    assert nombre("") is None


def test_jsonld_graph_et_port():
    html = """<script type="application/ld+json">{"@context":"https://schema.org","@graph":[
      {"@type":"BreadcrumbList"},
      {"@type":"Product","name":"Dame-jeanne 10 L","gtin13":"3242770000386",
       "offers":{"@type":"Offer","price":"16,90","priceCurrency":"EUR",
         "availability":"https://schema.org/InStock",
         "shippingDetails":{"@type":"OfferShippingDetails","shippingRate":{"value":"7.90","currency":"EUR"}}}}]}
    </script>"""
    r = lire_page(html)
    assert (r.prix, r.port, r.disponible, r.gtin, r.source) == (16.9, 7.9, True, "3242770000386", "jsonld")


def test_jsonld_aggregate_et_virgule_finale():
    html = """<script type="application/ld+json">{"@type":["Product"],"name":"Casier",
      "offers":{"@type":"AggregateOffer","lowPrice":24.5,"highPrice":30,"priceCurrency":"EUR",},}</script>"""
    assert lire_page(html).prix == 24.5


def test_microdata_et_opengraph():
    md = '<div itemscope itemtype="https://schema.org/Product"><h1 itemprop="name">Bonde</h1>' \
         '<span itemprop="price" content="3.10">3,10 €</span><link itemprop="availability" href="https://schema.org/OutOfStock"></div>'
    r = lire_page(md)
    assert (r.prix, r.disponible, r.source) == (3.1, False, "microdata")
    og = '<meta property="product:price:amount" content="9,99"><meta property="product:price:currency" content="EUR">'
    assert lire_page(og).prix == 9.99
    assert lire_page("<p>rien</p>").prix is None


def test_rapprochement_mesures():
    assert mesures("Dame-jeanne 10 L - Verre") == {"10l"}
    assert mesures("Cire 500 grammes") == {"500g"}
    assert score("Dame-jeanne 10 L verre panier plastique", "dame jeanne 15 l panier") == 0
    assert score("Dame-jeanne 10 L verre panier plastique", "dame jeanne 10 l verre panier plastique") == 1
    assert score("Casier Range bouteilles 48 places", "casier 48 places acier") > 0.3


def test_rapport():
    cat = [{"ref": "A", "nom": "Produit A", "categorie": "X", "prix_ttc": "10", "prix_promo_ttc": ""}]
    rel = [
        {"ref": "A", "enseigne": "Duhallé", "url": "d", "statut": "ok", "prix": 10.0},
        {"ref": "A", "enseigne": "C1", "url": "u1", "statut": "ok", "prix": 9.0, "comparable": "équivalent"},
        {"ref": "A", "enseigne": "C2", "url": "u2", "statut": "ok", "prix": 13.0, "comparable": "équivalent"},
        {"ref": "A", "enseigne": "C3", "url": "u3", "statut": "bloqué"},
    ]
    histo = [{"date": "2026-11-30", "ref": "A", "enseigne": "C1", "url": "u1", "statut": "ok", "prix": "10"}]
    produits, offres, mouv, alertes, verif = rapport.analyser(cat, rel, histo, "2026-12-07")
    p = produits[0]
    assert p["mediane_marche"] == 11 and p["verdict"] == "Moins cher" and p["nb_offres"] == 2
    assert mouv[0]["variation_pct"] == -10.0
    assert any(a["type"] == "Concurrent moins cher" for a in alertes)
    assert verif[0]["statut"] == "bloqué"


class _H(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_GET(self):
        pages = {
            "/robots.txt": (200, "User-agent: *\nDisallow: /prive/\n"),
            "/p1": (200, '<meta property="product:price:amount" content="5.50">'),
            "/prive/p2": (200, '<meta property="product:price:amount" content="1">'),
            "/bloque": (403, "Access denied"),
        }
        code, body = pages.get(self.path, (404, ""))
        self.send_response(code)
        self.end_headers()
        self.wfile.write(body.encode())


@pytest.fixture
def serveur(monkeypatch):
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    hote = f"127.0.0.1:{srv.server_port}"
    # le module lit robots.txt en https : on le redirige vers http pour le test
    orig = collecte.Site.__init__

    def init(self, dom, session):
        get = session.get
        session.get = lambda u, **k: get(u.replace("https://", "http://"), **k)
        orig(self, dom, session)
    monkeypatch.setattr(collecte.Site, "__init__", init)
    yield f"http://{hote}"
    srv.shutdown()


def test_collecte_politesse(serveur):
    lignes = [{"url": f"{serveur}/p1"}, {"url": f"{serveur}/prive/p2"},
              {"url": f"{serveur}/bloque"}, {"url": f"{serveur}/p1?x=2"}, {"url": f"{serveur}/absent"}]
    res = {r["url"].split("/", 3)[-1]: r for r in collecte.relever(lignes, pause=0)}
    assert res["p1"]["statut"] == "ok" and res["p1"]["prix"] == 5.5
    assert res["prive/p2"]["statut"] == "interdit robots.txt"
    assert res["bloque"]["statut"] == "bloqué"
    # après un blocage, on n'insiste plus sur ce site pendant ce relevé
    assert res["p1?x=2"]["statut"] == "bloqué"
    assert res["absent"]["statut"] == "bloqué"


def test_decouverte_sitemap():
    from veille.decouverte import candidats_sitemap, texte_url
    assert texte_url("https://x.fr/123-dame-jeanne-10-l-panier.html") == "dame jeanne 10 l panier"
    cat = [{"ref": "A", "nom": "Dame-jeanne 10 L - Verre Transparent, Entourage Plastique"}]
    urls = ["https://x.fr/12-dame-jeanne-15-l-verre-panier-plastique.html",
            "https://x.fr/13-dame-jeanne-10-l-verre-transparent-panier-plastique.html",
            "https://x.fr/blog/dame-jeanne-10-l-verre-transparent"]
    c = candidats_sitemap(cat, "X", [u for u in urls if "/blog/" not in u])
    assert [x["url"] for x in c] == [urls[1]]


def test_modeles_accessoires_et_lots():
    from veille.rapprochement import lot
    from veille.decouverte import page_produit, ratio
    nom = "Hachoir Électrique N°12 Reber 500 W"
    assert score(nom, "hachoir a viande electrique reber n12 500 w") == 1
    assert score(nom, "hachoir a viande electrique reber n32 1200 w") == 0
    assert score(nom, "grille 16 mm pour hachoir reber n12") < 0.6
    assert score("Hachoir Manuel Fonte N°10", "hachoir a viande manuel nº8 le parfait") == 0
    assert lot("50 Capsules PVC Rétractables Rouge") == 50
    assert lot("bouchons mecaniques tete plastique par 100") == 100
    assert lot("Dame-jeanne 5 L") is None
    assert ratio("50 Capsules PVC", "capsule retractable pvc rouge") == 50
    assert ratio("50 Bouchons Mécaniques", "bouchons mecaniques par 100") == 0.5
    assert not page_produit("https://tompress.com/638-large_default/bouchons.jpg")
    assert not page_produit("https://leparfait.com/fr-se/products/hachoir")
    assert page_produit("https://leparfait.com/fr/products/hachoir")
    assert page_produit("https://tompress.com/produits/9966-vinaigrier-en-chene-3-litres.html")


def test_rapport_ratio():
    cat = [{"ref": "A", "nom": "50 Capsules", "categorie": "X", "prix_ttc": "12", "prix_promo_ttc": ""}]
    rel = [{"ref": "A", "enseigne": "C1", "url": "u", "statut": "ok", "prix": 0.31, "ratio": "50"}]
    produits, offres, *_ = rapport.analyser(cat, rel, [], "2026-12-07")
    assert produits[0]["prix_min"] == 15.5 and "ramené au lot" in offres[0]["offre"]

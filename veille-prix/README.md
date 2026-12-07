# Veille prix Duhallé

Outil maison de veille des prix concurrents, sur le principe de Prisync ou Netrivals : on associe **une fois** chaque produit Duhallé à sa page chez chaque concurrent, puis l'outil relit ces pages **chaque lundi** et produit un rapport Excel.

Il tourne sur un ordinateur de la boutique, Mac ou PC Windows (relevé automatique chaque lundi à 9 h). Rien n'est envoyé ailleurs.

## Installation (une fois)

- **Mac** : copier le dossier `veille-prix`, puis double-cliquer sur `mac/installer.command` (clic droit > Ouvrir la première fois). Il crée l'environnement Python et programme le relevé du lundi 9 h (lancé au réveil si le Mac dormait à ce moment-là).
- **Windows** : copier le dossier, puis double-cliquer sur `windows\installer.bat`. Il installe Python si besoin, les modules, puis la tâche planifiée « Veille prix Duhalle » (lundi 9 h, ou au démarrage suivant si le PC était éteint).

Les raccourcis ci-dessous existent dans `mac/` (`.command`) et dans `windows/` (`.bat`).

## Utilisation

| Fichier | Quand | Ce qu'il fait |
|---|---|---|
| `windows\mettre-a-jour-catalogue.bat` | après un nouvel export Oxatis | Glisser l'export `.xlsx` dessus : met à jour `donnees\catalogue.csv` |
| `windows\decouvrir.bat` | au départ, puis de temps en temps | Lit le plan (sitemap) des sites concurrents et propose des pages dans `donnees\candidats_a_valider.xlsx` |
| `windows\valider.bat` | après avoir rempli la colonne « valider » | Ajoute les « oui » à `donnees\correspondances.csv` |
| `windows\releve-maintenant.bat` | quand on veut | Fait le relevé tout de suite et ouvre le rapport |
| *(automatique)* `windows\lancer-releve.bat` | chaque lundi | Relevé + rapport, journal dans `rapports\journal.txt` |

## Les fichiers

- `donnees\catalogue.csv` : les produits Duhallé (depuis l'export Oxatis).
- `donnees\sites.csv` : les concurrents. `mode = direct` : on lit leurs pages ; `mode = api` : grandes plateformes (Amazon, Cdiscount, Leroy Merlin, ManoMano…) qui bloquent la lecture automatique, suivies par la recherche Google Shopping payante (`python -m veille rechercher`, clé `SERPAPI_KEY`).
- `donnees\correspondances.csv` : produit Duhallé ↔ page concurrente. On peut l'ouvrir dans Excel pour ajouter une URL à la main ou passer `actif` à `non`.
- `donnees\historique.csv` : tous les prix relevés, datés.
- `rapports\veille_AAAA-MM-JJ.xlsx` : Synthèse, Par produit, Mouvements (concurrents qui ont bougé de 3 % ou plus), Alertes (concurrent moins cher, prix du site différent de l'export), Détail des offres, À vérifier (pages bloquées, disparues ou sans prix lisible).
- `rapports\produits.csv` et `rapports\offres.csv` : même format que le tableau de bord de la veille du 03/12.

## Comment le prix est lu

L'outil lit les données que les boutiques publient pour Google (schema.org `Product`/`Offer` en JSON-LD, sinon microdata ou Open Graph). Il ne « devine » pas un prix dans le texte de la page : si rien n'est publié, la ligne part dans « À vérifier ».

## Règles de politesse

- `robots.txt` respecté ;
- une page à la fois par site, 6 secondes entre deux pages ;
- l'outil se présente sous son nom (`VeillePrixDuhalle`) ;
- un site qui bloque (403, 429, captcha) est noté « bloqué » et laissé de côté pour ce relevé. On ne contourne pas les protections.

## Pour le développeur

```
pip install -r requirements.txt pytest
python -m pytest tests
python -m veille --help
```

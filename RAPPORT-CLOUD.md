# Rapport — Bayonne en 7 couches

Branche `claude/bayonne-7-couches`, rien n'est en ligne.

## Ce qui est fait

**1. Pipeline Python reproductible** (`pipeline/septcouches/`). Il prend un code INSEE et produit les 7 couches pour n'importe quelle commune française :
- `sources.py` : récupère les données ouvertes, en anonyme et sans clé. Sources : geo.api.gouv.fr, WFS Géoplateforme (BD TOPO bâti/végétation/hydro, CLC 2018, INSEE Filosofi 200 m), service altimétrique RGE ALTI, Géorisques EAIP (cours d'eau et submersion), Overpass OSM (avec rotation de miroirs) et GTFS. Tout le brut est mis en cache dans `data/raw/<insee>/` (non versionné), donc le pipeline se rejoue hors ligne avec `--hors-ligne`.
- `access.py` : graphe piéton OSM et plus courts chemins multi-sources (scipy) pour calculer les temps de marche réels à 4,8 km/h.
- `analysis.py` : les 7 couches et leurs indicateurs. On y trouve l'entropie d'orientation des rues (méthode Boeing), la population INSEE répartie sur les surfaces de plancher résidentielles, la part des habitants à 5 ou 10 min d'un parc ou d'un arrêt, et « ville des 10 minutes » (boulangerie + alimentation + pharmacie + école). Il croise aussi le bâti et la population avec la zone inondable.
- `export.py` : JSON compacts en mètres relatifs au centre, pour la page web, plus une image de relief.
- `poster.py` : affiche A2 en PDF vectoriel, carrousel de 10 images 1080×1350, image OG 1200×630 et image de la pile.

**2. Page web scrollytelling** (`web/`, Vite + deck.gl)
- Les 7 calques s'empilent en 3D isométrique un par un au défilement. Chaque couche a sa carte de texte, un chiffre clé, une légende et ses sources. Pour le bâti, la caméra plonge sur le foyer le plus dense (Grand et Petit Bayonne).
- Étapes suivantes : « Sept calques, une ville » (calques rabattus), « La ville des 10 minutes » (rues colorées par minutes de marche, bascule panier du quotidien / arrêt fréquent), « Qui a les pieds dans l'eau ? » (bâtiments en zone inondable en rouge).
- Générateur : choix de la ville, tableau comparatif, téléchargement de l'affiche et du carrousel, commande pour ajouter une commune.
- La page existe en FR, EN et ES (`?lang=`, sinon langue du navigateur). Elle est responsive : sur mobile, la zone 3D est en haut et les cartes de texte en bas.
- Accessibilité :
  - lien d'évitement ;
  - navigation au clavier, avec la pile de couches cliquable ;
  - `aria-current`, et `aria-label` de la vue mis à jour à chaque étape ;
  - tous les chiffres sont écrits en texte ;
  - `prefers-reduced-motion` est respecté ;
  - un message de repli s'affiche sans WebGL.

**3. Villes calculées** : Bayonne, Biarritz, Anglet, Pau.

| Ville | Artificialisé | Hauteur moy. | Parc à 5 min | Quotidien à 10 min | Zone inondable (surface / habitants) |
|---|---|---|---|---|---|
| Bayonne | 62 % | 9,1 m | 41 % | 60 % | 35 % / 23 % |
| Biarritz | 90 % | 8,5 m | 41 % | 71 % | 6,5 % / 6 % |
| Anglet | 85 % | 6,8 m | 25 % | 45 % | 20 % / 15 % |
| Pau | 72 % | 8,7 m | 53 % | 76 % | 15 % / 10 % |

Bayonne en quelques chiffres :
- 13 276 bâtiments ;
- 545 km de voies, dont 34 % réservés aux piétons et aux vélos ;
- indice d'ordre des rues de 0,01, soit des orientations très dispersées ;
- l'arrêt « Mairie de Bayonne » voit passer 517 bus un mardi ;
- environ 12 550 habitants vivent dans l'enveloppe inondable.

**4. Tests**
- Pipeline : 14 tests pytest, sans réseau (graphe, Dijkstra, dasymétrie, orientation, GTFS, OSM, export) plus un test d'intégration sur le cache de Bayonne. Résultat : 14/14 OK.
- Web : 9 tests Playwright × 2 formats (bureau 1440 et mobile 390), dont un contrôle axe-core sans violation grave. Résultat : 18/18 OK.

## Lancer en local

```bash
# pipeline (Python 3.12)
uv venv .venv -p 3.12 && uv pip install -p .venv -r pipeline/requirements.txt
cd pipeline
../.venv/bin/python -m septcouches build 64102        # une commune (code INSEE), 15 s depuis le cache, 2 à 6 min la première fois
../.venv/bin/python -m septcouches build-all          # les communes de pipeline/villes.json
../.venv/bin/python -m septcouches affiche bayonne    # affiche A2 + carrousel + OG
../.venv/bin/python -m pytest -q

# web
cd web && npm install
npm run dev            # http://localhost:5173
npm run build && npm run preview   # http://localhost:4173
npx playwright test    # tests bureau + mobile
node scripts/shot.mjs http://localhost:4173/ ../captures/vX 1440 900   # captures de chaque étape
node scripts/video.mjs                                                 # vidéo 9:16
```

Pour une nouvelle commune avec un réseau de bus, ajouter son flux GTFS dans `pipeline/villes.json`. Sans GTFS, le pipeline se rabat sur les arrêts OSM, sans fréquences.

## Captures, vidéo, affiches

- `captures/v4/` : les 13 étapes en 1440×900. `captures/v4-mobile/` : les mêmes en 390×844. `captures/planche-mobile.png` : planche récapitulative.
- `videos/bayonne-7-couches-9x16.mp4` : démo verticale 1080×1920 d'environ 1 min (défilement automatique, Playwright + ffmpeg).
- `web/public/affiches/<ville>/affiche-A2.pdf` et `carrousel-1…10.png`, pour les 4 villes.
- `web/public/og/<ville>.png` : images de partage.
- `captures/lighthouse-mobile.json` : dernier passage Lighthouse.

## Ce qui reste

1. **Lighthouse ≥ 90 en performance n'est pas prouvé.**
   - Mesures obtenues : accessibilité 100, bonnes pratiques 100. Performance mobile : 50 au premier passage, puis 56 après le démarrage différé de la 3D.
   - Le premier passage a été mesuré sur une machine déjà chargée, le second sous une charge moyenne de 19 (`replayd`, l'enregistrement d'écran, à 120 % de CPU). Un troisième passage, fait pendant une mise en veille du Mac, est aberrant (affichage à 14,8 s) et je l'ai écarté.
   - En navigateur réel, le script principal ne prend que ~80 ms.
   - J'ai tout de même corrigé ce que je pouvais : la 3D (deck.gl, 220 ko gzip, plus ~3 Mo de données) ne démarre plus qu'à la première interaction, et une image statique de la pile est affichée en attendant.
   - À refaire sur une machine au calme. Si le score reste bas, il faudra fragmenter le parsing des données ou passer le bâti en attributs binaires.
2. **SEO 58** : c'est voulu, la page porte `noindex` puisque rien ne doit être publié. À retirer avant une mise en ligne.
3. **Jaca (Espagne)** : non fait. Il faudrait le Catastro INSPIRE pour le bâti, le SNCZI pour l'inondation et le CLC européen. Le pipeline actuel est français (IGN, INSEE, Géorisques).
4. **Pistes d'approfondissement** :
   - noms des classes Corine Land Cover traduits en EN/ES (ils restent en français) ;
   - OCS GE à la place de CLC quand il sera en WFS national ;
   - vidéos par ville ;
   - bâti en tuiles binaires pour les grandes villes.

## Décisions prises en autonomie

- **Fond de carte « maison »** (relief RGE ALTI ombré, eau BD TOPO, contour) plutôt que des tuiles externes : la page est autonome, sans clé ni politique d'usage de tuiles.
- **Inondation = EAIP Géorisques** (couverture nationale, WFS ouvert) plutôt que les PPRI, dont le zonage n'est pas homogène. C'est une enveloppe maximale, et la page le dit.
- **Occupation des sols = Corine Land Cover 2018**. L'OCS GE n'est pas disponible partout en WFS.
- **GTFS Txik Txak** : pris via l'URL stable data.gouv.fr, et non l'URL du producteur qui contient une clé d'API dans le lien.
- **« Arrêt fréquent »** = au moins 40 passages par jour un mardi type. Le « panier du quotidien » = boulangerie + alimentation + pharmacie + école.
- **Population par bâtiment** : carreaux INSEE 200 m répartis au prorata emprise × niveaux des bâtiments résidentiels (dasymétrie).
- **Thème sombre unique** pour faire ressortir les calques. Aucune bordure d'accent latérale sur les cartes : pastilles de couleur à la place.
- **3D lancée à la première interaction** (défilement, clic, clavier) pour la performance mobile.

## Décisions pour Bertrand

1. Faut-il publier un jour, et où ? Il faudra alors retirer `noindex` et respecter l'ODbL : les données dérivées d'OSM sont à rediffuser sous ODbL.
2. Quelles autres communes calculer ? Un ajout prend 2 à 6 min par commune.
3. Faut-il investir dans Jaca et l'Espagne, avec les sources espagnoles ?

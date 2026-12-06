# Sources de données et licences

Toutes les données sont téléchargées anonymement, sans clé ni inscription. Les réponses brutes sont mises en cache dans `data/raw/<code INSEE>/` (non versionné) ; la requête Overpass exacte est conservée dans `osm_query.txt`.

| Couche | Jeu de données | Producteur | Accès (anonyme) | Licence |
|---|---|---|---|---|
| Contour, population | API Découpage administratif | Etalab / INSEE | `https://geo.api.gouv.fr/communes/{insee}` | Licence Ouverte Etalab 2.0 |
| 1 · Fond (relief) | RGE ALTI® / BD ALTI® via le service de calcul altimétrique | IGN | `https://data.geopf.fr/altimetrie/1.0/calcul/alti/rest/elevation.json` (ressource `ign_rge_alti_wld`) | Licence Ouverte Etalab 2.0 |
| 1 · Fond (eau) | BD TOPO® v3 — `surface_hydrographique` | IGN | WFS Géoplateforme `https://data.geopf.fr/wfs/ows` | Licence Ouverte Etalab 2.0 |
| 2 · Voirie, graphe piéton | OpenStreetMap — `highway=*`, `railway=*` | Contributeurs OpenStreetMap | Overpass API (overpass-api.de, overpass.kumi.systems) | ODbL 1.0 — « © les contributeurs d'OpenStreetMap » |
| 3 · Occupation des sols | Corine Land Cover 2018 (`LANDCOVER.CLC18_FR:clc18_fr`) | SDES / Copernicus (UE) | WFS Géoplateforme | Licence Ouverte Etalab 2.0 (données Copernicus, accès libre) |
| 4 · Bâti 3D | BD TOPO® v3 — `batiment` (hauteur, étages, usage, logements) | IGN | WFS Géoplateforme | Licence Ouverte Etalab 2.0 |
| 4 · Densité | Filosofi 2019, carreaux 200 m (`INSEE.FILOSOFI.INDICATORS:carreaux_200m`) | INSEE | WFS Géoplateforme | Licence Ouverte Etalab 2.0 |
| 5 · Verdure | BD TOPO® v3 — `zone_de_vegetation` | IGN | WFS Géoplateforme | Licence Ouverte Etalab 2.0 |
| 5 · Parcs, arbres | OpenStreetMap — `leisure=park/garden…`, `natural=tree` | Contributeurs OpenStreetMap | Overpass API | ODbL 1.0 |
| 6 · Transports (Bayonne, Biarritz, Anglet) | GTFS réseau Txik Txak (Syndicat des mobilités Pays basque-Adour) | SMPBA | `https://www.data.gouv.fr/api/1/datasets/r/a6c39f5b-9e05-4dc6-be13-f2620ff73216` (via transport.data.gouv.fr) | ODbL 1.0 |
| 6 · Transports (Pau) | GTFS réseau Idelis | SMTU Pau-Porte des Pyrénées | `https://www.data.gouv.fr/api/1/datasets/r/25c5caff-fb19-4358-bb83-7f18d320bea8` | Licence Ouverte v2 (déclarée « lov2 » sur transport.data.gouv.fr) |
| 6 · Commerces, écoles, arrêts (repli) | OpenStreetMap — `shop=*`, `amenity=*`, `highway=bus_stop` | Contributeurs OpenStreetMap | Overpass API | ODbL 1.0 |
| 7 · Risques | EAIP — Enveloppes approchées des inondations potentielles, cours d'eau (`ms:EAIP_CE_GE`) et submersion marine (`ms:EAIP_SM_GE`) | DGPR / DREAL, diffusion Géorisques (BRGM) | WFS `https://mapsref.brgm.fr/wxs/georisques/risques` | Licence Ouverte Etalab 2.0 |

## Attribution à afficher

Toute publication (page, affiche, carrousel) doit mentionner : « © les contributeurs d'OpenStreetMap (ODbL) · IGN BD TOPO®, RGE ALTI® · Corine Land Cover 2018 · INSEE Filosofi 2019 · Géorisques · GTFS via transport.data.gouv.fr ». La page web et l'affiche le font déjà.

Les fichiers dérivés de `web/public/data/` mêlent des données OSM (ODbL) : en cas de diffusion publique, ils doivent être redistribués sous ODbL (base de données dérivée).

## Limites connues

- **EAIP** : enveloppe maximale tracée à l'échelle nationale (2011), pas le zonage réglementaire d'un PPRI. Elle surestime l'exposition.
- **Corine Land Cover** : unité minimale de 25 ha ; vue d'ensemble seulement. L'OCS GE (plus fine) n'est pas encore diffusée en WFS national.
- **Filosofi 2019** : les carreaux de moins de 11 ménages sont imputés par l'INSEE ; la somme des carreaux dont le centre est dans la commune diffère de la population légale.
- **OSM** : l'inventaire des arbres et des commerces dépend des contributeurs locaux.
- **Relief** : grille de 110 × 110 points interrogée au service altimétrique (pas le MNT complet), suffisante pour un ombrage d'ambiance.

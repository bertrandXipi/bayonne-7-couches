"""Tests du pipeline : aucun appel réseau (net.OFFLINE forcé)."""
import json
import math
from datetime import date
from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd
import pytest
from shapely.geometry import LineString, Polygon, box

from septcouches import access, analysis, export, net, sources


@pytest.fixture(autouse=True)
def offline():
    net.OFFLINE = True
    yield
    net.OFFLINE = False


# ------------------------------------------------------------------ réseau / cache
def test_cache_hors_ligne_refuse_le_reseau(tmp_path):
    with pytest.raises(net.OfflineMiss):
        net.cached(tmp_path / "absent.json", lambda: pytest.fail("aucun appel réseau attendu"))


def test_cache_relit_sans_appel(tmp_path):
    p = tmp_path / "x.json"
    p.write_text('{"a":1}')
    assert net.cached(p, lambda: pytest.fail("ne doit pas être appelé")) == '{"a":1}'


# ------------------------------------------------------------------ orientation des rues
def _lines(segs):
    return gpd.GeoDataFrame(geometry=[LineString(s) for s in segs], crs=sources.L93)


def test_grille_parfaite_ordre_proche_de_1():
    segs = [[(0, i * 100), (1000, i * 100)] for i in range(10)] + [[(i * 100, 0), (i * 100, 1000)] for i in range(10)]
    p, H = analysis.street_orientation(_lines(segs))
    assert abs(p.sum() - 1) < 1e-9
    assert analysis.orientation_order(H) > 0.95


def test_orientations_dispersees_ordre_faible():
    rng = np.random.default_rng(1)
    segs = []
    for a in rng.uniform(0, math.pi, 400):
        segs.append([(0, 0), (100 * math.cos(a), 100 * math.sin(a))])
    _, H = analysis.street_orientation(_lines(segs))
    assert analysis.orientation_order(H) < 0.1


# ------------------------------------------------------------------ graphe piéton
def _toy_graph():
    # une rue en L : nœuds 1-2-3 (200 m + 300 m) + une autoroute interdite aux piétons 3-4
    lon0, lat0 = -1.47, 43.49
    roads = gpd.GeoDataFrame({
        "highway": ["residential", "residential", "motorway"],
        "foot": [None, None, None], "access": [None, None, None],
        "nodes": [[1, 2], [2, 3], [3, 4]],
    }, geometry=[LineString([(0, 0), (1, 1)])] * 3, crs=sources.L93)
    # coordonnées : on place les nœuds en Lambert-93 puis on revient en WGS84
    l93 = {1: (341000, 6275000), 2: (341200, 6275000), 3: (341200, 6275300), 4: (341200, 6276000)}
    pts = gpd.GeoSeries(gpd.points_from_xy([v[0] for v in l93.values()], [v[1] for v in l93.values()]), crs=sources.L93).to_crs(sources.WGS84)
    coords = {k: (p.x, p.y) for k, p in zip(l93, pts)}
    return access.WalkGraph(roads, coords), l93


def test_dijkstra_distances_reseau():
    wg, l93 = _toy_graph()
    assert wg.n == 3  # le nœud 4 n'est relié que par l'autoroute
    d = wg.distance_from(np.array([l93[1]]))
    got = {n: d[wg.index[n]] for n in (1, 2, 3)}
    assert got[1] == pytest.approx(0, abs=0.5)
    assert got[2] == pytest.approx(200, abs=1)
    assert got[3] == pytest.approx(500, abs=1)


def test_points_trop_loin_du_reseau_inaccessibles():
    wg, l93 = _toy_graph()
    d = wg.distance_from(np.array([l93[1]]))
    far = wg.at_points(d, np.array([[350000.0, 6280000.0]]))
    assert np.isinf(far[0])


def test_aucune_cible_donne_infini():
    wg, _ = _toy_graph()
    assert np.isinf(wg.distance_from(np.zeros((0, 2)))).all()


def test_echantillonnage_contour():
    pts = access.boundary_samples(gpd.GeoSeries([box(0, 0, 100, 100)]), step=25)
    assert len(pts) == 16


# ------------------------------------------------------------------ population (dasymétrie)
def test_dasymetrie_conserve_la_population():
    cell = gpd.GeoDataFrame({"ind": [100, 50]}, geometry=[box(0, 0, 200, 200), box(200, 0, 400, 200)], crs=sources.L93)
    b = gpd.GeoDataFrame({
        "emprise": [100.0, 300.0, 50.0, 80.0], "niveaux": [1, 1, 2, 1], "resid": [True, True, True, False],
    }, geometry=[box(10, 10, 20, 20), box(50, 50, 70, 70), box(210, 10, 220, 20), box(300, 10, 310, 20)], crs=sources.L93)
    pop = analysis.dasymetric(b, cell, box(0, 0, 400, 200))
    assert pop.sum() == pytest.approx(150)
    assert pop[0] == pytest.approx(25) and pop[1] == pytest.approx(75)
    assert pop[3] == 0  # non résidentiel


# ------------------------------------------------------------------ OSM
def test_parse_osm_minimal():
    els = [
        {"type": "way", "id": 1, "tags": {"highway": "footway"}, "nodes": [10, 11],
         "geometry": [{"lon": -1.47, "lat": 43.49}, {"lon": -1.469, "lat": 43.49}]},
        {"type": "way", "id": 2, "tags": {"leisure": "park", "name": "Parc"}, "nodes": [1, 2, 3, 1],
         "geometry": [{"lon": -1.47, "lat": 43.49}, {"lon": -1.469, "lat": 43.49}, {"lon": -1.469, "lat": 43.491}, {"lon": -1.47, "lat": 43.49}]},
        {"type": "node", "id": 5, "lon": -1.47, "lat": 43.49, "tags": {"natural": "tree"}},
        {"type": "node", "id": 6, "lon": -1.47, "lat": 43.49, "tags": {"highway": "bus_stop", "name": "Mairie"}},
        {"type": "node", "id": 7, "lon": -1.47, "lat": 43.49, "tags": {"shop": "bakery"}},
    ]
    o = sources.parse_osm(els)
    assert len(o["roads"]) == 1 and o["roads"].crs == sources.L93
    assert len(o["greens"]) == 1 and bool(o["greens"].public.iloc[0])
    assert len(o["trees"]) == 1 and len(o["stops"]) == 1
    assert o["amenities"].kind.tolist() == ["bakery"]
    assert set(o["node_coords"]) == {10, 11}


# ------------------------------------------------------------------ GTFS
def test_services_du_jour_et_exceptions():
    cal = pd.DataFrame({"service_id": ["S", "W"], "monday": ["1", "0"], "tuesday": ["1", "0"], "wednesday": ["1", "0"],
                        "thursday": ["1", "0"], "friday": ["1", "0"], "saturday": ["0", "1"], "sunday": ["0", "1"],
                        "start_date": ["20260101", "20260101"], "end_date": ["20261231", "20261231"]})
    cald = pd.DataFrame({"service_id": ["S", "X"], "date": ["20261103", "20261103"], "exception_type": ["2", "1"]})
    assert sources._services_on(date(2026, 11, 3), cal, cald) == {"X"}
    assert sources._services_on(date(2026, 11, 10), cal, cald) == {"S"}
    assert sources._typical_weekday(cal, None).weekday() == 1


# ------------------------------------------------------------------ export
def test_quantification_relative_au_centre():
    q = export.Q(1000, 2000)
    assert q.flat([[1000.2, 2000.0], [1010.74, 1990.0]]) == [0, 0, 10.5, -10]
    polys = q.polys(Polygon([(1000, 2000), (1100, 2000), (1100, 2100)]))
    assert len(polys) == 1 and len(polys[0][0]) == 6


def test_minutes_et_couleurs_hex():
    assert export._mins([0, 80, float("inf")]) == [0, 10, -1]
    assert export._hex("ff0000") == "#FF0000" and export._hex(None) is None


# ------------------------------------------------------------------ intégration (cache local requis)
CACHE = sources.RAW / "64102"


@pytest.mark.skipif(not (CACHE / "osm.json").exists(), reason="cache Bayonne absent (lancer build une fois en ligne)")
def test_bayonne_hors_ligne_chiffres_plausibles(tmp_path):
    cfg = json.loads((sources.ROOT / "pipeline" / "villes.json").read_text())["64102"]
    res = analysis.build("64102", cfg)
    s = res["stats"]
    assert s["fond"]["population"] > 40000
    assert 20 < s["fond"]["surface_km2"] < 30
    assert 5000 < s["bati"]["n_batiments"] < 40000
    assert 0 < s["sols"]["artificiel_pct"] <= 100
    for k in ("pop_parc_5min_pct", "pop_arbre_2min_pct"):
        assert 0 <= s["verdure"][k] <= 100
    assert s["transports"]["source"] == "gtfs" and s["transports"]["n_lignes"] > 5
    assert s["verdure"]["pop_parc_5min_pct"] <= s["verdure"]["pop_parc_10min_pct"]
    assert s["transports"]["pop_quotidien_10min_pct"] <= s["transports"]["pop_quotidien_15min_pct"]
    meta = export.export(res, tmp_path / "bayonne", "bayonne")
    for n in ("fond", "voirie", "sols", "bati", "verdure", "transports", "risques", "acces"):
        assert (tmp_path / "bayonne" / f"{n}.json").stat().st_size > 100
    assert meta["sources"] and all(x["licence"] for x in meta["sources"])
    b = json.loads((tmp_path / "bayonne" / "bati.json").read_text())
    assert len(b["p"]) == len(b["h"]) == len(b["f"])

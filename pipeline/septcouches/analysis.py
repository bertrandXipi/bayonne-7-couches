"""Les 7 couches : géométries prêtes à exporter + indicateurs chiffrés."""
from __future__ import annotations

import math
from datetime import date

import geopandas as gpd
import numpy as np
import pandas as pd
import shapely
from shapely.geometry import Point

from . import sources as S
from .access import WALK_M_PER_MIN, WalkGraph, boundary_samples

ROAD_CLASS = {
    "motorway": "majeure", "motorway_link": "majeure", "trunk": "majeure", "trunk_link": "majeure",
    "primary": "majeure", "primary_link": "majeure",
    "secondary": "structurante", "secondary_link": "structurante", "tertiary": "structurante",
    "tertiary_link": "structurante",
    "residential": "locale", "unclassified": "locale", "living_street": "locale", "service": "locale",
    "road": "locale",
    "pedestrian": "douce", "footway": "douce", "path": "douce", "steps": "douce", "cycleway": "douce",
    "track": "douce", "bridleway": "douce", "corridor": "douce",
}
CAR = {"majeure", "structurante", "locale"}
EVERYDAY = {  # « panier du quotidien » : il faut tout avoir à 10 min
    "pain": {"bakery"},
    "alimentation": {"supermarket", "convenience", "greengrocer", "butcher", "marketplace"},
    "pharmacie": {"pharmacy"},
    "ecole": {"school", "kindergarten"},
}
FREQ_DEPARTS = 40  # passages/jour à l'arrêt => « arrêt fréquent » (≈ toutes les 20 min en journée)


def _r(x, n=1):
    return None if x is None or (isinstance(x, float) and not math.isfinite(x)) else round(float(x), n)


def build(insee: str, cfg: dict | None = None) -> dict:
    cfg = cfg or {}
    c = S.commune(insee)
    geom = c["geom"]
    area_m2 = geom.area
    zone = geom.buffer(700)
    out = {"commune": c, "area_m2": area_m2, "layers": {}, "stats": {}}

    # ------------------------------------------------------------ données
    bat = S.batiments(c)
    veg = S.vegetation(c)
    hyd = S.hydro(c)
    clc = S.clc(c)
    fil = S.filosofi(c)
    rel = S.relief(c)
    eaip = pd.concat([S.eaip(c, "CE"), S.eaip(c, "SM")], ignore_index=True)
    osm = S.osm(c)
    gt = None
    for feed in cfg.get("gtfs", []):
        g = S.gtfs(c, feed["url"], feed["tag"])
        if g:
            gt = g if gt is None else {
                "stops": pd.concat([gt["stops"], g["stops"]], ignore_index=True),
                "lines": pd.concat([gt["lines"], g["lines"]], ignore_index=True),
                "day": gt["day"]}

    # ------------------------------------------------------------ 1. fond
    water = hyd[hyd.geometry.intersects(zone)].copy()
    water_u = shapely.union_all(water.geometry.values) if len(water) else shapely.Polygon()
    water_in = water_u.intersection(geom)
    z = rel["z"]
    inside = shapely.contains_xy(geom, rel["x"], rel["y"])
    zin = z[inside & np.isfinite(z)]
    out["layers"]["fond"] = {"outline": geom, "water": water_u.intersection(zone), "relief": rel}
    out["stats"]["fond"] = {
        "surface_km2": _r(area_m2 / 1e6, 2),
        "eau_pct": _r(100 * water_in.area / area_m2),
        "alt_min": _r(np.nanmin(zin) if len(zin) else None, 0),
        "alt_max": _r(np.nanmax(zin) if len(zin) else None, 0),
        "population": c["population"],
    }

    # ------------------------------------------------------------ 2. voirie
    roads = osm["roads"].copy()
    roads["cls"] = roads.highway.map(ROAD_CLASS)
    roads = roads[roads.cls.notna()]
    roads_in = roads.clip(geom)
    roads_in = roads_in[roads_in.geom_type.isin(["LineString", "MultiLineString"])]
    roads_in = roads_in.explode(index_parts=False)
    km = roads_in.assign(L=roads_in.length).groupby("cls").L.sum() / 1000
    car_km = float(km[[k for k in km.index if k in CAR]].sum())
    # intersections : nœuds partagés par ≥ 3 extrémités de segments (graphe piéton complet)
    wg = WalkGraph(osm["roads"], osm["node_coords"])
    deg = np.asarray((wg.graph > 0).sum(axis=1)).ravel()
    node_in = shapely.contains_xy(geom, wg.xy[:, 0], wg.xy[:, 1])
    n_inter = int(((deg >= 3) & node_in).sum())
    rose, entropy = street_orientation(roads_in[roads_in.cls.isin(CAR)])
    out["layers"]["voirie"] = roads_in[["cls", "geometry"]]
    out["stats"]["voirie"] = {
        "km_total": _r(km.sum(), 0), "km_auto": _r(car_km, 0),
        "km_doux": _r(km.get("douce", 0.0), 0),
        "doux_pct": _r(100 * km.get("douce", 0.0) / km.sum()),
        "km_par_km2": _r(km.sum() / (area_m2 / 1e6), 1),
        "intersections": n_inter,
        "intersections_km2": _r(n_inter / (area_m2 / 1e6), 0),
        "orientation_entropie": _r(entropy, 3),
        "orientation_ordre": _r(orientation_order(entropy), 2),
        "rose": [_r(v, 4) for v in rose],
    }

    # ------------------------------------------------------------ 3. sols
    clc_in = clc.clip(geom)
    clc_in = clc_in[~clc_in.geometry.is_empty].copy()
    clc_in["code"] = clc_in.code_18.astype(str)
    clc_in["n1"] = clc_in.code.str[0]
    a = clc_in.assign(A=clc_in.area).groupby("n1").A.sum()
    pct = lambda k: _r(100 * a.get(k, 0.0) / area_m2)
    top = clc_in.assign(A=clc_in.area).groupby("code").A.sum().sort_values(ascending=False)
    out["layers"]["sols"] = clc_in[["code", "geometry"]]
    out["stats"]["sols"] = {
        "artificiel_pct": pct("1"), "agricole_pct": pct("2"), "nature_pct": pct("3"),
        "humide_pct": pct("4"), "eau_pct": pct("5"),
        "classe_dominante": top.index[0] if len(top) else None,
        "classe_dominante_pct": _r(100 * top.iloc[0] / area_m2) if len(top) else None,
        "n_classes": int(len(top)),
    }

    # ------------------------------------------------------------ 4. bâti + densité
    b = bat[bat.geometry.notna()].copy()
    if "etat_de_l_objet" in b:
        b = b[b.etat_de_l_objet.fillna("En service") == "En service"]
    cent = b.geometry.representative_point()
    b = b[shapely.contains_xy(geom, cent.x.values, cent.y.values)].copy()
    b["h"] = pd.to_numeric(b.hauteur, errors="coerce")
    et = pd.to_numeric(b.get("nombre_d_etages"), errors="coerce")
    b["h"] = b.h.fillna(et * 3.0).fillna(4.0).clip(lower=2.5)
    b["emprise"] = b.area
    b["niveaux"] = et.fillna((b.h / 3.0).round().clip(lower=1))
    b["log"] = pd.to_numeric(b.get("nombre_de_logements"), errors="coerce").fillna(0)
    b["leger"] = b.get("construction_legere", False).fillna(False).astype(bool)
    b["resid"] = b.usage_1.isin(["Résidentiel", "Indifférencié"]) & ~b.leger & (b.h >= 3)
    b = b.reset_index(drop=True)
    pop_b = dasymetric(b, fil, geom)
    b["pop"] = pop_b
    fil_in = fil[fil.geometry.centroid.within(geom)].copy()
    fil_in["ind"] = pd.to_numeric(fil_in.ind, errors="coerce").fillna(0)
    pop_grid = float(fil_in.ind.sum())
    dens_max = float(fil_in.ind.max() / 0.04) if len(fil_in) else None  # hab/km² sur 200 m
    lg = {k: pd.to_numeric(fil_in.get(k), errors="coerce").fillna(0).sum()
          for k in ("log_av45", "log_45_70", "log_70_90", "log_ap90")}
    tot_lg = sum(lg.values()) or float("nan")
    tallest = b.loc[b.h.idxmax()] if len(b) else None
    floor_area = float((b.emprise * b.niveaux).sum())
    out["layers"]["bati"] = b[["h", "usage_1", "resid", "pop", "geometry"]]
    out["layers"]["carreaux"] = fil_in[["ind", "geometry"]]
    out["stats"]["bati"] = {
        "n_batiments": int(len(b)),
        "emprise_pct": _r(100 * b.emprise.sum() / area_m2),
        "hauteur_moy": _r(np.average(b.h, weights=b.emprise) if len(b) else None),
        "hauteur_max": _r(tallest.h if tallest is not None else None),
        "hauteur_max_usage": tallest.usage_1 if tallest is not None else None,
        "plus_de_15m": int((b.h > 15).sum()),
        "plancher_ha": _r(floor_area / 1e4, 0),
        "densite_batie": _r(floor_area / area_m2, 2),  # m² de plancher par m² de commune
        "logements": int(b.log.sum()),
        "pop_carroyee": int(round(pop_grid)),
        "densite_hab_km2": _r(c["population"] / (area_m2 / 1e6), 0) if c["population"] else None,
        "densite_max_hab_km2": _r(dens_max, -2),
        "avant_1945_pct": _r(100 * lg["log_av45"] / tot_lg),
        "apres_1990_pct": _r(100 * lg["log_ap90"] / tot_lg),
    }

    # ------------------------------------------------------------ marche : distances depuis chaque bâtiment
    bxy = np.c_[b.geometry.representative_point().x.values, b.geometry.representative_point().y.values]
    w = b["pop"].values
    W = w.sum() or 1.0

    def share(dist_m, limit_m):
        return _r(100 * w[dist_m <= limit_m].sum() / W)

    # ------------------------------------------------------------ 5. verdure
    gr = osm["greens"]
    gr = gr[gr.geometry.intersects(zone)].copy()
    gr["area"] = gr.area
    parks = gr[gr.public & (gr.area >= 5000)]
    veg_in = veg.clip(geom)
    veg_in = veg_in[~veg_in.geometry.is_empty]
    veg_u = shapely.union_all(veg_in.geometry.values) if len(veg_in) else shapely.Polygon()
    trees = osm["trees"]
    trees_in = trees[trees.within(geom)]
    d_park = wg.at_points(wg.distance_from(boundary_samples(parks.geometry)), bxy)
    # arbre ou bois : point d'arbre, ou contour de végétation BD TOPO
    tree_pts = np.r_[np.c_[trees.geometry.x.values, trees.geometry.y.values] if len(trees) else np.zeros((0, 2)),
                     boundary_samples(veg[veg.geometry.intersects(zone)].geometry, 40.0)]
    d_tree = wg.at_points(wg.distance_from(tree_pts, limit=1500), bxy)
    pub_in = shapely.union_all(parks.geometry.values).intersection(geom) if len(parks) else shapely.Polygon()
    out["layers"]["verdure"] = {"vegetation": veg_in[["nature", "geometry"]], "parcs": parks[["kind", "name", "geometry"]],
                                "arbres": trees_in}
    out["stats"]["verdure"] = {
        "vegetation_pct": _r(100 * veg_u.area / area_m2),
        "parcs_publics_ha": _r(pub_in.area / 1e4, 0),
        "parcs_m2_hab": _r(pub_in.area / c["population"], 1) if c["population"] else None,
        "n_parcs": int(len(parks[parks.intersects(geom)])),
        "arbres_osm": int(len(trees_in)),
        "pop_parc_5min_pct": share(d_park, 5 * WALK_M_PER_MIN),
        "pop_parc_10min_pct": share(d_park, 10 * WALK_M_PER_MIN),
        "pop_arbre_2min_pct": share(d_tree, 2 * WALK_M_PER_MIN),
        "plus_grand_parc": parks.sort_values("area", ascending=False).name.dropna().iloc[0]
        if parks.name.notna().any() else None,
    }

    # ------------------------------------------------------------ 6. transports + accessibilité
    if gt is not None:
        stops = gt["stops"]
        stops = stops[stops.geometry.within(zone)].copy()
        lines = gt["lines"]
        lines = lines[lines.geometry.intersects(zone)].copy() if lines is not None else None
        src = "gtfs"
    else:
        stops = osm["stops"][osm["stops"].within(zone)].copy()
        stops["departs"] = np.nan
        lines = None
        src = "osm"
    sxy = np.c_[stops.geometry.x.values, stops.geometry.y.values]
    dn_stop = wg.distance_from(sxy)
    d_stop = wg.at_points(dn_stop, bxy)
    if src == "gtfs":
        freq = stops[stops.departs >= FREQ_DEPARTS]
        dn_freq = wg.distance_from(np.c_[freq.geometry.x.values, freq.geometry.y.values])
    else:
        dn_freq = dn_stop
    d_freq = wg.at_points(dn_freq, bxy)
    am = osm["amenities"]
    am = am[am.geometry.within(zone)]
    dn_cat = {}
    for k, kinds in EVERYDAY.items():
        sel = am[am.kind.isin(kinds)]
        dn_cat[k] = wg.distance_from(np.c_[sel.geometry.x.values, sel.geometry.y.values])
    dn_all = np.max(np.vstack(list(dn_cat.values())), axis=0)  # il faut TOUT avoir
    d_all = wg.at_points(dn_all, bxy)
    stops_in = stops[stops.within(geom)]
    best = stops_in.sort_values("departs", ascending=False).iloc[0] if src == "gtfs" and len(stops_in) else None
    # regrouper les quais par nom pour le podium
    out["layers"]["transports"] = {"arrets": stops, "lignes": lines, "rails": osm["rails"].clip(zone)}
    out["layers"]["acces"] = {"graph": wg, "arret": dn_freq, "quotidien": dn_all, "parc": None}
    out["stats"]["transports"] = {
        "source": src, "jour_type": gt["day"] if gt else None,
        "n_arrets": int(len(stops_in)),
        "n_lignes": int(lines.route.nunique()) if lines is not None and len(lines) else None,
        "passages_jour": int(stops_in.departs.sum()) if src == "gtfs" else None,
        "arret_max": best["stop_name"] if best is not None else None,
        "arret_max_passages": int(best["departs"]) if best is not None else None,
        "pop_arret_5min_pct": share(d_stop, 5 * WALK_M_PER_MIN),
        "pop_frequent_10min_pct": share(d_freq, 10 * WALK_M_PER_MIN),
        "pop_quotidien_10min_pct": share(d_all, 10 * WALK_M_PER_MIN),
        "pop_quotidien_15min_pct": share(d_all, 15 * WALK_M_PER_MIN),
        "seuil_frequent": FREQ_DEPARTS if src == "gtfs" else None,
    }
    for k in dn_cat:
        out["stats"]["transports"][f"pop_{k}_10min_pct"] = share(wg.at_points(dn_cat[k], bxy), 10 * WALK_M_PER_MIN)

    # ------------------------------------------------------------ 7. risques
    ea = eaip.copy()
    ea["geometry"] = ea.geometry.intersection(geom)
    ea = ea[~ea.geometry.is_empty]
    ea_u = shapely.union_all(ea.geometry.values) if len(ea) else shapely.Polygon()
    shapely.prepare(ea_u)
    in_flood = shapely.contains_xy(ea_u, bxy[:, 0], bxy[:, 1]) if len(ea) else np.zeros(len(b), bool)
    b["inond"] = in_flood
    out["layers"]["bati"] = b[["h", "usage_1", "resid", "pop", "inond", "geometry"]]
    out["layers"]["risques"] = ea
    sm = ea[ea.type == "SM"]
    out["stats"]["risques"] = {
        "surface_inondable_pct": _r(100 * ea_u.area / area_m2),
        "submersion_pct": _r(100 * shapely.union_all(sm.geometry.values).area / area_m2) if len(sm) else 0.0,
        "batiments_inondables": int(in_flood.sum()),
        "batiments_inondables_pct": _r(100 * in_flood.mean()) if len(b) else None,
        "pop_inondable_pct": _r(100 * w[in_flood].sum() / W),
        "pop_inondable": int(round(float(w[in_flood].sum()) * (c["population"] or W) / W)),
    }
    out["generated"] = date.today().isoformat()
    return out


# ---------------------------------------------------------------------------
def dasymetric(b: gpd.GeoDataFrame, fil: gpd.GeoDataFrame, geom) -> np.ndarray:
    """Répartit la population de chaque carreau INSEE 200 m sur les bâtiments résidentiels
    du carreau, au prorata de leur surface de plancher (emprise × niveaux)."""
    pop = np.zeros(len(b))
    if fil.empty or b.empty:
        return pop
    f = fil.reset_index(drop=True)
    f["ind"] = pd.to_numeric(f.ind, errors="coerce").fillna(0)
    pts = b.geometry.representative_point()
    j = gpd.sjoin(gpd.GeoDataFrame(geometry=pts, crs=b.crs), f[["ind", "geometry"]], predicate="within", how="left")
    j = j[~j.index.duplicated()]
    weight = (b.emprise * b.niveaux * b.resid).values
    cell = j["index_right"].values
    df = pd.DataFrame({"cell": cell, "w": weight})
    tot = df.groupby("cell").w.transform("sum").values
    ind = f.ind.reindex(cell).values if len(cell) else np.array([])
    ok = np.isfinite(cell.astype(float)) & (tot > 0)
    pop[ok] = (ind[ok] * weight[ok] / tot[ok])
    return pop


def street_orientation(lines: gpd.GeoDataFrame, bins: int = 36):
    """Rose des orientations des rues (pondérée par la longueur) et entropie de Shannon
    (méthode G. Boeing 2019)."""
    hist = np.zeros(bins)
    for g in lines.geometry:
        coords = np.asarray(g.coords)
        if len(coords) < 2:
            continue
        d = np.diff(coords, axis=0)
        L = np.hypot(d[:, 0], d[:, 1])
        ang = (np.degrees(np.arctan2(d[:, 0], d[:, 1])) + 360) % 180  # azimut 0-180
        for a2 in (ang, ang + 180):
            idx = ((a2 + 360 / bins / 2) % 360 // (360 / bins)).astype(int)
            np.add.at(hist, idx, L)
    if hist.sum() == 0:
        return hist, 0.0
    p = hist / hist.sum()
    H = float(-(p[p > 0] * np.log(p[p > 0])).sum())
    return p, H


def orientation_order(H: float, bins: int = 36) -> float:
    """φ de Boeing : 0 = orientations uniformes (désordre), 1 = grille parfaite."""
    hmax = math.log(bins)
    hg = math.log(4)
    return 1 - ((H - hg) / (hmax - hg)) ** 2

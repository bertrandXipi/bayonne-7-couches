"""Récupération des données ouvertes brutes pour une commune française (code INSEE).

Toutes les sources sont anonymes et gratuites ; voir SOURCES.md pour les licences.
Chaque fonction écrit le brut dans data/raw/<insee>/ (cache) puis renvoie un objet Python.
"""
from __future__ import annotations

import csv
import io
import json
import zipfile
from datetime import date, timedelta
from pathlib import Path

import geopandas as gpd
import shapely
import numpy as np
import pandas as pd
from shapely.geometry import LineString, MultiPolygon, Point, Polygon, shape
from shapely.ops import polygonize, unary_union

from . import net

L93 = "EPSG:2154"
WGS84 = "EPSG:4326"
ROOT = Path(__file__).resolve().parents[2]
RAW = ROOT / "data" / "raw"
GEOPF_WFS = "https://data.geopf.fr/wfs/ows"
BRGM_WFS = "https://mapsref.brgm.fr/wxs/georisques/risques"
ALTI = "https://data.geopf.fr/altimetrie/1.0/calcul/alti/rest/elevation.json"


def raw_dir(insee: str) -> Path:
    d = RAW / insee
    d.mkdir(parents=True, exist_ok=True)
    return d


# --------------------------------------------------------------------------- commune
def commune(insee: str) -> dict:
    """Contour + métadonnées de la commune (API Découpage administratif, Etalab)."""
    p = raw_dir(insee) / "commune.geojson"
    txt = net.cached(p, lambda: net.get(
        f"https://geo.api.gouv.fr/communes/{insee}",
        params={"format": "geojson", "geometry": "contour",
                "fields": "nom,code,population,surface,codeDepartement,codesPostaux"}))
    feat = json.loads(txt)
    props = feat["properties"]
    geom = shape(feat["geometry"])
    g = gpd.GeoSeries([geom], crs=WGS84).to_crs(L93)
    return {"insee": insee, "nom": props["nom"], "population": props.get("population"),
            "surface_ha": props.get("surface"), "dep": props.get("codeDepartement"),
            "geom_wgs": geom, "geom": g.iloc[0]}


# --------------------------------------------------------------------------- WFS IGN
def _wfs_geopf(insee: str, layer: str, bounds, name: str, props=None, page=5000) -> gpd.GeoDataFrame:
    """WFS Géoplateforme paginé, emprise en Lambert-93."""
    xmin, ymin, xmax, ymax = bounds
    frames = []
    start = 0
    while True:
        p = raw_dir(insee) / f"{name}_{start:06d}.geojson"
        params = {
            "SERVICE": "WFS", "VERSION": "2.0.0", "REQUEST": "GetFeature",
            "TYPENAMES": layer, "SRSNAME": L93, "OUTPUTFORMAT": "application/json",
            "BBOX": f"{xmin:.0f},{ymin:.0f},{xmax:.0f},{ymax:.0f},{L93}",
            "COUNT": page, "STARTINDEX": start,
        }
        if props:
            params["PROPERTYNAME"] = ",".join(props)
        txt = net.cached(p, lambda: net.get(GEOPF_WFS, params=params))
        fc = json.loads(txt)
        feats = fc.get("features", [])
        if feats:
            frames.append(gpd.GeoDataFrame.from_features(feats, crs=L93))
        if len(feats) < page:
            break
        start += page
    if not frames:
        return gpd.GeoDataFrame(geometry=[], crs=L93)
    return pd.concat(frames, ignore_index=True)


def batiments(c: dict) -> gpd.GeoDataFrame:
    b = c["geom"].bounds
    g = _wfs_geopf(c["insee"], "BDTOPO_V3:batiment", b, "bdtopo_batiment",
                   props=["geometrie", "hauteur", "nombre_d_etages", "usage_1",
                          "nombre_de_logements", "construction_legere", "etat_de_l_objet"])
    return g


def vegetation(c: dict) -> gpd.GeoDataFrame:
    return _wfs_geopf(c["insee"], "BDTOPO_V3:zone_de_vegetation", c["geom"].bounds,
                      "bdtopo_vegetation", props=["geometrie", "nature"])


def hydro(c: dict) -> gpd.GeoDataFrame:
    return _wfs_geopf(c["insee"], "BDTOPO_V3:surface_hydrographique", c["geom"].buffer(800).bounds,
                      "bdtopo_hydro", props=["geometrie", "nature", "persistance"])


def clc(c: dict) -> gpd.GeoDataFrame:
    return _wfs_geopf(c["insee"], "LANDCOVER.CLC18_FR:clc18_fr", c["geom"].bounds, "clc18")


def filosofi(c: dict) -> gpd.GeoDataFrame:
    return _wfs_geopf(c["insee"], "INSEE.FILOSOFI.INDICATORS:carreaux_200m", c["geom"].bounds,
                      "filosofi200m")


# --------------------------------------------------------------------------- Géorisques
def _swap(geom):
    return shapely.transform(geom, lambda c: c[:, ::-1])


def eaip(c: dict, kind: str) -> gpd.GeoDataFrame:
    """Enveloppes approchées des inondations potentielles. kind = 'CE' (cours d'eau) ou 'SM' (submersion)."""
    lon0, lat0, lon1, lat1 = c["geom_wgs"].bounds
    p = raw_dir(c["insee"]) / f"eaip_{kind.lower()}.gml"
    params = {"service": "WFS", "version": "1.1.0", "request": "GetFeature",
              "typeName": f"ms:EAIP_{kind}_GE",
              # WFS 1.1.0 + EPSG:4326 => ordre lat,lon
              "bbox": f"{lat0:.5f},{lon0:.5f},{lat1:.5f},{lon1:.5f},EPSG:4326"}
    net.cached(p, lambda: net.get(BRGM_WFS, params=params, timeout=900))
    try:
        g = gpd.read_file(p)
    except Exception:  # GML vide
        return gpd.GeoDataFrame(geometry=[], crs=L93)
    if g.empty:
        return gpd.GeoDataFrame(geometry=[], crs=L93)
    g["geometry"] = g.geometry.apply(_swap)
    g = g.set_crs(WGS84, allow_override=True).to_crs(L93)
    clip = c["geom"].buffer(300)
    g["geometry"] = shapely.make_valid(g.geometry.clip_by_rect(*clip.bounds).values)
    g["geometry"] = g.geometry.buffer(0).intersection(clip)
    g = g[~g.geometry.is_empty]
    return g[["geometry"]].assign(type=kind)


# --------------------------------------------------------------------------- relief
def relief(c: dict, n: int = 110) -> dict:
    """Grille d'altitudes BD ALTI (RGE ALTI) échantillonnée via le service de calcul altimétrique."""
    p = raw_dir(c["insee"]) / f"alti_{n}.json"
    lon0, lat0, lon1, lat1 = c["geom_wgs"].bounds
    lons = np.linspace(lon0, lon1, n)
    lats = np.linspace(lat0, lat1, n)
    LON, LAT = np.meshgrid(lons, lats)
    pts_lon, pts_lat = LON.ravel(), LAT.ravel()

    def fetch():
        out = []
        for i in range(0, len(pts_lon), 250):
            body = {"lon": "|".join(f"{v:.6f}" for v in pts_lon[i:i + 250]),
                    "lat": "|".join(f"{v:.6f}" for v in pts_lat[i:i + 250]),
                    "resource": "ign_rge_alti_wld", "zonly": "true"}
            import requests
            r = requests.post(ALTI, json=body, headers=net.UA, timeout=120)
            r.raise_for_status()
            out += r.json()["elevations"]
        return json.dumps({"n": n, "bounds": [lon0, lat0, lon1, lat1], "z": out})

    d = json.loads(net.cached(p, fetch))
    z = np.array(d["z"], dtype=float).reshape(n, n)
    z[z < -1000] = np.nan
    pts = gpd.GeoSeries(gpd.points_from_xy(pts_lon, pts_lat), crs=WGS84).to_crs(L93)
    return {"n": n, "z": z, "x": pts.x.values.reshape(n, n), "y": pts.y.values.reshape(n, n)}


# --------------------------------------------------------------------------- OSM
OVERPASS_Q = """[out:json][timeout:360][bbox:{s},{w},{n},{e}];
(
  way[highway];
  way[railway~"^(rail|tram|light_rail|subway)$"];
  nwr[leisure~"^(park|garden|playground|nature_reserve|recreation_ground|dog_park)$"];
  nwr[landuse~"^(grass|forest|meadow|recreation_ground|village_green|cemetery|allotments)$"];
  node[natural=tree];
  nwr[natural~"^(water|wood|scrub|beach|wetland)$"];
  node[highway=bus_stop];
  node[public_transport~"^(platform|stop_position)$"];
  node[railway~"^(station|halt|tram_stop)$"];
  nwr[amenity~"^(school|kindergarten|pharmacy|doctors|clinic|hospital|library|marketplace|post_office|townhall)$"];
  nwr[shop~"^(bakery|supermarket|convenience|greengrocer|butcher)$"];
);
out body geom qt;"""


def osm(c: dict, buffer_m: float = 700) -> dict:
    zone = gpd.GeoSeries([c["geom"].buffer(buffer_m)], crs=L93).to_crs(WGS84).iloc[0]
    w, s, e, n = zone.bounds
    q = OVERPASS_Q.format(s=f"{s:.5f}", w=f"{w:.5f}", n=f"{n:.5f}", e=f"{e:.5f}")
    p = raw_dir(c["insee"]) / "osm.json"
    data = json.loads(net.cached(p, lambda: net.overpass(q)))
    (raw_dir(c["insee"]) / "osm_query.txt").write_text(q, "utf-8")
    return parse_osm(data["elements"])


GREEN_LEISURE = {"park", "garden", "playground", "nature_reserve", "recreation_ground", "dog_park"}
GREEN_LANDUSE = {"grass", "forest", "meadow", "recreation_ground", "village_green", "cemetery", "allotments"}
GREEN_NATURAL = {"wood", "scrub", "beach", "wetland"}
PUBLIC_GREEN = {"park", "garden", "playground", "nature_reserve", "recreation_ground", "village_green", "dog_park"}


def _way_coords(el):
    return [(p["lon"], p["lat"]) for p in el.get("geometry", []) if p]


def _rel_polygon(el):
    outers, inners = [], []
    for m in el.get("members", []):
        if m.get("type") != "way" or not m.get("geometry"):
            continue
        coords = [(p["lon"], p["lat"]) for p in m["geometry"] if p]
        if len(coords) < 2:
            continue
        (inners if m.get("role") == "inner" else outers).append(LineString(coords))
    polys = list(polygonize(unary_union(outers))) if outers else []
    if not polys:
        return None
    geom = unary_union(polys)
    if inners:
        holes = list(polygonize(unary_union(inners)))
        if holes:
            geom = geom.difference(unary_union(holes))
    return geom


def parse_osm(elements: list) -> dict:
    """Transforme la réponse Overpass (out body geom) en GeoDataFrames Lambert-93."""
    roads, rails, greens, trees, water, stops, amen = [], [], [], [], [], [], []
    for el in elements:
        t = el.get("tags", {})
        typ = el["type"]
        if typ == "node":
            pt = Point(el["lon"], el["lat"])
            if t.get("natural") == "tree":
                trees.append({"geometry": pt})
            if (t.get("highway") == "bus_stop" or t.get("public_transport") == "platform"
                    or t.get("railway") in ("station", "halt", "tram_stop")):
                stops.append({"geometry": pt, "name": t.get("name"), "rail": t.get("railway") in ("station", "halt")})
            if t.get("amenity") or t.get("shop"):
                amen.append({"geometry": pt, "kind": t.get("shop") or t.get("amenity")})
            continue
        if typ == "way":
            coords = _way_coords(el)
            if len(coords) < 2:
                continue
            closed = coords[0] == coords[-1] and len(coords) >= 4
            if "highway" in t and not t.get("area") == "yes":
                roads.append({"geometry": LineString(coords), "highway": t["highway"],
                              "foot": t.get("foot"), "access": t.get("access"),
                              "name": t.get("name"), "nodes": el.get("nodes", [])})
            if t.get("railway") in ("rail", "tram", "light_rail", "subway"):
                rails.append({"geometry": LineString(coords), "railway": t["railway"]})
            geom = Polygon(coords) if closed else None
        else:
            geom = _rel_polygon(el)
        if geom is None or geom.is_empty:
            if typ == "way" and (t.get("amenity") or t.get("shop")):
                amen.append({"geometry": LineString(_way_coords(el)).centroid, "kind": t.get("shop") or t.get("amenity")})
            continue
        if not geom.is_valid:
            geom = geom.buffer(0)
        if t.get("amenity") or t.get("shop"):
            amen.append({"geometry": geom.centroid, "kind": t.get("shop") or t.get("amenity")})
        g_kind = None
        if t.get("leisure") in GREEN_LEISURE:
            g_kind = t["leisure"]
        elif t.get("landuse") in GREEN_LANDUSE:
            g_kind = t["landuse"]
        elif t.get("natural") in GREEN_NATURAL:
            g_kind = t["natural"]
        if g_kind:
            greens.append({"geometry": geom, "kind": g_kind, "public": g_kind in PUBLIC_GREEN,
                           "name": t.get("name")})
        if t.get("natural") == "water":
            water.append({"geometry": geom})

    def gdf(rows, cols):
        if not rows:
            return gpd.GeoDataFrame(columns=cols + ["geometry"], geometry="geometry", crs=WGS84).to_crs(L93)
        return gpd.GeoDataFrame(rows, crs=WGS84).to_crs(L93)

    return {
        "roads": gdf(roads, ["highway", "foot", "access", "name", "nodes"]),
        "rails": gdf(rails, ["railway"]),
        "greens": gdf(greens, ["kind", "public", "name"]),
        "trees": gdf(trees, []),
        "water": gdf(water, []),
        "stops": gdf(stops, ["name", "rail"]),
        "amenities": gdf(amen, ["kind"]),
        # coordonnées des nœuds pour le graphe piéton
        "node_coords": _node_coords(elements),
    }


def _node_coords(elements) -> dict:
    out = {}
    for el in elements:
        if el["type"] == "way" and "highway" in el.get("tags", {}):
            for nid, p in zip(el.get("nodes", []), el.get("geometry", [])):
                if p:
                    out[nid] = (p["lon"], p["lat"])
    return out


# --------------------------------------------------------------------------- GTFS
def gtfs(c: dict, url: str | None, tag: str) -> dict | None:
    """Arrêts, fréquences d'un jour ouvré type et tracés des lignes depuis un flux GTFS."""
    if not url:
        return None
    p = raw_dir(c["insee"]) / f"gtfs_{tag}.zip"
    blob = net.cached(p, lambda: net.get(url, binary=True, timeout=300), binary=True)
    z = zipfile.ZipFile(io.BytesIO(blob))

    def read(name):
        if name not in z.namelist():
            return None
        return pd.read_csv(z.open(name), dtype=str, encoding="utf-8-sig")

    stops = read("stops.txt")
    trips = read("trips.txt")
    routes = read("routes.txt")
    st = read("stop_times.txt")
    cal = read("calendar.txt")
    cald = read("calendar_dates.txt")
    shapes = read("shapes.txt")
    day = _typical_weekday(cal, cald)
    services = _services_on(day, cal, cald)
    trips_day = trips[trips.service_id.isin(services)]
    st_day = st[st.trip_id.isin(trips_day.trip_id)]
    deps = st_day.groupby("stop_id").size().rename("departs")
    stops = stops.merge(deps, left_on="stop_id", right_index=True, how="left").fillna({"departs": 0})
    # regrouper les quais d'une même station (parent_station) n'est pas nécessaire pour l'accès piéton
    if "location_type" in stops:
        stops = stops[stops.location_type.fillna("0").isin(["0", ""])]
    g = gpd.GeoDataFrame(stops, geometry=gpd.points_from_xy(stops.stop_lon.astype(float),
                                                            stops.stop_lat.astype(float)), crs=WGS84).to_crs(L93)
    g["departs"] = g["departs"].astype(int)
    # tracés
    lines = []
    tr = trips_day.merge(routes, on="route_id", how="left")
    if shapes is not None and "shape_id" in tr and tr.shape_id.notna().any():
        shapes["seq"] = shapes.shape_pt_sequence.astype(int)
        cnt = tr.groupby("shape_id").size()
        meta = tr.drop_duplicates("shape_id").set_index("shape_id")
        for sid, grp in shapes.sort_values("seq").groupby("shape_id"):
            if sid not in cnt.index:
                continue
            ls = LineString(list(zip(grp.shape_pt_lon.astype(float), grp.shape_pt_lat.astype(float))))
            m = meta.loc[sid]
            lines.append({"geometry": ls, "route": m.get("route_short_name") or m.get("route_long_name"),
                          "color": m.get("route_color"), "trips": int(cnt[sid])})
    else:
        st_s = st_day.copy()
        st_s["seq"] = st_s.stop_sequence.astype(int)
        coords = stops.set_index("stop_id")[["stop_lon", "stop_lat"]].astype(float)
        first = tr.drop_duplicates("route_id")
        for _, t in first.iterrows():
            seq = st_s[st_s.trip_id == t.trip_id].sort_values("seq")
            pts = [tuple(coords.loc[s]) for s in seq.stop_id if s in coords.index]
            if len(pts) >= 2:
                lines.append({"geometry": LineString(pts), "route": t.get("route_short_name"),
                              "color": t.get("route_color"),
                              "trips": int((tr.route_id == t.route_id).sum())})
    lg = gpd.GeoDataFrame(lines, crs=WGS84).to_crs(L93) if lines else None
    return {"stops": g, "lines": lg, "day": day.isoformat()}


def _typical_weekday(cal, cald) -> date:
    """Un mardi couvert par le calendrier (le plus proche d'aujourd'hui)."""
    today = date.today()
    cands = []
    if cal is not None and len(cal):
        lo = min(pd.to_datetime(cal.start_date).dt.date)
        hi = max(pd.to_datetime(cal.end_date).dt.date)
    elif cald is not None and len(cald):
        ds = pd.to_datetime(cald.date).dt.date
        lo, hi = min(ds), max(ds)
    else:
        return today
    d = max(lo, min(today, hi))
    for k in range(0, 60):
        for dd in (d + timedelta(days=k), d - timedelta(days=k)):
            if lo <= dd <= hi and dd.weekday() == 1:
                cands.append(dd)
        if cands:
            break
    best, best_n = cands[0] if cands else d, -1
    for dd in cands:
        n = len(_services_on(dd, cal, cald))
        if n > best_n:
            best, best_n = dd, n
    return best


def _services_on(d: date, cal, cald) -> set:
    s = set()
    key = d.strftime("%Y%m%d")
    wd = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"][d.weekday()]
    if cal is not None and len(cal):
        ok = cal[(cal[wd] == "1") & (cal.start_date <= key) & (cal.end_date >= key)]
        s |= set(ok.service_id)
    if cald is not None and len(cald):
        x = cald[cald.date == key]
        s |= set(x[x.exception_type == "1"].service_id)
        s -= set(x[x.exception_type == "2"].service_id)
    return s

"""Export compact pour la page web : coordonnées en mètres relatifs au centre de la commune."""
from __future__ import annotations

import json
import math
from pathlib import Path

import geopandas as gpd
import numpy as np
import shapely

from .sources import L93, WGS84

SOURCES = [
    {"id": "osm", "nom": "OpenStreetMap (Overpass)", "licence": "ODbL 1.0", "url": "https://www.openstreetmap.org/copyright"},
    {"id": "bdtopo", "nom": "IGN BD TOPO® v3 (Géoplateforme WFS)", "licence": "Licence Ouverte Etalab 2.0", "url": "https://geoservices.ign.fr/bdtopo"},
    {"id": "clc", "nom": "Corine Land Cover 2018 (SDES / Copernicus)", "licence": "Licence Ouverte Etalab 2.0", "url": "https://www.statistiques.developpement-durable.gouv.fr/corine-land-cover-0"},
    {"id": "filosofi", "nom": "INSEE Filosofi 2019, carreaux 200 m", "licence": "Licence Ouverte Etalab 2.0", "url": "https://www.insee.fr/fr/statistiques/7655475"},
    {"id": "eaip", "nom": "Géorisques — EAIP (cours d'eau et submersion marine)", "licence": "Licence Ouverte Etalab 2.0", "url": "https://www.georisques.gouv.fr/"},
    {"id": "rgealti", "nom": "IGN RGE ALTI® / BD ALTI® (service altimétrique)", "licence": "Licence Ouverte Etalab 2.0", "url": "https://geoservices.ign.fr/rgealti"},
    {"id": "geoapi", "nom": "API Découpage administratif (geo.api.gouv.fr)", "licence": "Licence Ouverte Etalab 2.0", "url": "https://geo.api.gouv.fr/"},
]


class Q:
    """Quantifie des coordonnées Lambert-93 en mètres relatifs au centre (pas de 0,5 m)."""

    def __init__(self, cx, cy, step=0.5):
        self.cx, self.cy, self.step = cx, cy, step

    def flat(self, coords) -> list:
        a = np.asarray(coords)[:, :2]
        a = np.round((a - [self.cx, self.cy]) / self.step) * self.step
        out = a.ravel().tolist()
        return [int(v) if float(v).is_integer() else v for v in out]

    def polys(self, geom, simplify=0.0, min_area=0.0, holes=True) -> list:
        """Liste de polygones ; chaque polygone = liste d'anneaux plats."""
        if geom is None or geom.is_empty:
            return []
        if simplify:
            geom = geom.simplify(simplify, preserve_topology=True)
        out = []
        for p in getattr(geom, "geoms", [geom]):
            if p.geom_type == "GeometryCollection":
                out += self.polys(p, 0, min_area, holes)
                continue
            if p.geom_type != "Polygon" or p.area < min_area:
                continue
            rings = [self.flat(p.exterior.coords[:-1])]
            if holes:
                rings += [self.flat(r.coords[:-1]) for r in p.interiors if len(r.coords) > 3]
            out.append(rings)
        return out

    def lines(self, geom, simplify=0.0) -> list:
        if geom is None or geom.is_empty:
            return []
        if simplify:
            geom = geom.simplify(simplify)
        out = []
        for l in getattr(geom, "geoms", [geom]):
            if l.geom_type == "LineString" and len(l.coords) >= 2:
                out.append(self.flat(l.coords))
        return out


def _dump(path: Path, obj):
    path.write_text(json.dumps(obj, ensure_ascii=False, separators=(",", ":")), "utf-8")
    return path.stat().st_size


def export(res: dict, outdir: Path, slug: str) -> dict:
    outdir = Path(outdir)
    outdir.mkdir(parents=True, exist_ok=True)
    c = res["commune"]
    geom = c["geom"]
    cx, cy = (round(v, -1) for v in geom.centroid.coords[0])
    q = Q(cx, cy)
    L = res["layers"]
    sizes = {}

    # 1 fond
    fond = L["fond"]
    rel_png, rel_meta = relief_png(fond["relief"], geom, outdir / "relief.png", q)
    sizes["fond"] = _dump(outdir / "fond.json", {
        "outline": q.polys(geom, 2),
        "eau": q.polys(fond["water"], 3, 200),
        "relief": rel_meta,
    })

    # 2 voirie
    v = L["voirie"]
    sizes["voirie"] = _dump(outdir / "voirie.json", {
        cls: [p for g in grp.geometry for p in q.lines(g, 1.0)] for cls, grp in v.groupby("cls")})

    # 3 sols
    s = L["sols"]
    sols = []
    for code, g in zip(s.code, s.geometry):
        for p in q.polys(g, 4, 500):
            sols.append({"c": code, "p": p})
    sizes["sols"] = _dump(outdir / "sols.json", sols)

    # 4 bâti
    b = L["bati"]
    P, H, F = [], [], []
    for g, h, r, f in zip(b.geometry, b.h, b.resid, b.inond):
        polys = q.polys(g, 0.3, 4, holes=False)
        for p in polys:
            P.append(p[0])
            H.append(round(float(h), 1))
            F.append(int(bool(r)) | (int(bool(f)) << 1))
    car = L["carreaux"]
    cc = car.geometry.centroid
    sizes["bati"] = _dump(outdir / "bati.json", {
        "p": P, "h": H, "f": F,
        "carreaux": {"xy": q.flat(np.c_[cc.x.values, cc.y.values]) if len(car) else [],
                     "ind": [int(v) for v in car.ind]}})

    # 5 verdure
    vd = L["verdure"]
    veg = vd["vegetation"]
    bois = veg[veg.nature.fillna("").str.contains("Bois|Forêt|Lande|Peupleraie", regex=True)]
    autre = veg.drop(bois.index)
    tr = vd["arbres"]
    sizes["verdure"] = _dump(outdir / "verdure.json", {
        "bois": [p for g in bois.geometry for p in q.polys(g, 2, 50)],
        "haies": [p for g in autre.geometry for p in q.polys(g, 2, 50)],
        "parcs": [p for g in vd["parcs"].geometry for p in q.polys(g.intersection(geom.buffer(400)), 2, 100)],
        "arbres": q.flat(np.c_[tr.geometry.x.values, tr.geometry.y.values]) if len(tr) else [],
    })

    # 6 transports
    t = L["transports"]
    st = t["arrets"]
    lines = t["lignes"]
    tl = []
    if lines is not None and len(lines):
        zone = geom.buffer(700)
        for _, r in lines.sort_values("trips").iterrows():
            for p in q.lines(r.geometry.intersection(zone), 3):
                tl.append({"r": str(r.route) if r.route is not None else "", "c": _hex(r.color), "n": int(r.trips), "p": p})
    rails = [p for g in t["rails"].geometry for p in q.lines(g, 2)]
    dep = st.departs.fillna(-1).astype(int).tolist()
    names = st.get("stop_name", st.get("name"))
    top = st.assign(nm=names).sort_values("departs", ascending=False).drop_duplicates("nm").head(5)
    sizes["transports"] = _dump(outdir / "transports.json", {
        "lignes": tl, "rails": rails,
        "arrets": {"xy": q.flat(np.c_[st.geometry.x.values, st.geometry.y.values]) if len(st) else [], "d": dep},
        "top": [{"nom": n, "d": int(d), "xy": q.flat([[g.x, g.y]])} for n, d, g in zip(top.nm, top.departs.fillna(0), top.geometry)],
    })

    # accessibilité : rues colorées par minutes de marche (par sommet)
    a = L["acces"]
    wg = a["graph"]
    zone = geom.buffer(150)
    shapely.prepare(zone)
    ways = []
    for ns in wg.ways.nodes:
        idx = [wg.index[n] for n in ns if n in wg.index]
        if len(idx) < 2:
            continue
        xy = wg.xy[idx]
        if not shapely.contains_xy(zone, xy[:, 0], xy[:, 1]).any():
            continue
        ways.append({"p": q.flat(xy), "a": _mins(a["arret"][idx]), "q": _mins(a["quotidien"][idx])})
    sizes["acces"] = _dump(outdir / "acces.json", ways)

    # 7 risques
    rk = L["risques"]
    sizes["risques"] = _dump(outdir / "risques.json", [
        {"t": t_, "p": p} for t_, g in zip(rk.type, rk.geometry) for p in q.polys(g, 4, 200)])

    # foyer dense : carreau INSEE qui maximise la population dans un rayon de 600 m
    dense = [0, 0]
    if len(car):
        X = np.c_[cc.x.values, cc.y.values]
        ind = car.ind.values.astype(float)
        d2 = ((X[:, None, :] - X[None, :, :]) ** 2).sum(-1)
        score = (ind[None, :] * (d2 < 600 ** 2)).sum(1)
        k = int(np.argmax(score))
        dense = [round(X[k, 0] - cx), round(X[k, 1] - cy)]
    lon, lat = gpd.GeoSeries([shapely.Point(cx, cy)], crs=L93).to_crs(WGS84).iloc[0].coords[0]
    xmin, ymin, xmax, ymax = geom.bounds
    meta = {
        "slug": slug, "insee": c["insee"], "nom": c["nom"], "dep": c["dep"],
        "centre_l93": [cx, cy], "centre_lonlat": [round(lon, 5), round(lat, 5)],
        "dense": dense,
        "etendue": [round(xmin - cx), round(ymin - cy), round(xmax - cx), round(ymax - cy)],
        "stats": res["stats"], "genere": res["generated"], "sources": SOURCES,
        "tailles_octets": sizes,
    }
    _dump(outdir / "meta.json", meta)
    return meta


def _mins(dist):
    out = []
    for d in dist:
        out.append(-1 if not math.isfinite(d) else int(round(d / 80.0 * 10)))  # dixièmes de minute
    return out


def _hex(c):
    if not isinstance(c, str) or len(c.strip()) not in (6, 7):
        return None
    return "#" + c.strip().lstrip("#").upper()


def relief_png(rel: dict, geom, path: Path, q: Q):
    """Ombrage + teinte hypsométrique sur l'emprise de la commune (PNG transparent hors commune)."""
    import matplotlib
    matplotlib.use("Agg")
    from matplotlib.colors import LightSource, LinearSegmentedColormap
    from PIL import Image
    from scipy.ndimage import zoom

    z = rel["z"].copy()
    z = np.where(np.isfinite(z), z, np.nanmin(z) if np.isfinite(z).any() else 0)
    f = 5
    zz = zoom(z, f, order=3)[::-1]  # nord en haut
    xs, ys = rel["x"], rel["y"]
    x0, x1 = float(xs.min()), float(xs.max())
    y0, y1 = float(ys.min()), float(ys.max())
    ny, nx = zz.shape
    dx = (x1 - x0) / nx
    ls = LightSource(azdeg=315, altdeg=40)
    cmap = LinearSegmentedColormap.from_list("hyps", ["#2a3a4c", "#34485a", "#465a5e", "#5d6a5f", "#7a7766"])
    lo, hi = float(np.nanmin(z)), float(np.nanmax(z))
    rgb = ls.shade(zz, cmap=cmap, blend_mode="soft", vert_exag=3, dx=dx, dy=dx, vmin=lo, vmax=max(hi, lo + 1))
    gx = np.linspace(x0, x1, nx)
    gy = np.linspace(y1, y0, ny)
    GX, GY = np.meshgrid(gx, gy)
    inside = shapely.contains_xy(geom.buffer(30), GX, GY)
    alpha = np.where(inside, 1.0, 0.0)
    img = (np.dstack([rgb[..., :3], alpha]) * 255).astype(np.uint8)
    Image.fromarray(img, "RGBA").save(path, optimize=True)
    return path, {"png": path.name, "bounds": [round(x0 - q.cx), round(y0 - q.cy), round(x1 - q.cx), round(y1 - q.cy)],
                  "min": round(lo), "max": round(hi)}

"""Graphe piéton (OSM) et temps de marche vers des cibles, par Dijkstra multi-sources (scipy)."""
from __future__ import annotations

import numpy as np
import geopandas as gpd
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import dijkstra
from scipy.spatial import cKDTree

from .sources import L93, WGS84

WALK_M_PER_MIN = 80.0  # 4,8 km/h
NO_WALK = {"motorway", "motorway_link", "trunk", "trunk_link", "construction", "proposed",
           "raceway", "bus_guideway", "abandoned", "platform", "busway", "escape"}
MAX_SNAP = 150.0


class WalkGraph:
    """Graphe non orienté : nœuds OSM -> indices, arêtes pondérées par la longueur en mètres."""

    def __init__(self, roads: gpd.GeoDataFrame, node_coords: dict):
        ok = ~roads.highway.isin(NO_WALK)
        if "foot" in roads:
            ok &= ~roads.foot.isin(["no", "private"])
        if "access" in roads:
            ok &= ~(roads.access.isin(["no", "private"]) & ~roads.foot.isin(["yes", "designated"]))
        self.ways = roads[ok].reset_index(drop=True)
        ids = sorted({n for ns in self.ways.nodes for n in ns if n in node_coords})
        self.index = {n: i for i, n in enumerate(ids)}
        lonlat = np.array([node_coords[n] for n in ids]) if ids else np.zeros((0, 2))
        pts = gpd.GeoSeries(gpd.points_from_xy(lonlat[:, 0], lonlat[:, 1]), crs=WGS84).to_crs(L93)
        self.xy = np.c_[pts.x.values, pts.y.values]
        a, b = [], []
        for ns in self.ways.nodes:
            idx = [self.index[n] for n in ns if n in self.index]
            a += idx[:-1]
            b += idx[1:]
        a, b = np.array(a, dtype=np.int64), np.array(b, dtype=np.int64)
        w = np.hypot(*(self.xy[a] - self.xy[b]).T) + 1e-3
        n = len(ids)
        self.n = n
        self.graph = coo_matrix((np.r_[w, w], (np.r_[a, b], np.r_[b, a])), shape=(n, n)).tocsr()
        self.tree = cKDTree(self.xy) if n else None

    def snap(self, xy: np.ndarray):
        d, i = self.tree.query(xy)
        return d, i

    def distance_from(self, targets_xy: np.ndarray, limit: float = 4000.0) -> np.ndarray:
        """Distance réseau (m) de chaque nœud à la cible la plus proche (inf si aucune)."""
        if len(targets_xy) == 0 or self.n == 0:
            return np.full(self.n, np.inf)
        d, i = self.snap(np.asarray(targets_xy))
        src = np.unique(i[d <= MAX_SNAP])
        if len(src) == 0:
            return np.full(self.n, np.inf)
        dist = dijkstra(self.graph, directed=False, indices=src, min_only=True, limit=limit)
        return dist

    def at_points(self, node_dist: np.ndarray, xy: np.ndarray) -> np.ndarray:
        """Distance de marche pour des points quelconques (accroche au nœud le plus proche + réseau)."""
        d, i = self.snap(xy)
        out = node_dist[i] + d
        out[d > MAX_SNAP] = np.inf
        return out


def boundary_samples(polys: gpd.GeoSeries, step: float = 25.0) -> np.ndarray:
    """Points tous les `step` m sur le contour des polygones (accès possible par n'importe quel bord)."""
    out = []
    for g in polys:
        for p in getattr(g, "geoms", [g]):
            ring = p.exterior
            L = ring.length
            for s in np.arange(0, L, step):
                q = ring.interpolate(s)
                out.append((q.x, q.y))
    return np.array(out) if out else np.zeros((0, 2))

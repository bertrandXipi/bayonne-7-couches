"""Affiche A2 « Ma ville en 7 couches » (PDF vectoriel), carrousel 1080×1350 et image OG 1200×630.

Lit uniquement les fichiers exportés pour le web (web/public/data/<slug>/), donc rejouable hors ligne.
"""
from __future__ import annotations

import json
import math
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
from matplotlib import font_manager  # noqa: E402
from matplotlib.collections import LineCollection, PatchCollection, PolyCollection  # noqa: E402
from matplotlib.colors import LinearSegmentedColormap  # noqa: E402
from matplotlib.patches import Polygon as MplPolygon  # noqa: E402

from .sources import ROOT

DATA = ROOT / "web" / "public" / "data"
OUT = ROOT / "web" / "public" / "affiches"
OG = ROOT / "web" / "public" / "og"

BG = "#0d131e"
INK = "#edf1f6"
MUTED = "#a9b4c4"
LAYERS = ["fond", "voirie", "sols", "bati", "verdure", "transports", "risques"]
NAMES = {"fond": "Fond de carte", "voirie": "Réseau routier", "sols": "Occupation des sols",
         "bati": "Forme bâtie", "verdure": "Espaces verts", "transports": "Transports",
         "risques": "Risques"}
COL = {"fond": "#9db0c6", "voirie": "#f2c14e", "sols": "#e9876d", "bati": "#f4e3c3", "verdure": "#6cc08b",
       "transports": "#b79af5", "risques": "#4fb3ff"}
ROAD = {"majeure": ("#f6c453", 1.1), "structurante": ("#e9a07a", 0.7), "locale": ("#8d9ab0", 0.35), "douce": ("#5fd1b0", 0.25)}
CLC = {"11": "#e2627d", "12": "#c47ab8", "13": "#a97f94", "14": "#e6a3d6", "21": "#eadb7b", "22": "#e3b55a",
       "23": "#d6e07a", "24": "#e9cf8f", "31": "#3f9a5c", "32": "#8fc46b", "33": "#cfd6b8", "41": "#86c3d6",
       "42": "#86c3d6", "51": "#3d86c6", "52": "#3d86c6"}
GREEN = {"bois": "#2f8f55", "haie": "#58a46e", "parc": "#7fdc8f"}
MIN_CMAP = LinearSegmentedColormap.from_list("m", [(0, "#19d3c5"), (.25, "#9be06a"), (.5, "#ffd166"), (.75, "#f78c6b"), (1, "#e5486f")])
H_CMAP = LinearSegmentedColormap.from_list("h", [(0, "#55657d"), (.15, "#8fa2bd"), (.3, "#e9d6ad"), (.5, "#ffae7a"), (1, "#ff7a6b")])


def _font(names, fallback="DejaVu Sans"):
    for n in names:
        for p in (Path("/System/Library/Fonts/Supplemental") / n, Path("/System/Library/Fonts") / n,
                  Path.home() / "Library/Fonts" / n, Path("/usr/share/fonts/truetype") / n):
            if p.exists():
                try:
                    font_manager.fontManager.addfont(str(p))
                    return font_manager.FontProperties(fname=str(p)).get_name()
                except Exception:
                    continue
    return fallback


SERIF = _font(["Georgia Bold.ttf", "Georgia.ttf"], "DejaVu Serif")
SANS = _font(["Avenir Next.ttc", "HelveticaNeue.ttc", "Helvetica.ttc"])


def load(slug: str) -> dict:
    d = DATA / slug
    out = {"meta": json.loads((d / "meta.json").read_text("utf-8"))}
    for n in ["fond", "voirie", "sols", "bati", "verdure", "transports", "risques", "acces"]:
        out[n] = json.loads((d / f"{n}.json").read_text("utf-8"))
    return out


def P(flat):
    return np.asarray(flat, dtype=float).reshape(-1, 2)


# ------------------------------------------------------------------ transformations
class Iso:
    """Projection isométrique (rotation 45°, écrasement vertical) + décalage par calque."""

    def __init__(self, rot=-35, squash=0.52):
        a = math.radians(rot)
        self.R = np.array([[math.cos(a), -math.sin(a)], [math.sin(a), math.cos(a)]])
        self.s = squash

    def __call__(self, xy, dz=0.0):
        q = xy @ self.R.T
        q[:, 1] = q[:, 1] * self.s + dz
        return q


def ident(xy, dz=0.0):
    return xy


# ------------------------------------------------------------------ dessin d'un calque
def draw_layer(ax, D, name, T, dz=0.0, lw=1.0, mode="normal", key="q"):
    polys_fc = []

    def add_polys(rings_list, color, alpha=1.0, z=1):
        verts = [T(P(p[0]), dz) for p in rings_list if len(p[0]) >= 6]
        if verts:
            ax.add_collection(PolyCollection(verts, facecolors=color, edgecolors="none", alpha=alpha, zorder=z))

    if name == "plate":
        verts = [T(P(p[0]), dz) for p in D["fond"]["outline"]]
        ax.add_collection(PolyCollection(verts, facecolors=(1, 1, 1, 0.035), edgecolors=COL[mode], linewidths=0.8 * lw, zorder=1))
        return
    if name == "fond":
        verts = [T(P(p[0]), dz) for p in D["fond"]["outline"]]
        ax.add_collection(PolyCollection(verts, facecolors="#24344a", edgecolors="#9db0c6", linewidths=0.8 * lw, zorder=1))
        add_polys(D["fond"]["eau"], "#2c6f9b", 1, 2)
    elif name == "voirie":
        for cls in ["douce", "locale", "structurante", "majeure"]:
            c, w = ROAD[cls]
            segs = [T(P(p), dz) for p in D["voirie"].get(cls, [])]
            ax.add_collection(LineCollection(segs, colors=c, linewidths=w * lw, zorder=3, capstyle="round"))
    elif name == "sols":
        verts, cols = [], []
        for s in D["sols"]:
            verts.append(T(P(s["p"][0]), dz))
            cols.append(CLC.get(str(s["c"])[:2], "#888"))
        ax.add_collection(PolyCollection(verts, facecolors=cols, edgecolors="none", alpha=0.9, zorder=2))
    elif name == "bati":
        b = D["bati"]
        verts = [T(P(p), dz) for p in b["p"]]
        if mode == "flood":
            cols = ["#ff5a5f" if f & 2 else "#46526a" for f in b["f"]]
        else:
            cols = H_CMAP(np.clip(np.asarray(b["h"]) / 40.0, 0, 1))
        ax.add_collection(PolyCollection(verts, facecolors=cols, edgecolors="none", zorder=4))
    elif name == "verdure":
        v = D["verdure"]
        for k in ["bois", "haies", "parcs"]:
            kk = {"haies": "haie", "parcs": "parc"}.get(k, k)
            add_polys(v[k], GREEN[kk], 0.95 if kk == "parc" else 0.75, 3)
        if v["arbres"]:
            a = T(P(v["arbres"]), dz)
            ax.scatter(a[:, 0], a[:, 1], s=0.6 * lw, c="#b6f2a2", linewidths=0, zorder=4)
    elif name == "transports":
        t = D["transports"]
        segs = [T(P(p), dz) for p in t["rails"]]
        ax.add_collection(LineCollection(segs, colors="#c8c8d2", linewidths=0.6 * lw, zorder=3))
        segs = [T(P(l["p"]), dz) for l in t["lignes"]]
        cols = [l["c"] or COL["transports"] for l in t["lignes"]]
        ax.add_collection(LineCollection(segs, colors=cols, linewidths=0.9 * lw, zorder=4))
        a = P(t["arrets"]["xy"])
        if len(a):
            d = np.clip(np.asarray(t["arrets"]["d"], dtype=float), 0, None)
            q = T(a, dz)
            ax.scatter(q[:, 0], q[:, 1], s=(1 + np.sqrt(d) * 0.35) * lw, c="#efe6ff", linewidths=0, zorder=5)
    elif name == "risques":
        for r in D["risques"]:
            c = "#7fd6ff" if r["t"] == "SM" else "#4fb3ff"
            add_polys([r["p"]], c, 0.6, 3)
    elif name == "acces":
        segs, cols = [], []
        for w in D["acces"]:
            p = T(P(w["p"]), dz)
            m = np.asarray(w[key], dtype=float) / 10.0
            for i in range(len(p) - 1):
                segs.append(p[i:i + 2])
                mm = (m[i] + m[i + 1]) / 2
                cols.append(MIN_CMAP(min(mm, 20) / 20) if m[i] >= 0 else (0.25, 0.27, 0.32, 1))
        ax.add_collection(LineCollection(segs, colors=cols, linewidths=0.7 * lw, zorder=3))


def frame(ax, D, T, pad=0.04, dz_max=0.0):
    ext = D["meta"]["etendue"]
    corners = np.array([[ext[0], ext[1]], [ext[2], ext[1]], [ext[2], ext[3]], [ext[0], ext[3]]], float)
    q = np.vstack([T(corners, 0), T(corners, dz_max)])
    xmin, ymin = q.min(0)
    xmax, ymax = q.max(0)
    w, h = xmax - xmin, ymax - ymin
    ax.set_xlim(xmin - w * pad, xmax + w * pad)
    ax.set_ylim(ymin - h * pad, ymax + h * pad)
    ax.set_aspect("equal")
    ax.axis("off")


# ------------------------------------------------------------------ chiffres clés
def fmt(v, k=0):
    if v is None:
        return "—"
    s = f"{v:,.{k}f}".replace(",", " ").replace(".", ",").replace(" ", "\u00a0")
    return s


def key_figures(s: dict) -> dict:
    return {
        "fond": (f"{fmt(s['fond']['surface_km2'], 1)} km²", f"{fmt(s['fond']['population'])} habitants · eau {fmt(s['fond']['eau_pct'], 1)} %"),
        "voirie": (f"{fmt(s['voirie']['km_total'])} km", f"de voies · {fmt(s['voirie']['doux_pct'])} % piétons et vélos"),
        "sols": (f"{fmt(s['sols']['artificiel_pct'])} %", "du sol artificialisé (CLC 2018)"),
        "bati": (fmt(s["bati"]["n_batiments"]), f"bâtiments · {fmt(s['bati']['hauteur_moy'], 1)} m de haut en moyenne"),
        "verdure": (f"{fmt(s['verdure']['pop_parc_5min_pct'])} %", "des habitants à 5 min d'un parc public"),
        "transports": (f"{fmt(s['transports']['pop_arret_5min_pct'])} %", "des habitants à 5 min d'un arrêt"),
        "risques": (f"{fmt(s['risques']['surface_inondable_pct'])} %", "de la commune en zone inondable potentielle"),
    }


# ------------------------------------------------------------------ affiche A2
def poster(D, path: Path):
    s = D["meta"]["stats"]
    nom = D["meta"]["nom"]
    W, H = 420 / 25.4, 594 / 25.4
    fig = plt.figure(figsize=(W, H), facecolor=BG)
    fig.text(0.06, 0.955, "LIRE UNE VILLE COMME UN URBANISTE", color=MUTED, fontsize=15, fontfamily=SANS, fontweight="bold")
    fig.text(0.06, 0.905, f"{nom} en 7 couches", color=INK, fontsize=74, fontfamily=SERIF, fontweight="bold", va="center")
    fig.text(0.06, 0.865, "Fond, voirie, sols, bâti, verdure, transports, risques — sept calques SIG, données 100 % ouvertes.",
             color=MUTED, fontsize=17, fontfamily=SANS)

    # pile isométrique
    ax = fig.add_axes([0.0, 0.30, 0.66, 0.55])
    ax.set_facecolor(BG)
    T = Iso()
    ext = D["meta"]["etendue"]
    span = max(ext[2] - ext[0], ext[3] - ext[1])
    gap = span * 0.2
    for i, L in enumerate(LAYERS):
        dz = i * gap
        draw_layer(ax, D, "plate", T, dz, lw=1.2, mode=L)
        draw_layer(ax, D, L, T, dz, lw=1.2)
    frame(ax, D, T, 0.02, 6 * gap)

    # étiquettes à droite de la pile
    figs = key_figures(s)
    axl = fig.add_axes([0.62, 0.30, 0.36, 0.55])
    axl.axis("off")
    axl.set_xlim(0, 1)
    axl.set_ylim(0, 1)
    for i, L in enumerate(LAYERS):
        y = 0.08 + i * 0.135
        axl.add_patch(plt.Circle((0.04, y + 0.03), 0.022, color=COL[L], transform=axl.transAxes))
        axl.text(0.04, y + 0.03, str(i + 1), color=BG, fontsize=13, fontfamily=SANS, fontweight="bold", ha="center", va="center")
        axl.text(0.1, y + 0.055, NAMES[L].upper(), color=COL[L], fontsize=12, fontfamily=SANS, fontweight="bold")
        axl.text(0.1, y + 0.0, figs[L][0], color=INK, fontsize=30, fontfamily=SERIF, fontweight="bold")
        axl.text(0.1, y - 0.03, figs[L][1], color=MUTED, fontsize=11.5, fontfamily=SANS)

    # deux cartes du bas : 10 min + inondation
    axa = fig.add_axes([0.05, 0.075, 0.43, 0.185])
    draw_layer(axa, D, "fond", ident, lw=0.6)
    draw_layer(axa, D, "acces", ident, lw=0.9)
    frame(axa, D, ident, 0.01)
    fig.text(0.05, 0.285, "La ville des 10 minutes", color=INK, fontsize=24, fontfamily=SERIF, fontweight="bold")
    fig.text(0.05, 0.272, f"{fmt(s['transports']['pop_quotidien_10min_pct'])} % des habitants ont boulangerie, alimentation, pharmacie et école à moins de 10 min à pied",
             color=MUTED, fontsize=11, fontfamily=SANS)
    axf = fig.add_axes([0.52, 0.075, 0.43, 0.185])
    draw_layer(axf, D, "fond", ident, lw=0.6)
    draw_layer(axf, D, "risques", ident, lw=0.6)
    draw_layer(axf, D, "bati", ident, mode="flood")
    frame(axf, D, ident, 0.01)
    fig.text(0.52, 0.285, "Les pieds dans l'eau", color=INK, fontsize=24, fontfamily=SERIF, fontweight="bold")
    fig.text(0.52, 0.272, f"{fmt(s['risques']['batiments_inondables'])} bâtiments et ~{fmt(s['risques']['pop_inondable'])} habitants dans l'enveloppe inondable (EAIP)",
             color=MUTED, fontsize=11, fontfamily=SANS)

    # légende minutes
    cax = fig.add_axes([0.05, 0.062, 0.2, 0.006])
    cax.imshow(np.linspace(0, 1, 256)[None, :], aspect="auto", cmap=MIN_CMAP)
    cax.set_xticks([0, 64, 128, 192, 255], ["0", "5", "10", "15", "20+ min"], color=MUTED, fontsize=9)
    cax.set_yticks([])
    for sp in cax.spines.values():
        sp.set_visible(False)
    cax.tick_params(length=0)

    src = "Sources : OpenStreetMap (ODbL) · IGN BD TOPO®, RGE ALTI® · Corine Land Cover 2018 · INSEE Filosofi 2019 · Géorisques EAIP · GTFS transport.data.gouv.fr (Licence Ouverte / ODbL)"
    fig.text(0.05, 0.022, src, color=MUTED, fontsize=9, fontfamily=SANS)
    fig.text(0.95, 0.022, f"INSEE {D['meta']['insee']} · données du {D['meta']['genere']}", color=MUTED, fontsize=9, fontfamily=SANS, ha="right")
    fig.savefig(path, facecolor=BG, dpi=150)
    plt.close(fig)


# ------------------------------------------------------------------ carrousel 1080×1350
def slide(D, path: Path, title, big, sub, layers, mode="normal", key="q", color=INK, idx=None, iso=False):
    fig = plt.figure(figsize=(10.8, 13.5), dpi=100, facecolor=BG)
    nom = D["meta"]["nom"]
    fig.text(0.07, 0.945, f"{nom.upper()} EN 7 COUCHES" + (f" · {idx}/7" if idx else ""), color=MUTED, fontsize=15, fontfamily=SANS, fontweight="bold")
    fig.text(0.07, 0.89, title, color=INK, fontsize=40, fontfamily=SERIF, fontweight="bold", va="center")
    ax = fig.add_axes([0.03, 0.2, 0.94, 0.64])
    T = Iso() if iso else ident
    if iso:
        ext = D["meta"]["etendue"]
        gap = max(ext[2] - ext[0], ext[3] - ext[1]) * 0.2
        for i, L in enumerate(LAYERS):
            draw_layer(ax, D, "plate", T, i * gap, mode=L)
            draw_layer(ax, D, L, T, i * gap)
        frame(ax, D, T, 0.02, 6 * gap)
    else:
        for L in layers:
            draw_layer(ax, D, L, T, 0, lw=1.3, mode=mode, key=key)
        frame(ax, D, T, 0.02)
    fig.text(0.07, 0.12, big, color=color, fontsize=64, fontfamily=SERIF, fontweight="bold", va="center")
    fig.text(0.07, 0.065, sub, color=MUTED, fontsize=19, fontfamily=SANS, va="center", wrap=True)
    fig.text(0.93, 0.025, "Données ouvertes : OSM, IGN, INSEE, Géorisques", color="#7c889b", fontsize=11, fontfamily=SANS, ha="right")
    fig.savefig(path, facecolor=BG)
    plt.close(fig)


def carousel(D, outdir: Path):
    s = D["meta"]["stats"]
    figs = key_figures(s)
    files = []
    p = outdir / "carrousel-1.png"
    slide(D, p, "Lire une ville en 7 couches", "7 calques SIG", "fond · voirie · sols · bâti · verdure · transports · risques", [], iso=True)
    files.append(p)
    stacks = {"fond": ["fond"], "voirie": ["fond", "voirie"], "sols": ["sols", "plate"], "bati": ["fond", "bati"],
              "verdure": ["fond", "verdure"], "transports": ["fond", "transports"], "risques": ["fond", "risques"]}
    for i, L in enumerate(LAYERS):
        p = outdir / f"carrousel-{i + 2}.png"
        layers = [x for x in stacks[L] if x != "plate"]
        slide(D, p, NAMES[L], figs[L][0], figs[L][1], layers, color=COL[L], idx=i + 1)
        files.append(p)
    p = outdir / "carrousel-9.png"
    slide(D, p, "La ville des 10 minutes", f"{fmt(s['transports']['pop_quotidien_10min_pct'])} %",
          "des habitants ont l'essentiel à moins de 10 min à pied", ["fond", "acces"], color="#9be06a")
    files.append(p)
    p = outdir / "carrousel-10.png"
    slide(D, p, "Les pieds dans l'eau", fmt(s["risques"]["batiments_inondables"]),
          "bâtiments dans l'enveloppe des inondations potentielles", ["fond", "risques", "bati"], mode="flood", color="#ff5a5f")
    files.append(p)
    return files


def og(D, path: Path):
    fig = plt.figure(figsize=(12, 6.3), dpi=100, facecolor=BG)
    ax = fig.add_axes([0.46, 0.0, 0.54, 1.0])
    T = Iso()
    ext = D["meta"]["etendue"]
    gap = max(ext[2] - ext[0], ext[3] - ext[1]) * 0.2
    for i, L in enumerate(LAYERS):
        draw_layer(ax, D, "plate", T, i * gap, mode=L, lw=0.8)
        draw_layer(ax, D, L, T, i * gap, lw=0.8)
    frame(ax, D, T, 0.03, 6 * gap)
    fig.text(0.06, 0.78, "LIRE UNE VILLE COMME UN URBANISTE", color=MUTED, fontsize=14, fontfamily=SANS, fontweight="bold")
    fig.text(0.06, 0.6, D["meta"]["nom"], color=INK, fontsize=58, fontfamily=SERIF, fontweight="bold", va="center")
    fig.text(0.06, 0.45, "en 7 couches", color=INK, fontsize=44, fontfamily=SERIF, fontweight="bold", va="center")
    for i, L in enumerate(LAYERS):
        fig.patches.append(plt.Rectangle((0.06 + i * 0.045, 0.27), 0.035, 0.018, color=COL[L], transform=fig.transFigure, figure=fig))
    fig.text(0.06, 0.16, "Données 100 % ouvertes : OSM, IGN, INSEE, Géorisques", color=MUTED, fontsize=14, fontfamily=SANS)
    fig.savefig(path, facecolor=BG)
    plt.close(fig)


def hero_stack(D, path: Path):
    """Pile isométrique sur fond transparent, image d'attente de la page avant la 3D (WebP)."""
    from PIL import Image
    fig = plt.figure(figsize=(9, 10), dpi=100)
    fig.patch.set_alpha(0)
    ax = fig.add_axes([0, 0, 1, 1])
    ax.patch.set_alpha(0)
    T = Iso(rot=-30, squash=0.55)
    ext = D["meta"]["etendue"]
    gap = max(ext[2] - ext[0], ext[3] - ext[1]) * 0.17
    for i, L in enumerate(LAYERS):
        draw_layer(ax, D, "plate", T, i * gap, mode=L, lw=0.9)
        draw_layer(ax, D, L, T, i * gap, lw=0.9)
    frame(ax, D, T, 0.02, 6 * gap)
    tmp = path.with_suffix(".png")
    fig.savefig(tmp, transparent=True)
    plt.close(fig)
    Image.open(tmp).save(path, "WEBP", quality=78, method=6)
    tmp.unlink()


def make(slug: str):
    D = load(slug)
    outdir = OUT / slug
    outdir.mkdir(parents=True, exist_ok=True)
    OG.mkdir(parents=True, exist_ok=True)
    poster(D, outdir / "affiche-A2.pdf")
    files = carousel(D, outdir)
    og(D, OG / f"{slug}.png")
    hero_stack(D, OG / f"{slug}-pile.webp")
    print(f"[{slug}] affiche -> {outdir / 'affiche-A2.pdf'} ; {len(files)} images carrousel ; OG -> {OG / (slug + '.png')}")
    return outdir

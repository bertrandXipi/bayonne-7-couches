"""CLI : python -m septcouches build 64102 | build-all | affiche bayonne | index"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

from . import net
from .sources import ROOT

WEB_DATA = ROOT / "web" / "public" / "data"
CONFIG = ROOT / "pipeline" / "villes.json"


def load_config() -> dict:
    return json.loads(CONFIG.read_text("utf-8")) if CONFIG.exists() else {}


def slugify(s: str) -> str:
    import unicodedata
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode().lower()
    return "".join(ch if ch.isalnum() else "-" for ch in s).strip("-")


def build(insee: str, slug: str | None = None) -> dict:
    from . import analysis, export
    cfg = load_config().get(insee, {})
    t = time.time()
    res = analysis.build(insee, cfg)
    slug = slug or cfg.get("slug") or slugify(res["commune"]["nom"])
    meta = export.export(res, WEB_DATA / slug, slug)
    print(f"[{slug}] {res['commune']['nom']} : export en {time.time() - t:.0f} s ->", WEB_DATA / slug)
    write_index()
    return meta


def write_index():
    villes = []
    for m in sorted(WEB_DATA.glob("*/meta.json")):
        d = json.loads(m.read_text("utf-8"))
        villes.append({"slug": d["slug"], "nom": d["nom"], "insee": d["insee"],
                       "population": d["stats"]["fond"]["population"]})
    villes.sort(key=lambda v: (v["slug"] != "bayonne", v["nom"]))
    (WEB_DATA / "villes.json").write_text(json.dumps(villes, ensure_ascii=False, indent=1), "utf-8")


def main(argv=None):
    ap = argparse.ArgumentParser(prog="septcouches", description="Une commune française en 7 couches SIG")
    ap.add_argument("--hors-ligne", action="store_true", help="n'utiliser que le cache data/raw")
    sub = ap.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("build", help="construire les 7 couches d'une commune (code INSEE)")
    b.add_argument("insee", nargs="+")
    b.add_argument("--slug")
    sub.add_parser("build-all", help="toutes les communes de pipeline/villes.json")
    a = sub.add_parser("affiche", help="affiche A2 PDF + carrousel PNG")
    a.add_argument("slug", nargs="+")
    sub.add_parser("index")
    args = ap.parse_args(argv)
    net.OFFLINE = args.hors_ligne
    if args.cmd == "build":
        for i in args.insee:
            build(i, args.slug if len(args.insee) == 1 else None)
    elif args.cmd == "build-all":
        for i in load_config():
            build(i)
    elif args.cmd == "affiche":
        from . import poster
        for s in args.slug:
            poster.make(s)
    elif args.cmd == "index":
        write_index()
    return 0


if __name__ == "__main__":
    sys.exit(main())

"""Téléchargements anonymes avec cache disque, relances et rotation de miroirs.

Règle : chaque réponse brute est écrite dans data/raw/<ville>/ avant tout calcul,
pour que le pipeline soit rejouable hors réseau.
"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

import requests

UA = {"User-Agent": "bayonne-7-couches/1.0 (etude locale, donnees ouvertes)"}
OVERPASS_MIRRORS = [
    "https://overpass-api.de/api/interpreter",
    "https://overpass.kumi.systems/api/interpreter",
    "https://overpass.private.coffee/api/interpreter",
]
OFFLINE = False  # positionné par la CLI (--hors-ligne) : interdit tout appel réseau


class OfflineMiss(RuntimeError):
    pass


def _log(*a):
    print("[net]", *a, file=sys.stderr, flush=True)


def cached(path: Path, fetch, binary: bool = False):
    """Renvoie le contenu de `path` ; sinon appelle fetch() et l'écrit."""
    path = Path(path)
    if path.exists() and path.stat().st_size > 0:
        return path.read_bytes() if binary else path.read_text("utf-8")
    if OFFLINE:
        raise OfflineMiss(f"absent du cache (mode hors ligne) : {path}")
    data = fetch()
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".part")
    if binary:
        tmp.write_bytes(data)
    else:
        tmp.write_text(data, "utf-8")
    tmp.replace(path)
    return data


def get(url: str, params=None, timeout=300, tries=5, binary=False):
    last = None
    for i in range(tries):
        try:
            r = requests.get(url, params=params, headers=UA, timeout=timeout)
            if r.status_code == 200:
                return r.content if binary else r.text
            last = f"HTTP {r.status_code} {r.text[:200]}"
        except requests.RequestException as e:  # timeouts, coupures
            last = repr(e)
        _log("essai", i + 1, "KO", url[:120], last)
        time.sleep(min(60, 2 ** i * 2))
    raise RuntimeError(f"échec {url} : {last}")


def post(url: str, data, timeout=300):
    r = requests.post(url, data=data, headers=UA, timeout=timeout)
    r.raise_for_status()
    return r.text


def overpass(query: str, tries=8) -> str:
    last = None
    for i in range(tries):
        url = OVERPASS_MIRRORS[i % len(OVERPASS_MIRRORS)]
        try:
            r = requests.post(url, data={"data": query}, headers=UA, timeout=400)
            if r.status_code == 200 and r.text.lstrip().startswith("{"):
                n = len(json.loads(r.text).get("elements", []))
                if n == 0:
                    _log("Overpass : 0 élément (suspect), on réessaie", url)
                    last = "vide"
                else:
                    _log("Overpass OK", url, n, "éléments")
                    return r.text
            else:
                last = f"HTTP {r.status_code}"
        except requests.RequestException as e:
            last = repr(e)
        _log("Overpass essai", i + 1, "KO", url, last)
        time.sleep(min(90, 2 ** i * 3))
    raise RuntimeError(f"Overpass injoignable : {last}")

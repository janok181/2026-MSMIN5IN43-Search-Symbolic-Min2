"""Télécharge les cartes du benchmark MovingAI « Dragon Age: Origins » (Sturtevant, 2012).

Les cartes ne sont pas commitées (licence : usage recherche, redistribution
non garantie) ; seul ce script l'est. Usage :

    python scripts/download_movingai.py            # vers data/raw/dao
    python scripts/download_movingai.py --maps lak303d orz100d
"""

from __future__ import annotations

import argparse
import io
import os
import urllib.request
import zipfile
from pathlib import Path

URL = "https://movingai.com/benchmarks/dao/dao-map.zip"
DEFAULT_MAPS = ["lak303d", "orz100d", "den312d", "arena2", "brc202d"]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    root = Path(__file__).resolve().parents[1]
    default_dir = Path(os.environ.get("MOVINGAI_DATA_DIR") or root / "data" / "raw") / "dao"
    parser.add_argument("--out", type=Path, default=default_dir)
    parser.add_argument("--maps", nargs="*", default=DEFAULT_MAPS,
                        help="noms de cartes à extraire (sans extension) ; vide = toutes")
    args = parser.parse_args()

    args.out.mkdir(parents=True, exist_ok=True)
    print(f"Téléchargement de {URL} ...")
    with urllib.request.urlopen(URL, timeout=120) as resp:
        data = resp.read()
    with zipfile.ZipFile(io.BytesIO(data)) as zf:
        wanted = set(args.maps)
        for name in zf.namelist():
            stem = Path(name).stem
            if name.endswith(".map") and (not wanted or stem in wanted):
                (args.out / Path(name).name).write_bytes(zf.read(name))
                print("  extrait :", Path(name).name)
    print("Cartes disponibles dans", args.out)


if __name__ == "__main__":
    main()

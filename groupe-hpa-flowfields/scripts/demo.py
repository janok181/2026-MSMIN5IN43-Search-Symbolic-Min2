"""Démo rapide (< 1 min) : génère les figures et GIF de présentation dans figures/.

    python scripts/demo.py               # carte procédurale « monde ouvert »
    python scripts/demo.py --map data/raw/dao/orz100d.map   # carte Dragon Age

C'est aussi le **plan B** de la soutenance : les fichiers produits peuvent être
montrés même si la démo en direct échoue.
"""

from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

from pathfinding import FlowField, HPAStar, astar, generate, validate_path  # noqa: E402
from pathfinding.maps import load_movingai  # noqa: E402
from pathfinding.viz import (animate_flowfield_agents, animate_search_comparison,  # noqa: E402
                             plot_flowfield, plot_hpa_structure, plot_paths)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--map", type=Path, help="carte MovingAI .map (sinon carte procédurale)")
    parser.add_argument("--seed", type=int, default=1)
    parser.add_argument("--out", type=Path, default=ROOT / "figures")
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)

    grid = load_movingai(args.map) if args.map else generate("open_world", 256, seed=args.seed)
    name = args.map.stem if args.map else "open_world"
    print(f"Carte {name} : {grid}")

    # requête longue : deux cellules éloignées
    free = grid.free_cells()
    rng = np.random.default_rng(args.seed)
    best = None
    for _ in range(200):
        a, b = free[rng.integers(len(free))], free[rng.integers(len(free))]
        d = abs(int(a[0]) - int(b[0])) + abs(int(a[1]) - int(b[1]))
        if best is None or d > best[0]:
            best = (d, (int(a[0]), int(a[1])), (int(b[0]), int(b[1])))
    _, s, t = best

    t0 = time.perf_counter(); ra = astar(grid, s, t); ta = time.perf_counter() - t0
    hpa = HPAStar(grid, 16)
    hpa_s = HPAStar(grid, 16, smooth=True)
    t0 = time.perf_counter(); rh = hpa.find_path(s, t); th = time.perf_counter() - t0
    rs = hpa_s.find_path(s, t)
    for label, r in [("A*", ra), ("HPA*", rh), ("HPA* lissé", rs)]:
        validate_path(grid, r.path, s, t)
        print(f"  {label:11s} coût {r.cost:7.1f}  ratio {r.cost / ra.cost:.3f}  nœuds {r.expanded}")
    print(f"  temps : A* {ta * 1e3:.1f} ms, HPA* {th * 1e3:.1f} ms (prétraitement {hpa.build_time:.2f} s)")

    fig, ax = plt.subplots(figsize=(7, 7))
    plot_paths(grid, {"A*": ra.path, "HPA*": rh.path, "HPA* lissé": rs.path}, ax,
               f"{name} — A* vs HPA* (k=16)", start=s, goal=t)
    fig.savefig(args.out / f"{name}_paths.png", dpi=130, bbox_inches="tight"); plt.close(fig)

    fig, ax = plt.subplots(figsize=(7, 7))
    plot_hpa_structure(hpa, ax, f"{name} — graphe abstrait HPA* ({hpa.n_nodes} nœuds)",
                       abstract_path=rh.extra["abstract_path"])
    fig.savefig(args.out / f"{name}_hpa_structure.png", dpi=130, bbox_inches="tight"); plt.close(fig)

    ff = FlowField(grid, t)
    fig, ax = plt.subplots(figsize=(7, 7))
    plot_flowfield(ff, ax, f"{name} — champ de flux vers la cible")
    fig.savefig(args.out / f"{name}_flowfield.png", dpi=130, bbox_inches="tight"); plt.close(fig)

    animate_search_comparison(grid, s, t, ra, rs, args.out / f"{name}_astar_vs_hpa.gif")

    starts = [tuple(map(int, free[i])) for i in rng.integers(0, len(free), 300)]
    # obstacles : un mur en travers du chemin optimal, à mi-parcours
    path = ff.path_from(starts[0]) or ra.path
    mid = path[len(path) // 2]
    wall = [(mid[0] + dr, mid[1] + dc) for dr in range(-12, 13) for dc in (-1, 0, 1)
            if grid.is_free(mid[0] + dr, mid[1] + dc) and (mid[0] + dr, mid[1] + dc) != t]
    animate_flowfield_agents(grid, t, starts, args.out / f"{name}_crowd.gif",
                             steps=int(ff.dist[np.isfinite(ff.dist)].max()) + 40,
                             obstacles_at={40: wall})
    print("Figures écrites dans", args.out)


if __name__ == "__main__":
    main()

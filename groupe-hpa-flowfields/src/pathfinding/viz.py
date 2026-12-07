"""Visualisations : cartes, chemins, structure HPA*, champ de flux, animations GIF."""

from __future__ import annotations

from pathlib import Path

import sys

import matplotlib

if "ipykernel" not in sys.modules:
    matplotlib.use("Agg")  # rendu sans écran pour les scripts ; dans Jupyter, on garde l'affichage inline
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
from matplotlib import animation  # noqa: E402
from matplotlib.colors import ListedColormap  # noqa: E402

from .flowfield import FlowField  # noqa: E402
from .grid import MOVES, Grid  # noqa: E402
from .hpa import HPAStar  # noqa: E402

TERRAIN = ListedColormap(["#3b3b3b", "#f4f1e8"])  # obstacle, libre
COLORS = {
    "A*": "#1f77b4",
    "HPA*": "#d62728",
    "HPA* lissé": "#2ca02c",
    "Champ de flux": "#9467bd",
}


def show_grid(grid: Grid, ax=None, title: str | None = None):
    ax = ax or plt.gca()
    ax.imshow(grid.passable, cmap=TERRAIN, interpolation="nearest", vmin=0, vmax=1)
    ax.set_xticks([])
    ax.set_yticks([])
    if title:
        ax.set_title(title)
    return ax


def plot_paths(grid: Grid, paths: dict[str, list], ax=None, title: str | None = None,
               start=None, goal=None):
    """Superpose plusieurs chemins (dictionnaire étiquette -> liste de cellules)."""
    ax = show_grid(grid, ax, title)
    for i, (label, path) in enumerate(paths.items()):
        if not path:
            continue
        arr = np.asarray(path)
        color = COLORS.get(label, f"C{i}")
        ax.plot(arr[:, 1], arr[:, 0], color=color, lw=1.8, label=label, alpha=0.9)
    if start is not None:
        ax.plot(start[1], start[0], "o", color="#ff7f0e", ms=8, mec="k", label="départ")
    if goal is not None:
        ax.plot(goal[1], goal[0], "*", color="#ffd700", ms=14, mec="k", label="but")
    ax.legend(loc="lower right", fontsize=8, framealpha=0.9)
    return ax


def plot_hpa_structure(hpa: HPAStar, ax=None, title: str | None = None, show_intra: bool = True,
                       abstract_path=None):
    """Clusters, nœuds abstraits, arêtes inter/intra et éventuellement un chemin abstrait."""
    grid = hpa.grid
    ax = show_grid(grid, ax, title)
    k = hpa.k
    for r in range(0, grid.height + 1, k):
        ax.axhline(r - 0.5, color="#4a90d9", lw=0.6, alpha=0.7)
    for c in range(0, grid.width + 1, k):
        ax.axvline(c - 0.5, color="#4a90d9", lw=0.6, alpha=0.7)
    if show_intra:
        for edges in hpa.intra.values():
            for (u, v) in edges:
                if u < v:
                    ax.plot([u[1], v[1]], [u[0], v[0]], color="#d62728", lw=0.4, alpha=0.35)
    nodes = np.array(list(hpa.adj.keys())) if hpa.adj else np.zeros((0, 2))
    if len(nodes):
        ax.plot(nodes[:, 1], nodes[:, 0], "o", color="#d62728", ms=2.2)
    if abstract_path:
        arr = np.asarray(abstract_path)
        ax.plot(arr[:, 1], arr[:, 0], "-o", color="#ff7f0e", lw=2, ms=4, label="chemin abstrait")
        ax.legend(loc="lower right", fontsize=8)
    return ax


def plot_flowfield(ff: FlowField, ax=None, title: str | None = None, step: int | None = None):
    """Champ d'intégration en couleur + flèches de direction sous-échantillonnées."""
    grid = ff.grid
    ax = ax or plt.gca()
    dist = np.where(np.isfinite(ff.dist), ff.dist, np.nan)
    im = ax.imshow(dist, cmap="viridis_r", interpolation="nearest")
    ax.imshow(np.where(grid.passable, np.nan, 1.0), cmap=ListedColormap(["#3b3b3b"]),
              interpolation="nearest")
    step = step or max(1, grid.height // 32)
    rr, cc = np.mgrid[0:grid.height:step, 0:grid.width:step]
    d = ff.direction[rr, cc]
    valid = d >= 0
    dr = np.array([m[0] for m in MOVES])[np.where(valid, d, 0)]
    dc = np.array([m[1] for m in MOVES])[np.where(valid, d, 0)]
    ax.quiver(cc[valid], rr[valid], dc[valid], -dr[valid], color="white", scale=None,
              scale_units="xy", angles="xy", width=0.0025, headwidth=3.5, pivot="mid",
              alpha=0.85)
    ax.plot(ff.goal[1], ff.goal[0], "*", color="#ffd700", ms=14, mec="k")
    ax.set_xticks([])
    ax.set_yticks([])
    if title:
        ax.set_title(title)
    return im


def animate_flowfield_agents(grid: Grid, goal, starts, out_path: str | Path, steps: int = 220,
                             obstacles_at: dict[int, list] | None = None, fps: int = 20,
                             frame_every: int = 2, title: str = "Champ de flux : foule vers une cible") -> Path:
    """GIF : des agents suivent le champ de flux ; des obstacles peuvent apparaître.

    ``obstacles_at`` : {pas: [cellules à bloquer]} — le champ est alors réparé
    localement et les agents changent de route en direct.
    """
    g = grid.copy()
    ff = FlowField(g, goal)
    positions = [tuple(s) for s in starts]
    obstacles_at = obstacles_at or {}
    fig, ax = plt.subplots(figsize=(6, 6))
    show_grid(g, ax)
    terrain = ax.images[0]
    ax.set_title(title, fontsize=10)
    ax.plot(goal[1], goal[0], "*", color="#ffd700", ms=16, mec="k", zorder=5)
    scat = ax.scatter([p[1] for p in positions], [p[0] for p in positions], s=9, c="#d62728", zorder=4)
    walls = ax.scatter([], [], s=10, marker="s", c="#ff7f0e", zorder=3)
    added: list = []
    info = ax.text(0.01, 0.99, "", transform=ax.transAxes, va="top", fontsize=8,
                   bbox=dict(facecolor="white", alpha=0.8, lw=0))
    frames = []
    msg = ""
    for t in range(steps):
        if t in obstacles_at:
            total = 0
            for cell in obstacles_at[t]:
                if tuple(cell) != tuple(goal):
                    total += ff.set_obstacle(tuple(cell), blocked=True)["updated"]
                    added.append(tuple(cell))
            msg = f"pas {t} : mur de {len(obstacles_at[t])} cases, réparation locale ({total} mises à jour cumulées)"
        positions = [ff.next_cell(p) or p for p in positions]
        if t % frame_every == 0:
            frames.append((g.passable.copy(), list(positions), msg or f"pas {t}", list(added)))

    def update(i):
        passable, pos, text, new_walls = frames[i]
        terrain.set_data(passable)
        walls.set_offsets(np.array([[c[1], c[0]] for c in new_walls]) if new_walls else np.zeros((0, 2)))
        scat.set_offsets(np.array([[p[1], p[0]] for p in pos]))
        info.set_text(text)
        return terrain, scat, walls, info

    anim = animation.FuncAnimation(fig, update, frames=len(frames), blit=False)
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    anim.save(out_path, writer=animation.PillowWriter(fps=fps))
    plt.close(fig)
    return out_path


def animate_search_comparison(grid: Grid, start, goal, astar_res, hpa_res, out_path: str | Path,
                              fps: int = 15, n_frames: int = 60) -> Path:
    """GIF côte à côte : tracé progressif du chemin A* et du chemin HPA*."""
    fig, axes = plt.subplots(1, 2, figsize=(10, 5))
    lines = []
    for ax, (label, res, color) in zip(axes, [("A* (optimal)", astar_res, COLORS["A*"]),
                                              ("HPA* k=16 + lissage", hpa_res, COLORS["HPA*"])]):
        show_grid(grid, ax, f"{label}\n{res.expanded} nœuds développés, coût {res.cost:.1f}")
        ax.plot(start[1], start[0], "o", color="#ff7f0e", ms=8, mec="k")
        ax.plot(goal[1], goal[0], "*", color="#ffd700", ms=14, mec="k")
        (ln,) = ax.plot([], [], color=color, lw=2)
        lines.append((ln, np.asarray(res.path)))

    def update(i):
        for ln, arr in lines:
            n = max(1, int(len(arr) * (i + 1) / n_frames))
            ln.set_data(arr[:n, 1], arr[:n, 0])
        return [ln for ln, _ in lines]

    anim = animation.FuncAnimation(fig, update, frames=n_frames, blit=False)
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    anim.save(out_path, writer=animation.PillowWriter(fps=fps))
    plt.close(fig)
    return out_path

"""Protocoles de mesure : qualité vs coût, passage à l'échelle, monde dynamique.

Chaque chemin produit est certifié par ``validate_path`` (vérificateur
indépendant) avant d'être compté ; l'optimal de référence est donné par A*.
Les temps sont des temps murs (``time.perf_counter``) en Python pur, sur la
même machine pour toutes les méthodes : ce sont les **rapports** entre méthodes
qui comptent, pas les valeurs absolues.
"""

from __future__ import annotations

import time
from typing import Callable

import numpy as np

from .astar import astar
from .flowfield import FlowField
from .grid import Cell, Grid, octile, validate_path
from .hpa import HPAStar


def sample_queries(grid: Grid, n: int, seed: int = 0, min_dist: float = 10.0) -> list[tuple[Cell, Cell]]:
    """Paires (départ, but) aléatoires, à distance octile au moins ``min_dist``."""
    rng = np.random.default_rng(seed)
    free = grid.free_cells()
    out: list[tuple[Cell, Cell]] = []
    while len(out) < n:
        a, b = free[rng.integers(len(free))], free[rng.integers(len(free))]
        s, t = (int(a[0]), int(a[1])), (int(b[0]), int(b[1]))
        if octile(s, t) >= min_dist:
            out.append((s, t))
    return out


def _timed(fn: Callable, *args):
    t0 = time.perf_counter()
    res = fn(*args)
    return res, time.perf_counter() - t0


def benchmark_queries(grid: Grid, queries, cluster_sizes=(8, 16, 32), weights=(1.5,),
                      map_name: str = "") -> tuple[list[dict], list[dict]]:
    """Compare A*, Weighted A* et HPA* (brut et lissé) sur les mêmes requêtes.

    Renvoie ``(lignes_requêtes, lignes_prétraitement)``.
    """
    rows: list[dict] = []
    prep: list[dict] = []
    optimal = {}
    for i, (s, t) in enumerate(queries):
        res, dt = _timed(astar, grid, s, t)
        cost = validate_path(grid, res.path, s, t)
        optimal[i] = cost
        rows.append(dict(map=map_name, method="A*", query=i, time_ms=dt * 1e3, cost=cost,
                         optimal=cost, ratio=1.0, expanded=res.expanded))
    for w in weights:
        for i, (s, t) in enumerate(queries):
            res, dt = _timed(astar, grid, s, t, octile, None, w)
            cost = validate_path(grid, res.path, s, t)
            rows.append(dict(map=map_name, method=f"WA* (w={w})", query=i, time_ms=dt * 1e3,
                             cost=cost, optimal=optimal[i], ratio=cost / optimal[i],
                             expanded=res.expanded))
    for k in cluster_sizes:
        for smooth in (False, True):
            hpa = HPAStar(grid, cluster_size=k, smooth=smooth)
            label = f"HPA* k={k}" + (" + lissage" if smooth else "")
            if not smooth:
                prep.append(dict(map=map_name, k=k, build_s=hpa.build_time, nodes=hpa.n_nodes,
                                 edges=hpa.n_edges, cached_cells=hpa.cached_cells,
                                 grid_cells=int(grid.passable.sum())))
            for i, (s, t) in enumerate(queries):
                res, dt = _timed(hpa.find_path, s, t)
                cost = validate_path(grid, res.path, s, t)
                rows.append(dict(map=map_name, method=label, query=i, time_ms=dt * 1e3,
                                 cost=cost, optimal=optimal[i], ratio=cost / optimal[i],
                                 expanded=res.expanded))
    return rows, prep


def benchmark_agents(grid: Grid, n_agents_list=(1, 10, 50, 100, 200), cluster_size: int = 16,
                     seed: int = 0) -> list[dict]:
    """N agents vers une même cible : coût total par méthode.

    * A* : une recherche par agent ;
    * HPA* : prétraitement (une fois) + une requête par agent ;
    * champ de flux : un Dijkstra depuis la cible + lecture des directions.
    """
    rng = np.random.default_rng(seed)
    free = grid.free_cells()
    goal = tuple(map(int, free[rng.integers(len(free))]))
    max_n = max(n_agents_list)
    starts = [tuple(map(int, free[rng.integers(len(free))])) for _ in range(max_n)]

    hpa, t_build = _timed(HPAStar, grid, cluster_size)
    rows = []
    for n in n_agents_list:
        sub = starts[:n]
        t0 = time.perf_counter()
        for s in sub:
            astar(grid, s, goal)
        t_astar = time.perf_counter() - t0

        t0 = time.perf_counter()
        for s in sub:
            hpa.find_path(s, goal)
        t_hpa = time.perf_counter() - t0

        t0 = time.perf_counter()
        ff = FlowField(grid, goal)
        for s in sub:
            ff.path_from(s)
        t_ff = time.perf_counter() - t0

        rows.append(dict(agents=n, method="A* par agent", total_s=t_astar))
        rows.append(dict(agents=n, method=f"HPA* k={cluster_size} (requêtes seules)", total_s=t_hpa))
        rows.append(dict(agents=n, method=f"HPA* k={cluster_size} (+ prétraitement)", total_s=t_hpa + t_build))
        rows.append(dict(agents=n, method="Champ de flux", total_s=t_ff))
    return rows


def benchmark_dynamic(grid: Grid, n_events: int = 30, cluster_size: int = 16, seed: int = 0,
                      check: bool = True, full_hpa_every: int = 5,
                      placement: str = "on_path") -> list[dict]:
    """Obstacles qui apparaissent pendant la simulation.

    ``placement`` :
    * ``"on_path"`` : sur le chemin courant d'un agent (pire cas : tout ce qui
      passait par là doit être recalculé) ;
    * ``"random"``  : n'importe quelle cellule libre (cas courant : beaucoup
      d'obstacles tombent dans des zones que peu de chemins traversent).

    Pour chaque événement, on mesure la réparation locale et le recalcul
    complet, pour le champ de flux et pour HPA*. Si ``check``, on vérifie que
    la réparation donne exactement le même champ que le recalcul.
    """
    rng = np.random.default_rng(seed)
    g = grid.copy()
    free = g.free_cells()
    goal = tuple(map(int, free[rng.integers(len(free))]))
    ff = FlowField(g, goal)
    hpa = HPAStar(g, cluster_size)  # partage la même grille : mises à jour cohérentes
    rows = []
    for e in range(n_events):
        if placement == "on_path":
            # une cellule sur le chemin d'un agent aléatoire (obstacle « gênant »)
            s = tuple(map(int, free[rng.integers(len(free))]))
            path = ff.path_from(s)
            if not path or len(path) < 4:
                continue
            cell = path[rng.integers(1, len(path) - 1)]
        else:
            cell = tuple(map(int, free[rng.integers(len(free))]))
        if cell == goal or not g.is_free(*cell):
            continue
        st_ff = ff.set_obstacle(cell, blocked=True)
        # HPA* : la grille est déjà modifiée par le champ ; on répare le graphe
        t0 = time.perf_counter()
        st_hpa = hpa.set_obstacle(cell, blocked=True)
        t_hpa_local = time.perf_counter() - t0

        full_ff, t_ff_full = _timed(FlowField, g.copy(), goal)
        # le recalcul complet d'HPA* coûte ~1 s : on ne le mesure qu'un événement sur N
        t_hpa_full = float("nan")
        if e % full_hpa_every == 0:
            _, t_hpa_full = _timed(HPAStar, g.copy(), cluster_size)
        if check:
            same = np.array_equal(np.isinf(ff.dist), np.isinf(full_ff.dist)) and np.allclose(
                np.nan_to_num(ff.dist, posinf=0), np.nan_to_num(full_ff.dist, posinf=0))
            if not same:
                raise AssertionError("réparation du champ incohérente avec le recalcul complet")
        rows.append(dict(placement=placement, event=e, ff_local_ms=st_ff["time"] * 1e3, ff_full_ms=t_ff_full * 1e3,
                         ff_cells_updated=st_ff["updated"], hpa_local_ms=t_hpa_local * 1e3,
                         hpa_full_ms=t_hpa_full * 1e3,
                         hpa_clusters=st_hpa["clusters_recomputed"]))
    return rows

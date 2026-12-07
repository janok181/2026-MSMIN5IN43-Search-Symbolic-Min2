"""A* et Dijkstra sur grille, avec restriction optionnelle à un rectangle.

La restriction (``bounds``) sert à HPA* : les chemins intra-cluster sont
calculés sans sortir du cluster.
"""

from __future__ import annotations

import heapq
from dataclasses import dataclass, field
from typing import Callable, Iterable

from .grid import Cell, Grid, octile

# rectangle (r0, c0, r1, c1) : lignes r0..r1-1, colonnes c0..c1-1
Bounds = tuple[int, int, int, int]


@dataclass
class SearchResult:
    """Résultat d'une recherche de chemin."""

    path: list[Cell] | None
    cost: float
    expanded: int  # nombre de nœuds développés (sortis de la file)
    extra: dict = field(default_factory=dict)

    @property
    def found(self) -> bool:
        return self.path is not None


def _in(bounds: Bounds | None, r: int, c: int) -> bool:
    return bounds is None or (bounds[0] <= r < bounds[2] and bounds[1] <= c < bounds[3])


def reconstruct(parent: dict[Cell, Cell | None], goal: Cell) -> list[Cell]:
    path = [goal]
    node = parent[goal]
    while node is not None:
        path.append(node)
        node = parent[node]
    path.reverse()
    return path


def astar(grid: Grid, start: Cell, goal: Cell,
          heuristic: Callable[[Cell, Cell], float] = octile,
          bounds: Bounds | None = None, weight: float = 1.0) -> SearchResult:
    """A* (optimal si ``weight == 1`` et heuristique admissible).

    * ``weight > 1`` donne Weighted A* : chemin au plus ``weight`` fois l'optimal,
      souvent beaucoup moins de nœuds développés.
    * Les égalités de f sont départagées en faveur du plus petit h (on « fonce »
      vers le but), ce qui réduit fortement les expansions sur les grilles ouvertes.
    """
    start, goal = tuple(start), tuple(goal)
    if not grid.is_free(*start) or not grid.is_free(*goal):
        return SearchResult(None, float("inf"), 0)
    if not (_in(bounds, *start) and _in(bounds, *goal)):
        return SearchResult(None, float("inf"), 0)

    g = {start: 0.0}
    parent: dict[Cell, Cell | None] = {start: None}
    h0 = heuristic(start, goal)
    open_heap = [(weight * h0, h0, 0.0, start)]
    closed: set[Cell] = set()
    expanded = 0
    neighbors = grid.neighbors

    while open_heap:
        _, _, gu, u = heapq.heappop(open_heap)
        if u in closed:
            continue
        closed.add(u)
        expanded += 1
        if u == goal:
            return SearchResult(reconstruct(parent, goal), gu, expanded)
        for nr, nc, cost in neighbors(*u):
            v = (nr, nc)
            if v in closed or not _in(bounds, nr, nc):
                continue
            gv = gu + cost
            if gv < g.get(v, float("inf")):
                g[v] = gv
                parent[v] = u
                hv = heuristic(v, goal)
                heapq.heappush(open_heap, (gv + weight * hv, hv, gv, v))
    return SearchResult(None, float("inf"), expanded)


def dijkstra(grid: Grid, sources: Iterable[Cell], bounds: Bounds | None = None,
             targets: Iterable[Cell] | None = None) -> tuple[dict[Cell, float], dict[Cell, Cell | None], int]:
    """Dijkstra multi-sources.

    Si ``targets`` est donné, la recherche s'arrête dès que toutes les cibles
    atteignables ont été fermées (utile pour les arêtes intra-cluster de HPA*).
    Renvoie ``(dist, parent, expanded)``.
    """
    dist: dict[Cell, float] = {}
    parent: dict[Cell, Cell | None] = {}
    heap: list[tuple[float, Cell]] = []
    for s in sources:
        s = tuple(s)
        if grid.is_free(*s) and _in(bounds, *s):
            dist[s] = 0.0
            parent[s] = None
            heap.append((0.0, s))
    heapq.heapify(heap)
    remaining = set(map(tuple, targets)) if targets is not None else None
    closed: set[Cell] = set()
    expanded = 0
    while heap:
        du, u = heapq.heappop(heap)
        if u in closed:
            continue
        closed.add(u)
        expanded += 1
        if remaining is not None:
            remaining.discard(u)
            if not remaining:
                break
        for nr, nc, cost in grid.neighbors(*u):
            v = (nr, nc)
            if v in closed or not _in(bounds, nr, nc):
                continue
            dv = du + cost
            if dv < dist.get(v, float("inf")):
                dist[v] = dv
                parent[v] = u
                heapq.heappush(heap, (dv, v))
    # ne renvoyer que les distances définitives (fermées)
    dist = {k: v for k, v in dist.items() if k in closed}
    return dist, parent, expanded

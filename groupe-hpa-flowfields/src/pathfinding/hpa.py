"""HPA* — Hierarchical Path-Finding A* (Botea, Müller & Schaeffer, 2004).

Principe
--------
1. **Découpage** : la grille est découpée en clusters carrés de ``k x k`` cellules.
2. **Entrées** : le long de chaque frontière entre deux clusters voisins, on
   repère les segments maximaux de cellules libres des deux côtés (« entrées »).
   Une entrée courte (< ``max_entrance_width``) donne une transition en son
   milieu, une entrée longue donne deux transitions à ses extrémités.
3. **Graphe abstrait** : chaque extrémité de transition est un nœud abstrait.
   * arêtes *inter*-cluster : les deux cellules d'une transition (coût 1) ;
   * arêtes *intra*-cluster : plus court chemin entre deux nœuds d'un même
     cluster **sans sortir du cluster** (Dijkstra borné), chemin mis en cache.
4. **Requête** : on insère temporairement le départ S et le but G dans le
   graphe (reliés aux nœuds de leur cluster), on lance A* sur le graphe abstrait
   (quelques centaines de nœuds au lieu de dizaines de milliers de cellules),
   puis on **raffine** le chemin abstrait en concaténant les chemins en cache.
5. **Lissage** (optionnel) : on remplace des portions du chemin par des segments
   de Bresenham lorsqu'ils sont valides, ce qui supprime les détours imposés
   par le passage obligé aux points de transition.

Le chemin obtenu est *quasi-optimal* : la contrainte « passer par un point de
transition » et la restriction intra-cluster peuvent l'allonger. On mesure ce
surcoût dans les benchmarks.

**Mise à jour incrémentale** : quand une cellule change, seules les frontières
de son cluster et les arêtes intra des clusters concernés (au plus 5) sont
recalculées — le reste du graphe est réutilisé tel quel.
"""

from __future__ import annotations

import heapq
import math
import time
from collections import defaultdict

from .astar import Bounds, SearchResult, dijkstra, reconstruct
from .grid import Cell, Grid, octile, path_cost

ClusterId = tuple[int, int]
BorderKey = tuple[ClusterId, ClusterId]  # (cluster, voisin est ou sud)
Transition = tuple[Cell, Cell]


def bresenham(a: Cell, b: Cell) -> list[Cell]:
    """Segment de cellules 8-connexes entre a et b (algorithme de Bresenham).

    Sur une grille 8-connexe, ce segment a un coût exactement égal à la
    distance octile : c'est le chemin le plus court possible s'il est libre.
    """
    (r0, c0), (r1, c1) = a, b
    dr, dc = abs(r1 - r0), abs(c1 - c0)
    sr, sc = (1 if r1 > r0 else -1), (1 if c1 > c0 else -1)
    cells = [(r0, c0)]
    err = dc - dr
    r, c = r0, c0
    while (r, c) != (r1, c1):
        e2 = 2 * err
        step_r = step_c = 0
        if e2 > -dr:
            err -= dr
            step_c = sc
        if e2 < dc:
            err += dc
            step_r = sr
        r, c = r + step_r, c + step_c
        cells.append((r, c))
    return cells


def _segment_valid(grid: Grid, cells: list[Cell]) -> bool:
    return all(grid.move_cost(a, b) is not None for a, b in zip(cells, cells[1:]))


def smooth_path(grid: Grid, path: list[Cell]) -> list[Cell]:
    """Lissage glouton par « string pulling » sur segments de Bresenham.

    Depuis une ancre i, on avance j tant que le segment [i, j] est valide, puis
    on fixe ce segment et on recommence depuis son extrémité. Un segment de
    Bresenham coûtant la distance octile (le minimum possible), le chemin lissé
    n'est jamais plus long que l'original.
    """
    if len(path) < 3:
        return list(path)
    out = [path[0]]
    i = 0
    n = len(path)
    while i < n - 1:
        best_j = i + 1
        best_seg = [path[i], path[i + 1]]
        j = i + 2
        while j < n:
            seg = bresenham(path[i], path[j])
            if not _segment_valid(grid, seg):
                break
            best_j, best_seg = j, seg
            j += 1
        # ne garder le segment que s'il ne rallonge pas le chemin
        original = path[i:best_j + 1]
        if path_cost(grid, best_seg) <= path_cost(grid, original) + 1e-9:
            out.extend(best_seg[1:])
        else:
            out.extend(original[1:])
        i = best_j
    return out


class HPAStar:
    """HPA* à un niveau d'abstraction (grille + graphe abstrait de clusters)."""

    def __init__(self, grid: Grid, cluster_size: int = 16, max_entrance_width: int = 6,
                 smooth: bool = False):
        if cluster_size < 2:
            raise ValueError("cluster_size doit être >= 2")
        self.grid = grid
        self.k = cluster_size
        self.max_entrance_width = max_entrance_width
        self.smooth = smooth
        self.n_rows = math.ceil(grid.height / self.k)
        self.n_cols = math.ceil(grid.width / self.k)
        self.borders: dict[BorderKey, list[Transition]] = {}
        self.cluster_nodes: dict[ClusterId, set[Cell]] = {}
        self.intra: dict[ClusterId, dict[tuple[Cell, Cell], tuple[float, list[Cell]]]] = {}
        self.adj: dict[Cell, dict[Cell, float]] = {}
        t0 = time.perf_counter()
        self.build()
        self.build_time = time.perf_counter() - t0

    # ------------------------------------------------------------ géométrie
    def cluster_of(self, cell: Cell) -> ClusterId:
        return cell[0] // self.k, cell[1] // self.k

    def cluster_bounds(self, cid: ClusterId) -> Bounds:
        i, j = cid
        k = self.k
        return (i * k, j * k, min((i + 1) * k, self.grid.height), min((j + 1) * k, self.grid.width))

    def clusters(self):
        for i in range(self.n_rows):
            for j in range(self.n_cols):
                yield (i, j)

    def _borders_of(self, cid: ClusterId) -> list[BorderKey]:
        """Frontières (au plus 4) touchant le cluster ``cid``."""
        i, j = cid
        keys = []
        if j + 1 < self.n_cols:
            keys.append(((i, j), (i, j + 1)))
        if i + 1 < self.n_rows:
            keys.append(((i, j), (i + 1, j)))
        if j > 0:
            keys.append(((i, j - 1), (i, j)))
        if i > 0:
            keys.append(((i - 1, j), (i, j)))
        return keys

    # -------------------------------------------------------- construction
    def _compute_border(self, key: BorderKey) -> list[Transition]:
        """Transitions le long de la frontière entre deux clusters adjacents."""
        a, b = key
        free = self.grid.is_free
        r0, c0, r1, c1 = self.cluster_bounds(a)
        if b[1] == a[1] + 1:  # voisin à l'est : frontière verticale
            ca, cb = c1 - 1, c1
            pairs = [((r, ca), (r, cb)) for r in range(r0, r1)]
        else:  # voisin au sud : frontière horizontale
            ra, rb = r1 - 1, r1
            pairs = [((ra, c), (rb, c)) for c in range(c0, c1)]

        transitions: list[Transition] = []
        run: list[Transition] = []
        for pair in pairs + [None]:  # sentinelle pour fermer le dernier segment
            if pair is not None and free(*pair[0]) and free(*pair[1]):
                run.append(pair)
                continue
            if run:
                if len(run) < self.max_entrance_width:
                    transitions.append(run[len(run) // 2])
                else:
                    transitions.append(run[0])
                    transitions.append(run[-1])
                run = []
        return transitions

    def _compute_nodes(self, cid: ClusterId) -> set[Cell]:
        nodes: set[Cell] = set()
        for key in self._borders_of(cid):
            side = 0 if key[0] == cid else 1
            for t in self.borders.get(key, ()):
                nodes.add(t[side])
        return nodes

    def _compute_intra(self, cid: ClusterId) -> dict[tuple[Cell, Cell], tuple[float, list[Cell]]]:
        """Plus courts chemins entre nœuds d'un cluster, sans en sortir."""
        nodes = sorted(self.cluster_nodes[cid])
        bounds = self.cluster_bounds(cid)
        edges: dict[tuple[Cell, Cell], tuple[float, list[Cell]]] = {}
        for idx, u in enumerate(nodes):
            targets = nodes[idx + 1:]
            if not targets:
                break
            dist, parent, _ = dijkstra(self.grid, [u], bounds=bounds, targets=targets)
            for v in targets:
                if v in dist:
                    path = reconstruct(parent, v)
                    edges[(u, v)] = (dist[v], path)
                    edges[(v, u)] = (dist[v], path[::-1])
        return edges

    def _rebuild_adjacency(self) -> None:
        adj: dict[Cell, dict[Cell, float]] = defaultdict(dict)
        for transitions in self.borders.values():
            for a, b in transitions:
                adj[a][b] = 1.0
                adj[b][a] = 1.0
        for edges in self.intra.values():
            for (u, v), (cost, _) in edges.items():
                adj[u][v] = cost
        self.adj = dict(adj)

    def build(self) -> None:
        self.borders = {}
        for cid in self.clusters():
            for key in self._borders_of(cid):
                if key[0] == cid:  # chaque frontière une seule fois
                    self.borders[key] = self._compute_border(key)
        self.cluster_nodes = {cid: self._compute_nodes(cid) for cid in self.clusters()}
        self.intra = {cid: self._compute_intra(cid) for cid in self.clusters()}
        self._rebuild_adjacency()

    # ----------------------------------------------------------- statistiques
    @property
    def n_nodes(self) -> int:
        return len(self.adj)

    @property
    def n_edges(self) -> int:
        return sum(len(v) for v in self.adj.values()) // 2

    @property
    def cached_cells(self) -> int:
        """Taille mémoire du cache de chemins intra (nombre de cellules stockées)."""
        return sum(len(p) for edges in self.intra.values() for _, p in edges.values())

    # ------------------------------------------------------------- requête
    def _insert(self, cell: Cell, extra_targets: list[Cell], overlay, tmp_paths) -> int:
        """Relie temporairement ``cell`` aux nœuds de son cluster."""
        cid = self.cluster_of(cell)
        nodes = self.cluster_nodes[cid]
        targets = [n for n in nodes if n != cell] + [t for t in extra_targets if t != cell]
        if not targets:
            return 0
        dist, parent, expanded = dijkstra(self.grid, [cell], bounds=self.cluster_bounds(cid),
                                          targets=targets)
        for t in targets:
            if t in dist:
                path = reconstruct(parent, t)
                overlay[cell][t] = dist[t]
                overlay[t][cell] = dist[t]
                tmp_paths[(cell, t)] = path
                tmp_paths[(t, cell)] = path[::-1]
        return expanded

    def find_path(self, start: Cell, goal: Cell) -> SearchResult:
        start, goal = tuple(start), tuple(goal)
        grid = self.grid
        if not grid.is_free(*start) or not grid.is_free(*goal):
            return SearchResult(None, float("inf"), 0)
        if start == goal:
            return SearchResult([start], 0.0, 0)

        t0 = time.perf_counter()
        overlay: dict[Cell, dict[Cell, float]] = defaultdict(dict)
        tmp_paths: dict[tuple[Cell, Cell], list[Cell]] = {}
        same = self.cluster_of(start) == self.cluster_of(goal)
        exp_insert = self._insert(start, [goal] if same else [], overlay, tmp_paths)
        exp_insert += self._insert(goal, [], overlay, tmp_paths)
        t_insert = time.perf_counter() - t0

        # --- A* sur le graphe abstrait
        adj = self.adj
        g = {start: 0.0}
        parent: dict[Cell, Cell | None] = {start: None}
        heap = [(octile(start, goal), 0.0, start)]
        closed: set[Cell] = set()
        exp_abs = 0
        found = False
        while heap:
            _, gu, u = heapq.heappop(heap)
            if u in closed:
                continue
            closed.add(u)
            exp_abs += 1
            if u == goal:
                found = True
                break
            nbrs = adj.get(u, {})
            extra = overlay.get(u)
            items = list(nbrs.items()) + (list(extra.items()) if extra else [])
            for v, w in items:
                if v in closed:
                    continue
                gv = gu + w
                if gv < g.get(v, float("inf")):
                    g[v] = gv
                    parent[v] = u
                    heapq.heappush(heap, (gv + octile(v, goal), gv, v))
        t_abstract = time.perf_counter() - t0 - t_insert
        if not found:
            return SearchResult(None, float("inf"), exp_insert + exp_abs,
                                extra={"insert": exp_insert, "abstract": exp_abs})

        # --- raffinement : concaténation des chemins en cache
        abstract_path = reconstruct(parent, goal)
        path: list[Cell] = [start]
        for u, v in zip(abstract_path, abstract_path[1:]):
            if (u, v) in tmp_paths:
                seg = tmp_paths[(u, v)]
            elif self.cluster_of(u) != self.cluster_of(v):
                seg = [u, v]
            else:
                seg = self.intra[self.cluster_of(u)][(u, v)][1]
            path.extend(seg[1:])
        if self.smooth:
            path = smooth_path(grid, path)
        t_total = time.perf_counter() - t0
        return SearchResult(path, path_cost(grid, path), exp_insert + exp_abs, extra={
            "insert": exp_insert, "abstract": exp_abs, "abstract_path": abstract_path,
            "t_insert": t_insert, "t_abstract": t_abstract, "t_total": t_total,
        })

    # ------------------------------------------------ mise à jour dynamique
    def set_obstacle(self, cell: Cell, blocked: bool = True) -> dict:
        """Modifie une cellule et répare localement le graphe abstrait.

        Renvoie des statistiques : temps, nombre de clusters recalculés.
        """
        t0 = time.perf_counter()
        r, c = cell
        self.grid.set_blocked(r, c, blocked)
        cid = self.cluster_of(cell)
        affected = {cid}
        for key in self._borders_of(cid):
            self.borders[key] = self._compute_border(key)
            affected.update(key)
        for a in affected:
            self.cluster_nodes[a] = self._compute_nodes(a)
        for a in affected:
            self.intra[a] = self._compute_intra(a)
        self._rebuild_adjacency()
        return {"time": time.perf_counter() - t0, "clusters_recomputed": len(affected)}

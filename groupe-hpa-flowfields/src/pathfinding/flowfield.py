"""Champs de flux (flow fields) pour le déplacement de foules vers une cible commune.

Principe
--------
Au lieu de calculer un chemin par agent, on calcule **une seule fois** :

1. le **champ d'intégration** ``dist[r, c]`` : distance exacte de chaque cellule
   à la cible (Dijkstra inversé lancé depuis la cible) ;
2. le **champ de directions** ``next[r, c]`` : pour chaque cellule, le voisin
   qui minimise ``coût du pas + dist[voisin]``.

Chaque agent n'a plus qu'à lire la direction de sa cellule à chaque pas :
coût O(1) par agent et par pas, quel que soit le nombre d'agents. Les chemins
suivis sont **optimaux** (ce sont ceux de l'arbre des plus courts chemins).

Mise à jour incrémentale
------------------------
Quand une cellule change, on ne relance pas Dijkstra sur toute la carte :

* **obstacle ajouté** : seules les cellules dont le plus court chemin passait par
  la cellule (ou par un pas diagonal devenu interdit) voient leur distance
  augmenter. On les identifie en remontant l'arbre des directions, on les
  réinitialise, puis on relance Dijkstra *uniquement sur cette zone* depuis sa
  bordure intacte ;
* **obstacle retiré** : les distances ne peuvent que diminuer ; on propage les
  diminutions depuis la cellule libérée (Dijkstra « décroissant » local).

Le résultat est identique à un recalcul complet (vérifié par les tests).
"""

from __future__ import annotations

import heapq
import time

import numpy as np

from .grid import MOVES, SQRT2, Cell, Grid

INF = float("inf")
NO_DIR = -1  # pas de direction (obstacle, cible, ou cellule inaccessible)


class FlowField:
    """Champ d'intégration + champ de directions vers une cible."""

    def __init__(self, grid: Grid, goal: Cell):
        goal = tuple(goal)
        if not grid.is_free(*goal):
            raise ValueError(f"la cible {goal} est un obstacle")
        self.grid = grid
        self.goal = goal
        t0 = time.perf_counter()
        self.expanded = 0
        self._compute_full()
        self.build_time = time.perf_counter() - t0

    # ----------------------------------------------------------- calcul
    def _compute_full(self) -> None:
        h, w = self.grid.height, self.grid.width
        dist = [[INF] * w for _ in range(h)]
        gr, gc = self.goal
        dist[gr][gc] = 0.0
        heap = [(0.0, gr, gc)]
        neighbors = self.grid.neighbors
        expanded = 0
        while heap:
            d, r, c = heapq.heappop(heap)
            if d > dist[r][c]:
                continue
            expanded += 1
            for nr, nc, cost in neighbors(r, c):
                nd = d + cost
                if nd < dist[nr][nc]:
                    dist[nr][nc] = nd
                    heapq.heappush(heap, (nd, nr, nc))
        self.dist = np.array(dist, dtype=float)
        self.expanded = expanded
        self.direction = self._directions_vectorized()

    def _directions_vectorized(self) -> np.ndarray:
        """Indice (dans ``MOVES``) du meilleur pas pour chaque cellule, calcul numpy."""
        h, w = self.grid.height, self.grid.width
        p = self.grid.passable
        dist = self.dist
        pad_d = np.pad(dist, 1, constant_values=INF)
        pad_p = np.pad(p, 1, constant_values=False)
        best = np.full((h, w), INF)
        best_dir = np.full((h, w), NO_DIR, dtype=np.int8)
        for k, (dr, dc, cost) in enumerate(MOVES):
            cand = pad_d[1 + dr:1 + dr + h, 1 + dc:1 + dc + w] + cost
            if dr and dc:  # pas de coupe de coin
                ok = pad_p[1 + dr:1 + dr + h, 1:1 + w] & pad_p[1:1 + h, 1 + dc:1 + dc + w]
                cand = np.where(ok, cand, INF)
            better = cand < best - 1e-12
            best = np.where(better, cand, best)
            best_dir = np.where(better, k, best_dir).astype(np.int8)
        best_dir[~p] = NO_DIR
        best_dir[~np.isfinite(dist)] = NO_DIR
        best_dir[self.goal] = NO_DIR
        return best_dir

    def _best_dir(self, r: int, c: int) -> int:
        """Meilleure direction pour une cellule (version scalaire, pour les mises à jour)."""
        if (r, c) == self.goal or not self.grid.is_free(r, c) or not np.isfinite(self.dist[r, c]):
            return NO_DIR
        best, best_k = INF, NO_DIR
        for k, (dr, dc, cost) in enumerate(MOVES):
            nr, nc = r + dr, c + dc
            if self.grid.move_cost((r, c), (nr, nc)) is None:
                continue
            cand = self.dist[nr, nc] + cost
            if cand < best - 1e-12:
                best, best_k = cand, k
        return best_k

    # ------------------------------------------------------------ requêtes
    def next_cell(self, cell: Cell) -> Cell | None:
        k = int(self.direction[cell])
        if k == NO_DIR:
            return None
        dr, dc, _ = MOVES[k]
        return cell[0] + dr, cell[1] + dc

    def path_from(self, start: Cell, max_steps: int | None = None) -> list[Cell] | None:
        """Chemin obtenu en suivant les directions depuis ``start``."""
        start = tuple(start)
        if not self.grid.is_free(*start) or not np.isfinite(self.dist[start]):
            return None
        path = [start]
        limit = max_steps or self.grid.height * self.grid.width
        cell = start
        while cell != self.goal and len(path) <= limit:
            nxt = self.next_cell(cell)
            if nxt is None:
                return None
            path.append(nxt)
            cell = nxt
        return path if cell == self.goal else None

    def distance(self, cell: Cell) -> float:
        return float(self.dist[tuple(cell)])

    # ------------------------------------------------ mises à jour locales
    def _children(self, r: int, c: int):
        """Cellules dont la direction pointe vers (r, c)."""
        for dr, dc, _ in MOVES:
            nr, nc = r - dr, c - dc  # le voisin v tel que v + (dr, dc) = (r, c)
            if 0 <= nr < self.grid.height and 0 <= nc < self.grid.width:
                k = int(self.direction[nr, nc])
                if k != NO_DIR and MOVES[k][0] == dr and MOVES[k][1] == dc:
                    yield nr, nc

    def set_obstacle(self, cell: Cell, blocked: bool = True) -> dict:
        """Modifie une cellule et répare le champ localement.

        Renvoie ``{"time", "updated"}`` : temps de réparation et nombre de
        cellules dont la distance a été recalculée.
        """
        cell = tuple(cell)
        if cell == self.goal and blocked:
            raise ValueError("impossible de bloquer la cible du champ")
        if self.grid.is_free(*cell) == (not blocked):
            return {"time": 0.0, "updated": 0}
        t0 = time.perf_counter()
        self.grid.set_blocked(*cell, blocked)
        updated = self._repair_increase(cell) if blocked else self._repair_decrease(cell)
        return {"time": time.perf_counter() - t0, "updated": updated}

    def _repair_increase(self, cell: Cell) -> int:
        """Obstacle ajouté : les distances ne peuvent qu'augmenter."""
        grid, dist, direction = self.grid, self.dist, self.direction
        r0, c0 = cell
        # 1. cellules directement invalidées : la cellule elle-même et les
        #    voisins dont le pas (vers elle, ou diagonal le long d'elle) est devenu interdit
        seeds = [cell]
        for dr in (-1, 0, 1):
            for dc in (-1, 0, 1):
                r, c = r0 + dr, c0 + dc
                if (dr, dc) == (0, 0) or not grid.in_bounds(r, c):
                    continue
                nxt = self.next_cell((r, c))
                if nxt is not None and grid.move_cost((r, c), nxt) is None:
                    seeds.append((r, c))
        # 2. zone affectée : descendants des cellules invalidées dans l'arbre des directions
        affected = set()
        stack = list(seeds)
        while stack:
            u = stack.pop()
            if u in affected:
                continue
            affected.add(u)
            stack.extend(v for v in self._children(*u) if v not in affected)
        for u in affected:
            dist[u] = INF
            direction[u] = NO_DIR
        # 3. ré-ensemencement depuis la bordure intacte, puis Dijkstra local
        heap = []
        for (r, c) in affected:
            if not grid.is_free(r, c):
                continue
            best = INF
            for nr, nc, cost in grid.neighbors(r, c):
                cand = dist[nr, nc] + cost
                if cand < best:
                    best = cand
            if best < INF:
                dist[r, c] = best
                heap.append((best, r, c))
        heapq.heapify(heap)
        self._propagate(heap)
        for (r, c) in affected:
            direction[r, c] = self._best_dir(r, c)
        return len(affected)

    def _repair_decrease(self, cell: Cell) -> int:
        """Obstacle retiré : les distances ne peuvent que diminuer."""
        grid, dist = self.grid, self.dist
        r0, c0 = cell
        heap = []
        # la cellule libérée et ses voisins (de nouveaux pas diagonaux sont possibles)
        for dr in (-1, 0, 1):
            for dc in (-1, 0, 1):
                r, c = r0 + dr, c0 + dc
                if not grid.is_free(r, c):
                    continue
                best = dist[r, c]
                for nr, nc, cost in grid.neighbors(r, c):
                    cand = dist[nr, nc] + cost
                    if cand < best - 1e-12:
                        best = cand
                if best < dist[r, c] - 1e-12:
                    dist[r, c] = best
                    heapq.heappush(heap, (best, r, c))
        changed = self._propagate(heap)
        changed.update((r0 + dr, c0 + dc) for dr in (-1, 0, 1) for dc in (-1, 0, 1)
                       if grid.in_bounds(r0 + dr, c0 + dc))
        for (r, c) in changed:
            self.direction[r, c] = self._best_dir(r, c)
        return len(changed)

    def _propagate(self, heap) -> set[Cell]:
        """Dijkstra local : propage les distances depuis les cellules du tas."""
        grid, dist = self.grid, self.dist
        changed: set[Cell] = set()
        while heap:
            d, r, c = heapq.heappop(heap)
            if d > dist[r, c] + 1e-12:
                continue
            changed.add((r, c))
            for nr, nc, cost in grid.neighbors(r, c):
                nd = d + cost
                if nd < dist[nr, nc] - 1e-12:
                    dist[nr, nc] = nd
                    heapq.heappush(heap, (nd, nr, nc))
        return changed


def simulate_agents(field: FlowField, starts: list[Cell], max_steps: int = 10_000) -> list[list[Cell]]:
    """Fait avancer chaque agent d'une cellule par pas en suivant le champ.

    Renvoie la trajectoire de chaque agent (pas de gestion des collisions :
    hors périmètre, cf. limites dans le README).
    """
    trajectories = [[tuple(s)] for s in starts]
    active = [i for i, s in enumerate(starts) if field.next_cell(tuple(s)) is not None]
    for _ in range(max_steps):
        if not active:
            break
        still = []
        for i in active:
            nxt = field.next_cell(trajectories[i][-1])
            if nxt is not None:
                trajectories[i].append(nxt)
                if nxt != field.goal:
                    still.append(i)
        active = still
    return trajectories


__all__ = ["FlowField", "simulate_agents", "INF", "NO_DIR", "SQRT2"]

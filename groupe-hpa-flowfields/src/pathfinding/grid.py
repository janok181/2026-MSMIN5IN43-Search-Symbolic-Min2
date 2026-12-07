"""Grille 2D 8-connexe : représentation commune à tous les algorithmes.

Conventions
-----------
* Une cellule est un couple ``(r, c)`` (ligne, colonne).
* ``passable[r, c]`` vaut ``True`` si la cellule est franchissable.
* Déplacements : 4 orthogonaux (coût 1) et 4 diagonaux (coût sqrt(2)).
* **Pas de coupe de coin** : un déplacement diagonal n'est autorisé que si les
  deux cellules orthogonales qu'il longe sont libres. C'est la convention des
  benchmarks MovingAI et celle de l'article HPA* (Botea et al., 2004).
"""

from __future__ import annotations

import math
from pathlib import Path
from typing import Iterator, Sequence

import numpy as np

Cell = tuple[int, int]

SQRT2 = math.sqrt(2.0)

# (dr, dc, coût) — orthogonaux d'abord, puis diagonaux
MOVES: tuple[tuple[int, int, float], ...] = (
    (-1, 0, 1.0), (1, 0, 1.0), (0, -1, 1.0), (0, 1, 1.0),
    (-1, -1, SQRT2), (-1, 1, SQRT2), (1, -1, SQRT2), (1, 1, SQRT2),
)


def octile(a: Cell, b: Cell) -> float:
    """Distance octile : longueur du plus court chemin sans obstacle.

    C'est une heuristique admissible et cohérente pour une grille 8-connexe
    avec coûts 1 / sqrt(2).
    """
    dr = abs(a[0] - b[0])
    dc = abs(a[1] - b[1])
    return max(dr, dc) + (SQRT2 - 1.0) * min(dr, dc)


class Grid:
    """Carte binaire franchissable / bloquée."""

    def __init__(self, passable: np.ndarray):
        self.passable = np.array(passable, dtype=bool, copy=True)
        if self.passable.ndim != 2:
            raise ValueError("la grille doit être un tableau 2D")
        self.height, self.width = self.passable.shape

    # ------------------------------------------------------------------ accès
    def in_bounds(self, r: int, c: int) -> bool:
        return 0 <= r < self.height and 0 <= c < self.width

    def is_free(self, r: int, c: int) -> bool:
        return 0 <= r < self.height and 0 <= c < self.width and bool(self.passable[r, c])

    def neighbors(self, r: int, c: int) -> Iterator[tuple[int, int, float]]:
        """Voisins franchissables de ``(r, c)`` avec le coût du déplacement."""
        p = self.passable
        h, w = self.height, self.width
        for dr, dc, cost in MOVES:
            nr, nc = r + dr, c + dc
            if not (0 <= nr < h and 0 <= nc < w) or not p[nr, nc]:
                continue
            if dr and dc and not (p[r + dr, c] and p[r, c + dc]):
                continue  # coupe de coin interdite
            yield nr, nc, cost

    def move_cost(self, a: Cell, b: Cell) -> float | None:
        """Coût du déplacement élémentaire a -> b, ou ``None`` s'il est invalide."""
        dr, dc = b[0] - a[0], b[1] - a[1]
        if max(abs(dr), abs(dc)) != 1 or not self.is_free(*a) or not self.is_free(*b):
            return None
        if dr and dc:
            if not (self.is_free(a[0] + dr, a[1]) and self.is_free(a[0], a[1] + dc)):
                return None
            return SQRT2
        return 1.0

    def set_blocked(self, r: int, c: int, blocked: bool = True) -> None:
        self.passable[r, c] = not blocked

    def copy(self) -> "Grid":
        return Grid(self.passable)

    def free_cells(self) -> np.ndarray:
        """Tableau (n, 2) des cellules libres."""
        return np.argwhere(self.passable)

    @property
    def free_ratio(self) -> float:
        return float(self.passable.mean())

    def __repr__(self) -> str:
        return f"Grid({self.height}x{self.width}, libre={self.free_ratio:.0%})"

    # ------------------------------------------------------- construction
    @classmethod
    def from_ascii(cls, lines: Sequence[str] | str) -> "Grid":
        """``.`` = libre, tout autre caractère = obstacle (pratique pour les tests)."""
        if isinstance(lines, str):
            lines = [ln for ln in lines.strip("\n").splitlines()]
        width = max(len(ln) for ln in lines)
        arr = np.zeros((len(lines), width), dtype=bool)
        for r, ln in enumerate(lines):
            for c, ch in enumerate(ln):
                arr[r, c] = ch == "."
        return cls(arr)

    @classmethod
    def from_movingai(cls, path: str | Path) -> "Grid":
        """Charge une carte au format MovingAI (``.map``).

        Format : en-tête ``type octile / height H / width W / map`` puis H lignes.
        Franchissable pour un agent terrestre : ``.``, ``G`` et ``S`` (marécage).
        Bloqué : ``@``, ``O`` (hors carte), ``T`` (arbres), ``W`` (eau).
        """
        text = Path(path).read_text().splitlines()
        height = width = None
        i = 0
        while i < len(text):
            line = text[i].strip()
            i += 1
            if line.startswith("height"):
                height = int(line.split()[1])
            elif line.startswith("width"):
                width = int(line.split()[1])
            elif line == "map":
                break
        if height is None or width is None:
            raise ValueError(f"en-tête MovingAI invalide : {path}")
        rows = text[i:i + height]
        if len(rows) != height:
            raise ValueError(f"{path} : {len(rows)} lignes lues, {height} attendues")
        arr = np.zeros((height, width), dtype=bool)
        for r, row in enumerate(rows):
            for c, ch in enumerate(row[:width]):
                arr[r, c] = ch in ".GS"
        return cls(arr)


# ---------------------------------------------------------------- utilitaires

def connected_components(grid: Grid) -> np.ndarray:
    """Étiquette des composantes 8-connexes (respectant l'interdiction de coupe de coin).

    Renvoie un tableau d'entiers : -1 pour les obstacles, sinon l'identifiant
    de la composante.
    """
    labels = np.full(grid.passable.shape, -1, dtype=np.int32)
    current = 0
    for r, c in np.argwhere(grid.passable):
        r, c = int(r), int(c)
        if labels[r, c] != -1:
            continue
        stack = [(r, c)]
        labels[r, c] = current
        while stack:
            cr, cc = stack.pop()
            for nr, nc, _ in grid.neighbors(cr, cc):
                if labels[nr, nc] == -1:
                    labels[nr, nc] = current
                    stack.append((nr, nc))
        current += 1
    return labels


def keep_largest_component(grid: Grid) -> Grid:
    """Bloque toutes les cellules hors de la plus grande composante connexe.

    Garantit que toute paire de cellules libres est reliée, ce qui simplifie
    l'échantillonnage de requêtes pour les benchmarks.
    """
    labels = connected_components(grid)
    if labels.max() < 0:
        return grid.copy()
    counts = np.bincount(labels[labels >= 0])
    best = int(np.argmax(counts))
    return Grid(labels == best)


def path_cost(grid: Grid, path: Sequence[Cell]) -> float:
    """Coût d'un chemin ; lève ``ValueError`` si un pas est invalide."""
    total = 0.0
    for a, b in zip(path, path[1:]):
        step = grid.move_cost(tuple(a), tuple(b))
        if step is None:
            raise ValueError(f"déplacement invalide {a} -> {b}")
        total += step
    return total


def validate_path(grid: Grid, path: Sequence[Cell] | None, start: Cell, goal: Cell) -> float:
    """Vérificateur indépendant d'un chemin.

    Contrôle : extrémités correctes, cellules libres, pas élémentaires valides
    (8-connexité, pas de coupe de coin). Renvoie le coût du chemin.
    Ce vérificateur ne dépend d'aucun algorithme de recherche : il sert aux
    tests et aux benchmarks pour certifier les sorties.
    """
    if not path:
        raise ValueError("chemin vide")
    if tuple(path[0]) != tuple(start) or tuple(path[-1]) != tuple(goal):
        raise ValueError(f"extrémités incorrectes : {path[0]} -> {path[-1]}")
    for cell in path:
        if not grid.is_free(*cell):
            raise ValueError(f"cellule bloquée dans le chemin : {cell}")
    return path_cost(grid, path)

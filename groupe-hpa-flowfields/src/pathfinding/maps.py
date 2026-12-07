"""Générateurs de cartes procédurales (mondes ouverts) et chargement de cartes réelles.

Quatre familles, choisies pour stresser les algorithmes différemment :

* ``open_world`` : terrain naturel (lacs, montagnes, forêts) issu d'un bruit de
  valeur multi-octaves — le cas d'usage typique d'un jeu en monde ouvert ;
* ``cave``       : cavernes par automate cellulaire — couloirs sinueux ;
* ``random_obstacles`` : obstacles uniformes — référence simple ;
* ``rooms``      : pièces reliées par des portes — cas défavorable à HPA*
  (les entrées de clusters coïncident mal avec les portes).

Toutes les cartes sont réduites à leur plus grande composante connexe pour que
toute paire de cellules libres soit atteignable.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np

from .grid import Grid, keep_largest_component


def _value_noise(h: int, w: int, rng: np.random.Generator, octaves: int = 4,
                 base_scale: int = 32) -> np.ndarray:
    """Bruit de valeur lissé (interpolation bilinéaire d'une grille aléatoire)."""
    total = np.zeros((h, w))
    amplitude, norm = 1.0, 0.0
    scale = base_scale
    for _ in range(octaves):
        gh, gw = h // scale + 2, w // scale + 2
        coarse = rng.random((gh, gw))
        ys = np.linspace(0, gh - 1.001, h)
        xs = np.linspace(0, gw - 1.001, w)
        y0, x0 = ys.astype(int), xs.astype(int)
        fy, fx = (ys - y0)[:, None], (xs - x0)[None, :]
        # lissage « smoothstep » pour éviter les artefacts en losange
        fy, fx = fy * fy * (3 - 2 * fy), fx * fx * (3 - 2 * fx)
        a = coarse[np.ix_(y0, x0)]
        b = coarse[np.ix_(y0, x0 + 1)]
        c = coarse[np.ix_(y0 + 1, x0)]
        d = coarse[np.ix_(y0 + 1, x0 + 1)]
        layer = a * (1 - fx) * (1 - fy) + b * fx * (1 - fy) + c * (1 - fx) * fy + d * fx * fy
        total += amplitude * layer
        norm += amplitude
        amplitude *= 0.5
        scale = max(2, scale // 2)
    return total / norm


def open_world(h: int = 256, w: int = 256, seed: int = 0, water: float = 0.22,
               mountain: float = 0.13, forest_density: float = 0.25) -> Grid:
    """Monde ouvert : lacs (bruit bas), montagnes (bruit haut), forêts denses.

    ``water`` et ``mountain`` sont des **fractions de la carte** (seuils pris
    sur les quantiles du bruit), ce qui rend la proportion d'obstacles stable
    d'une graine à l'autre.
    """
    rng = np.random.default_rng(seed)
    height = _value_noise(h, w, rng, octaves=5, base_scale=max(8, min(h, w) // 4))
    moisture = _value_noise(h, w, rng, octaves=3, base_scale=max(8, min(h, w) // 8))
    lo, hi = np.quantile(height, [water, 1.0 - mountain])
    blocked = (height < lo) | (height > hi)
    # forêts : arbres épars dans les 30 % de zones les plus humides
    wet = moisture > np.quantile(moisture, 0.70)
    blocked |= wet & (rng.random((h, w)) < forest_density)
    return keep_largest_component(Grid(~blocked))


def cave(h: int = 256, w: int = 256, seed: int = 0, fill: float = 0.45, steps: int = 5) -> Grid:
    """Cavernes : automate cellulaire 4-5 (règle classique de génération de grottes)."""
    rng = np.random.default_rng(seed)
    wall = rng.random((h, w)) < fill
    for _ in range(steps):
        padded = np.pad(wall, 1, constant_values=True)
        count = sum(
            padded[1 + dr:1 + dr + h, 1 + dc:1 + dc + w]
            for dr in (-1, 0, 1) for dc in (-1, 0, 1) if (dr, dc) != (0, 0)
        )
        wall = (count >= 5) | (wall & (count >= 4))
    return keep_largest_component(Grid(~wall))


def random_obstacles(h: int = 256, w: int = 256, seed: int = 0, density: float = 0.25) -> Grid:
    """Obstacles indépendants uniformes."""
    rng = np.random.default_rng(seed)
    return keep_largest_component(Grid(rng.random((h, w)) >= density))


def rooms(h: int = 256, w: int = 256, seed: int = 0, room: int = 20, door: int = 3) -> Grid:
    """Grille de pièces carrées séparées par des murs, avec des portes aléatoires."""
    rng = np.random.default_rng(seed)
    free = np.ones((h, w), dtype=bool)
    for r in range(0, h, room):
        free[r, :] = False
    for c in range(0, w, room):
        free[:, c] = False
    # portes dans les murs horizontaux et verticaux
    for r in range(0, h, room):
        for c in range(0, w, room):
            if r > 0 and rng.random() < 0.8:  # porte dans le mur horizontal
                pos = c + 1 + rng.integers(0, max(1, room - door - 1))
                free[r, pos:pos + door] = True
            if c > 0 and rng.random() < 0.8:  # porte dans le mur vertical
                pos = r + 1 + rng.integers(0, max(1, room - door - 1))
                free[pos:pos + door, c] = True
    free[0, :] = free[-1, :] = False
    free[:, 0] = free[:, -1] = False
    return keep_largest_component(Grid(free))


GENERATORS = {
    "open_world": open_world,
    "cave": cave,
    "random": random_obstacles,
    "rooms": rooms,
}


def generate(kind: str, size: int = 256, seed: int = 0) -> Grid:
    """Raccourci : ``generate("open_world", 256, seed=1)``."""
    if kind not in GENERATORS:
        raise KeyError(f"type de carte inconnu : {kind} (choix : {sorted(GENERATORS)})")
    return GENERATORS[kind](size, size, seed=seed)


def load_movingai(path: str | Path, largest_component: bool = True) -> Grid:
    """Charge une carte MovingAI et (par défaut) garde sa plus grande composante."""
    grid = Grid.from_movingai(path)
    return keep_largest_component(grid) if largest_component else grid

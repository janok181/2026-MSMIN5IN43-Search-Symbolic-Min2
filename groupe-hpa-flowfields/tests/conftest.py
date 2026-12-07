import numpy as np
import pytest

from pathfinding import generate
from pathfinding.grid import Grid


@pytest.fixture(scope="session")
def maps():
    """Petites cartes de chaque famille (rapides, mais non triviales)."""
    return {kind: generate(kind, 64, seed=3) for kind in ("open_world", "cave", "random", "rooms")}


def sample_pairs(grid: Grid, n: int, seed: int = 0):
    rng = np.random.default_rng(seed)
    free = grid.free_cells()
    idx = rng.integers(0, len(free), size=(n, 2))
    return [(tuple(map(int, free[a])), tuple(map(int, free[b]))) for a, b in idx]

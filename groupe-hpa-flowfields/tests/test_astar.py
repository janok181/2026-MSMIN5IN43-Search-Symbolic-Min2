import pytest

from pathfinding.astar import astar, dijkstra
from pathfinding.grid import Grid, validate_path

from conftest import sample_pairs


def test_simple_detour():
    g = Grid.from_ascii([
        ".....",
        ".###.",
        ".#...",
        ".#.#.",
        ".....",
    ])
    res = astar(g, (2, 2), (0, 0))
    assert res.found
    assert validate_path(g, res.path, (2, 2), (0, 0)) == pytest.approx(res.cost)


def test_unreachable():
    g = Grid.from_ascii([".#.", ".#.", ".#."])
    res = astar(g, (0, 0), (0, 2))
    assert not res.found and res.cost == float("inf")


@pytest.mark.parametrize("kind", ["open_world", "cave", "random", "rooms"])
def test_astar_is_optimal(maps, kind):
    """A* doit trouver exactement la distance de Dijkstra (référence)."""
    g = maps[kind]
    for s, t in sample_pairs(g, 15, seed=1):
        res = astar(g, s, t)
        dist, _, _ = dijkstra(g, [s], targets=[t])
        assert res.found
        assert res.cost == pytest.approx(dist[t])
        assert validate_path(g, res.path, s, t) == pytest.approx(res.cost)


def test_weighted_astar_bound(maps):
    g = maps["cave"]
    for s, t in sample_pairs(g, 15, seed=2):
        opt = astar(g, s, t).cost
        w = astar(g, s, t, weight=1.5)
        assert opt - 1e-9 <= w.cost <= 1.5 * opt + 1e-9


def test_bounds_restrict_search():
    g = Grid.from_ascii(["....", "....", "...."])
    res = astar(g, (0, 0), (0, 3), bounds=(0, 0, 3, 2))
    assert not res.found  # le but est hors du rectangle

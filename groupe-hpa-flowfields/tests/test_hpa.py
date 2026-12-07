import pytest

from pathfinding.astar import astar
from pathfinding.grid import Grid, validate_path
from pathfinding.hpa import HPAStar, bresenham, smooth_path
from pathfinding.maps import generate

from conftest import sample_pairs


@pytest.mark.parametrize("kind", ["open_world", "cave", "random", "rooms"])
@pytest.mark.parametrize("k", [8, 16])
def test_hpa_paths_valid_and_near_optimal(maps, kind, k):
    """Chemins valides, jamais plus courts que l'optimal, surcoût borné."""
    g = maps[kind]
    hpa = HPAStar(g, cluster_size=k)
    for s, t in sample_pairs(g, 20, seed=4):
        opt = astar(g, s, t)
        res = hpa.find_path(s, t)
        assert res.found, "HPA* doit préserver la connexité"
        cost = validate_path(g, res.path, s, t)
        assert cost == pytest.approx(res.cost)
        assert cost >= opt.cost - 1e-9
        assert cost <= 1.6 * opt.cost + 2  # garde-fou large ; le surcoût réel est mesuré au notebook


def test_hpa_smoothing_never_longer(maps):
    g = maps["open_world"]
    raw = HPAStar(g, cluster_size=16)
    smooth = HPAStar(g, cluster_size=16, smooth=True)
    for s, t in sample_pairs(g, 20, seed=5):
        a, b = raw.find_path(s, t), smooth.find_path(s, t)
        assert validate_path(g, b.path, s, t) <= a.cost + 1e-9


def test_hpa_same_cluster_and_trivial():
    g = Grid.from_ascii(["." * 10] * 10)
    hpa = HPAStar(g, cluster_size=5)
    assert hpa.find_path((1, 1), (1, 1)).path == [(1, 1)]
    res = hpa.find_path((1, 1), (3, 3))
    assert res.cost == pytest.approx(astar(g, (1, 1), (3, 3)).cost)


def test_hpa_unreachable():
    g = Grid.from_ascii(["....#....", "....#....", "....#...."])
    hpa = HPAStar(g, cluster_size=3)
    assert not hpa.find_path((0, 0), (0, 8)).found


def test_hpa_path_leaving_cluster():
    """S et G dans le même cluster, mais séparés par un mur interne au cluster."""
    g = Grid.from_ascii([
        "........",
        ".######.",
        "........",
        "........",
    ])
    hpa = HPAStar(g, cluster_size=8)
    res = hpa.find_path((0, 3), (2, 3))
    assert res.found
    validate_path(g, res.path, (0, 3), (2, 3))


def _graph_signature(hpa):
    return (
        {k: sorted(v) for k, v in hpa.borders.items()},
        {u: {v: round(w, 9) for v, w in nb.items()} for u, nb in hpa.adj.items()},
    )


def test_incremental_update_matches_rebuild():
    g = generate("open_world", 64, seed=7)
    hpa = HPAStar(g, cluster_size=8)
    free = g.free_cells()
    import numpy as np
    rng = np.random.default_rng(0)
    for i in range(15):
        r, c = map(int, free[rng.integers(len(free))])
        stats = hpa.set_obstacle((r, c), blocked=bool(i % 3 != 2))
        assert stats["clusters_recomputed"] <= 5
        fresh = HPAStar(g.copy(), cluster_size=8)
        assert _graph_signature(hpa) == _graph_signature(fresh)


def test_bresenham_cost_is_octile():
    from pathfinding.grid import octile, path_cost
    g = Grid.from_ascii(["." * 20] * 20)
    for a, b in [((0, 0), (7, 3)), ((5, 19), (0, 2)), ((10, 10), (10, 0))]:
        seg = bresenham(a, b)
        assert seg[0] == a and seg[-1] == b
        assert path_cost(g, seg) == pytest.approx(octile(a, b))

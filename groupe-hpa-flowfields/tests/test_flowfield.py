import numpy as np
import pytest

from pathfinding.astar import astar, dijkstra
from pathfinding.flowfield import FlowField, simulate_agents
from pathfinding.grid import validate_path
from pathfinding.maps import generate

from conftest import sample_pairs


@pytest.mark.parametrize("kind", ["open_world", "cave", "rooms"])
def test_integration_field_is_exact(maps, kind):
    g = maps[kind]
    goal = tuple(map(int, g.free_cells()[len(g.free_cells()) // 2]))
    ff = FlowField(g, goal)
    dist, _, _ = dijkstra(g, [goal])
    for (r, c), d in dist.items():
        assert ff.dist[r, c] == pytest.approx(d)
    assert np.isinf(ff.dist[~g.passable]).all()


def test_followed_paths_are_optimal(maps):
    g = maps["cave"]
    goal = tuple(map(int, g.free_cells()[0]))
    ff = FlowField(g, goal)
    for s, _ in sample_pairs(g, 25, seed=6):
        path = ff.path_from(s)
        cost = validate_path(g, path, s, goal)
        assert cost == pytest.approx(astar(g, s, goal).cost)


def _check_consistent(ff, fresh):
    both_inf = np.isinf(ff.dist) & np.isinf(fresh.dist)
    assert np.allclose(np.where(both_inf, 0, ff.dist), np.where(both_inf, 0, fresh.dist))
    # chaque direction est un pas valide qui réalise la distance
    g = ff.grid
    for r, c in g.free_cells():
        r, c = int(r), int(c)
        nxt = ff.next_cell((r, c))
        if (r, c) == ff.goal or np.isinf(ff.dist[r, c]):
            assert nxt is None
            continue
        step = g.move_cost((r, c), nxt)
        assert step is not None
        assert ff.dist[r, c] == pytest.approx(ff.dist[nxt] + step)


@pytest.mark.parametrize("seed", [0, 1, 2])
def test_incremental_repair_matches_full_recompute(seed):
    g = generate("open_world", 48, seed=seed)
    free = g.free_cells()
    goal = tuple(map(int, free[len(free) // 3]))
    ff = FlowField(g, goal)
    rng = np.random.default_rng(seed)
    blocked = []
    for step in range(25):
        if blocked and rng.random() < 0.35:
            cell = blocked.pop(rng.integers(len(blocked)))
            ff.set_obstacle(cell, blocked=False)
        else:
            cell = tuple(map(int, free[rng.integers(len(free))]))
            if cell == goal or not g.is_free(*cell):
                continue
            ff.set_obstacle(cell, blocked=True)
            blocked.append(cell)
        _check_consistent(ff, FlowField(g.copy(), goal))


def test_cannot_block_goal(maps):
    g = maps["random"].copy()
    goal = tuple(map(int, g.free_cells()[0]))
    ff = FlowField(g, goal)
    with pytest.raises(ValueError):
        ff.set_obstacle(goal)


def test_simulate_agents_reach_goal(maps):
    g = maps["open_world"]
    goal = tuple(map(int, g.free_cells()[0]))
    ff = FlowField(g, goal)
    starts = [s for s, _ in sample_pairs(g, 30, seed=8)]
    for traj in simulate_agents(ff, starts):
        assert traj[-1] == goal

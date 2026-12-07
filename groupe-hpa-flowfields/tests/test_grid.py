import math

import pytest

from pathfinding.grid import SQRT2, Grid, connected_components, octile, path_cost, validate_path
from pathfinding.maps import GENERATORS, generate


def test_no_corner_cutting():
    g = Grid.from_ascii([".#", "#."])
    assert g.move_cost((0, 0), (1, 1)) is None
    assert list(g.neighbors(0, 0)) == []


def test_diagonal_cost_and_neighbors():
    g = Grid.from_ascii(["...", "...", "..."])
    assert g.move_cost((1, 1), (0, 0)) == pytest.approx(SQRT2)
    assert g.move_cost((1, 1), (1, 2)) == 1.0
    assert len(list(g.neighbors(1, 1))) == 8
    assert g.move_cost((0, 0), (2, 2)) is None  # pas élémentaire


def test_octile():
    assert octile((0, 0), (3, 5)) == pytest.approx(5 + 3 * (SQRT2 - 1))


def test_validate_path_rejects_bad_paths():
    g = Grid.from_ascii(["...", ".#.", "..."])
    with pytest.raises(ValueError):
        validate_path(g, [(0, 0), (1, 1), (2, 2)], (0, 0), (2, 2))  # traverse un mur
    with pytest.raises(ValueError):
        validate_path(g, [(0, 0), (0, 2)], (0, 0), (0, 2))  # saut
    with pytest.raises(ValueError):
        validate_path(g, [(0, 0), (0, 1)], (0, 0), (0, 2))  # mauvaise extrémité
    assert validate_path(g, [(0, 0), (0, 1), (0, 2)], (0, 0), (0, 2)) == 2.0


def test_movingai_parser(tmp_path):
    f = tmp_path / "m.map"
    f.write_text("type octile\nheight 2\nwidth 3\nmap\n.T@\nGSW\n")
    g = Grid.from_movingai(f)
    assert g.passable.tolist() == [[True, False, False], [True, True, False]]


@pytest.mark.parametrize("kind", sorted(GENERATORS))
def test_generated_maps_are_connected(kind):
    g = generate(kind, 48, seed=1)
    labels = connected_components(g)
    assert labels.max() == 0, "une seule composante connexe attendue"
    assert 0.2 < g.free_ratio < 0.95

"""QA/QC tests: a tiny made-up network with one known problem per check.

Each test plants a specific error and asserts the matching check finds it (and that clean
pipes are not flagged). This is how we know the checks work before trusting them on real data.
"""
import geopandas as gpd
import pandas as pd
from shapely.geometry import LineString, Point

from qaqc import CHECKS, run, strongly_connected


def network(pipe_rows, node_rows):
    """pipe_rows: (pipe_id, us, ds, (x1, y1), (x2, y2), extra dict); node_rows: (node_id, x, y, system, inside)."""
    base = dict(flow_type="DRN", pipe_type="MAIN", material="RCP", slope_pct=2.0, us_depth_ft=5.0,
                ds_depth_ft=6.0, install_year=1960, last_cctv_year=2015, diameter_in=12.0,
                owner="SPU", study_basin="PS_DB_183")
    rows, geoms = [], []
    for pid, us, ds, a, b, extra in pipe_rows:
        geom = LineString([a, b])
        rows.append({**base, "pipe_id": pid, "us_node_id": us, "ds_node_id": ds,
                     "length_ft": geom.length, **extra})
        geoms.append(geom)
    pipes = gpd.GeoDataFrame(rows, geometry=geoms, crs=2926)
    structures = gpd.GeoDataFrame(
        [{"node_id": n, "structure_id": f"S{i}", "structure_type": "MH", "system": sys_, "owner": "SPU",
          "depth_ft": 8.0, "rim_elev_ft": 200.0, "in_study_area": inside}
         for i, (n, x, y, sys_, inside) in enumerate(node_rows)],
        geometry=[Point(x, y) for _, x, y, _, _ in node_rows], crs=2926)
    return pipes, structures


# A clean chain A -> B -> C, 100 ft per pipe, plus an outlet structure outside the study area.
NODES = [("A", 0, 0, "DRN", 1), ("B", 100, 0, "DRN", 1), ("C", 200, 0, "DRN", 1), ("X", 300, 0, "DRN", 0)]
CLEAN = [("P1", "A", "B", (0, 0), (100, 0), {}), ("P2", "B", "C", (100, 0), (200, 0), {}),
         ("P3", "C", "X", (200, 0), (300, 0), {})]


def checks_found(pipes, structures):
    return set(run(pipes, structures)["check"])


def test_clean_network_has_no_errors_or_warnings():
    issues = run(*network(CLEAN, NODES))
    assert issues[issues["severity"] != "info"].empty


def flagged(extra_pipe=None, change=None, nodes=NODES):
    rows = [list(r) for r in CLEAN]
    if change:
        i, key, value = change
        rows[i][5] = {**rows[i][5], key: value}
    if extra_pipe:
        rows.append(list(extra_pipe))
    return checks_found(*network([tuple(r) for r in rows], nodes))


def test_adverse_slope():
    assert "adverse_slope" in flagged(change=(1, "slope_pct", -1.5))


def test_impossible_depths():
    assert "impossible_depth" in flagged(change=(0, "us_depth_ft", -11.6))
    assert "impossible_depth" in flagged(change=(0, "us_depth_ft", 494.5))


def test_length_mismatch():
    assert "length_mismatch" in flagged(change=(0, "length_ft", 150.0))


def test_missing_and_duplicate_pipe_ids():
    assert "missing_pipe_id" in flagged(change=(0, "pipe_id", None))
    assert "duplicate_pipe_id" in flagged(change=(1, "pipe_id", "P1"))


def test_end_id_problems():
    assert "missing_end_id" in flagged(extra_pipe=("P9", None, "B", (50, 50), (100, 0), {}))
    assert "end_id_not_found" in flagged(extra_pipe=("P9", "Q", "B", (50, 50), (100, 0), {}))
    assert "self_loop" in flagged(extra_pipe=("P9", "B", "B", (100, 0), (100, 10), {}))


def test_reversed_digitizing_versus_wrong_location():
    found = flagged(extra_pipe=("P9", "A", "C", (200, 0), (0, 0), {}))
    assert "drawn_against_flow" in found and "end_not_at_structure" not in found
    found = flagged(extra_pipe=("P9", "A", "C", (0, 0), (180, 40), {}))
    assert "end_not_at_structure" in found


def test_flow_loop():
    assert "flow_loop" in flagged(extra_pipe=("P9", "C", "A", (200, 0), (0, 0), {}))


def test_isolated_fragment_but_not_at_the_boundary():
    nodes = NODES + [("M", 0, 500, "DRN", 1), ("N", 100, 500, "DRN", 1)]
    assert "isolated_fragment" in flagged(extra_pipe=("P9", "M", "N", (0, 500), (100, 500), {}), nodes=nodes)
    assert "isolated_fragment" not in flagged()      # the chain reaches X outside, so it's not isolated


def test_cross_connections():
    nodes = NODES[:3] + [("X", 300, 0, "SEW", 0)]
    assert "drains_to_combined" in flagged(nodes=nodes)
    assert "sewer_into_storm" in flagged(change=(0, "flow_type", "CMB"))


def test_structure_checks():
    nodes = NODES + [("Z", 500, 500, "DRN", 1), ("Z", 600, 600, "DRN", 1), (None, 700, 700, "DRN", 1)]
    found = flagged(nodes=nodes)
    assert {"orphan_structure", "duplicate_node_id", "missing_node_id"} <= found


def test_phantom_connectors_are_skipped():
    found = flagged(extra_pipe=("P9", None, None, (0, 0), (5, 5), {"pipe_type": "PHAN", "material": "UNK"}))
    assert "missing_end_id" not in found and "unknown_material" not in found


def test_info_checks():
    found = flagged(change=(0, "material", "UNK"))
    assert "unknown_material" in found
    assert "never_inspected" in flagged(change=(0, "last_cctv_year", pd.NA))
    assert "unknown_install_year" in flagged(change=(0, "install_year", pd.NA))


def test_strongly_connected_finds_only_real_loops():
    group = strongly_connected([("a", "b"), ("b", "c"), ("c", "a"), ("c", "d")])
    assert group["a"] == group["b"] == group["c"] != group["d"]


def test_every_check_has_a_test():
    tested = open(__file__, encoding="utf-8").read()
    assert all(f'"{name}"' in tested for name in CHECKS)

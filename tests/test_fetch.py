"""Tests for the download helpers. They use a fake server, so they need no internet."""
from fetch import PAGE, esri_polygon, fetch_all


def fake_server(total):
    """Pretend to be an ArcGIS layer holding `total` features, served 2,000 at a time."""
    calls = []

    def post(url, resultOffset, **params):
        calls.append(resultOffset)
        n = max(0, min(PAGE, total - resultOffset))
        feats = [{"id": resultOffset + i} for i in range(n)]
        return {"features": feats, "exceededTransferLimit": resultOffset + n < total}

    return post, calls


def test_fetch_all_gets_every_page():
    post, calls = fake_server(4500)
    feats = fetch_all("layer", post_fn=post)
    assert len(feats) == 4500
    assert calls == [0, 2000, 4000]
    assert [f["id"] for f in feats] == list(range(4500))


def test_fetch_all_exact_multiple_of_page_size():
    post, calls = fake_server(4000)
    assert len(fetch_all("layer", post_fn=post)) == 4000


def test_fetch_all_empty_layer():
    post, calls = fake_server(0)
    assert fetch_all("layer", post_fn=post) == []
    assert calls == [0]


def signed_area(ring):
    """Shoelace formula: positive for counterclockwise rings, negative for clockwise."""
    return sum(x1 * y2 - x2 * y1 for (x1, y1), (x2, y2) in zip(ring, ring[1:])) / 2


def test_esri_polygon_outer_rings_run_clockwise():
    ccw = [[0, 0], [1, 0], [1, 1], [0, 1], [0, 0]]  # GeoJSON-style outer ring
    rings = esri_polygon({"type": "Polygon", "coordinates": [ccw]})["rings"]
    assert len(rings) == 1 and signed_area(rings[0]) < 0


def test_esri_polygon_keeps_holes_counterclockwise():
    outer = [[0, 0], [4, 0], [4, 4], [0, 4], [0, 0]]
    hole = [[1, 1], [1, 2], [2, 2], [2, 1], [1, 1]]
    rings = esri_polygon({"type": "Polygon", "coordinates": [outer, hole]})["rings"]
    assert signed_area(rings[0]) < 0 and signed_area(rings[1]) > 0


def test_esri_polygon_handles_multipolygons():
    sq = [[0, 0], [1, 0], [1, 1], [0, 1], [0, 0]]
    far = [[5, 5], [6, 5], [6, 6], [5, 6], [5, 5]]
    rings = esri_polygon({"type": "MultiPolygon", "coordinates": [[sq], [far]]})["rings"]
    assert len(rings) == 2 and all(signed_area(r) < 0 for r in rings)

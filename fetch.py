"""Step 4: download the pipes and structures for the study area into one GeoPackage.

Study area: four neighboring Southwest Seattle drainage basins that drain to Puget Sound
(Lincoln Park Way SW, SW Barton St, 56th Ave SW and SW Canada Dr). Together they hold about
1,270 drainage pipes, more than any single basin.

For each basin the script asks the server for every pipe and structure that crosses it, 2,000 at a
time (the server's limit per request), and merges the results. A feature that crosses two basins
comes back twice, so duplicates are dropped by OBJECTID.

Output: data/raw/sw_seattle.gpkg with layers basins, pipes, structures (WA State Plane North, feet)

Run:  python fetch.py
"""
import json
from pathlib import Path

import geopandas as gpd
import pandas as pd
import requests
from shapely.geometry import shape
from shapely.geometry.polygon import orient

AGOL = "https://services.arcgis.com/ZOyb2t4B0UYuYNYH/arcgis/rest/services"
BASINS = f"{AGOL}/SPU_DWW_Drainage_Basins_Internal/FeatureServer/0"
PIPES = f"{AGOL}/SPU_DWW_Mainlines_External/FeatureServer/11"
STRUCTURES = f"{AGOL}/SPU_DWW_Mainline_Points_External/FeatureServer/1"
STUDY_BASINS = ["PS_DB_183", "PS_DB_184", "PS_DB_178", "PS_DB_182"]
WORK_CRS = "EPSG:2926"  # NAD83(HARN) / Washington North (ftUS), the CRS Seattle stores this data in
OUT = Path("data/raw/sw_seattle.gpkg")
PAGE = 2000


def post(url, **params):
    r = requests.post(url, data=params, timeout=180)
    r.raise_for_status()
    data = r.json()
    if isinstance(data, dict) and "error" in data:
        raise RuntimeError(f"{url}: {data['error']}")
    return data


def fetch_all(layer, where="1=1", geometry=None, post_fn=post):
    """Return every matching feature as GeoJSON features, one page of 2,000 at a time."""
    params = dict(where=where, outFields="*", outSR=4326, f="geojson",
                  orderByFields="OBJECTID", resultRecordCount=PAGE)
    if geometry is not None:
        params.update(geometry=json.dumps(geometry), geometryType="esriGeometryPolygon",
                      spatialRel="esriSpatialRelIntersects", inSR=4326)
    features, offset = [], 0
    while True:
        page = post_fn(f"{layer}/query", resultOffset=offset, **params)
        batch = page.get("features", [])
        features.extend(batch)
        # The server sets exceededTransferLimit when more pages remain.
        if not batch or not page.get("exceededTransferLimit") and len(batch) < PAGE:
            return features
        offset += len(batch)


def to_gdf(features):
    gdf = gpd.GeoDataFrame.from_features(features, crs="EPSG:4326")
    return gdf.to_crs(WORK_CRS)


def esri_polygon(geom):
    """GeoJSON polygon -> Esri JSON polygon, which the query endpoint expects.

    The two formats wind rings in opposite directions: GeoJSON outer rings run counterclockwise,
    Esri outer rings run clockwise (and counterclockwise rings are holes). orient(sign=-1) flips
    each polygon to the Esri convention.
    """
    shp = shape(geom)
    polys = [shp] if shp.geom_type == "Polygon" else list(shp.geoms)
    rings = []
    for poly in polys:
        poly = orient(poly, sign=-1.0)
        rings.append([list(c) for c in poly.exterior.coords])
        rings += [[list(c) for c in hole.coords] for hole in poly.interiors]
    return {"rings": rings, "spatialReference": {"wkid": 4326}}


def main():
    names = ",".join(f"'{n}'" for n in STUDY_BASINS)
    basin_feats = fetch_all(BASINS, where=f"DBASIN_NAME IN ({names})")
    print(f"basins: {len(basin_feats)} of {len(STUDY_BASINS)}")

    pipes, structures = [], []
    for feat in basin_feats:
        poly = esri_polygon(feat["geometry"])
        name = feat["properties"]["DBASIN_NAME"]
        p = fetch_all(PIPES, geometry=poly)
        s = fetch_all(STRUCTURES, geometry=poly)
        for f in p + s:
            f["properties"]["study_basin"] = name
        pipes += p
        structures += s
        print(f"  {name}: {len(p)} pipes, {len(s)} structures")

    basins = to_gdf(basin_feats)
    pipes = to_gdf(pipes).drop_duplicates("OBJECTID")
    structures = to_gdf(structures).drop_duplicates("OBJECTID")

    OUT.parent.mkdir(parents=True, exist_ok=True)
    for layer, gdf in [("basins", basins), ("pipes", pipes), ("structures", structures)]:
        gdf.to_file(OUT, layer=layer, driver="GPKG")

    print(f"\nsaved {OUT}  (CRS {WORK_CRS})")
    print(f"  pipes: {len(pipes)} unique, {pipes.length.sum() / 5280:.1f} miles")
    print(f"  structures: {len(structures)} unique")
    print("  pipes by flow type:")
    print(pipes["MNL_PRBL_FLOW_TEXT"].fillna("(blank)").value_counts().to_string())
    print("\n  structure fields: " + ", ".join(c for c in structures.columns if c != "geometry"))


if __name__ == "__main__":
    main()

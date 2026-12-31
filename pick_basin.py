"""Step 2: choose one drainage area to work in.

Uses the server's own statistics (group-by counts), so nothing large is downloaded:
  1. how many drainage basins drain to each receiving water body (all 242, not just the first 200)
  2. any basin whose name mentions Longfellow
  3. which streams the active pipes are tagged with, and how many pipes each has

Run:  python pick_basin.py
"""
import json
import requests

AGOL = "https://services.arcgis.com/ZOyb2t4B0UYuYNYH/arcgis/rest/services"
BASINS = f"{AGOL}/SPU_DWW_Drainage_Basins_Internal/FeatureServer/0"
PIPES = f"{AGOL}/SPU_DWW_Mainlines_External/FeatureServer/11"


def query(layer, **params):
    params.setdefault("f", "json")
    r = requests.get(f"{layer}/query", params=params, timeout=120)
    r.raise_for_status()
    data = r.json()
    if "error" in data:
        raise RuntimeError(data["error"])
    return data


def group_count(layer, field, where="1=1"):
    """Ask the server to count features per value of `field`."""
    stats = [{"statisticType": "count", "onStatisticField": "OBJECTID", "outStatisticFieldName": "n"}]
    data = query(layer, where=where, groupByFieldsForStatistics=field,
                 outStatistics=json.dumps(stats), returnGeometry="false")
    rows = [(f["attributes"][field], f["attributes"]["n"]) for f in data["features"]]
    return sorted(rows, key=lambda r: -r[1])


print("1. Drainage basins per receiving water body")
for name, n in group_count(BASINS, "DBASIN_REC_WTRBDY_NAME"):
    print(f"   {n:4d}  {name}")

print("\n2. Basins that mention Longfellow")
hits = query(BASINS, where="UPPER(DBASIN_ALT_NAME) LIKE '%LONGFELLOW%' OR UPPER(DBASIN_REC_WTRBDY_NAME) LIKE '%LONGFELLOW%'",
             outFields="DBASIN_NAME,DBASIN_ALT_NAME,DBASIN_REC_WTRBDY_NAME,DBASIN_AREA_ACRES_NBR",
             returnGeometry="false")["features"]
for f in hits:
    print("   ", f["attributes"])
if not hits:
    print("    none")

print("\n3. Active pipes per stream name (top 25)")
for name, n in group_count(PIPES, "MNL_STREAM_NAME", where="MNL_STREAM_NAME IS NOT NULL")[:25]:
    print(f"   {n:6d}  {name}")

print("\n4. Active pipes by flow type")
for name, n in group_count(PIPES, "MNL_PRBL_FLOW_TEXT"):
    print(f"   {n:6d}  {name}")

"""Step 3: count the drainage pipes inside the largest drainage basins, to pick one to work in.

For each candidate basin this downloads only its outline, then asks the server how many active
drainage pipes (and all active pipes) cross it. Nothing else is downloaded.

Run:  python count_candidates.py
"""
import json
import requests

AGOL = "https://services.arcgis.com/ZOyb2t4B0UYuYNYH/arcgis/rest/services"
BASINS = f"{AGOL}/SPU_DWW_Drainage_Basins_Internal/FeatureServer/0"
PIPES = f"{AGOL}/SPU_DWW_Mainlines_External/FeatureServer/11"
# The 12 largest basins, plus Highland Park (West Seattle, next to Longfellow Creek).
CANDIDATES = ["LU_DB_001", "LW_DB_030", "DW_DB_126", "LU_DB_016", "PS_DB_183", "LU_DB_052",
              "PS_DB_178", "PS_DB_184", "PS_DB_182", "LW_DB_127", "PS_DB_045", "DW_DB_171"]


def post(layer, **params):
    """POST instead of GET, because basin outlines are too long to fit in a URL."""
    params["f"] = "json"
    r = requests.post(f"{layer}/query", data=params, timeout=180)
    r.raise_for_status()
    data = r.json()
    if "error" in data:
        raise RuntimeError(data["error"])
    return data


names = ",".join(f"'{n}'" for n in CANDIDATES)
basins = post(BASINS, where=f"DBASIN_NAME IN ({names})",
              outFields="DBASIN_NAME,DBASIN_ALT_NAME,DBASIN_REC_WTRBDY_NAME,DBASIN_AREA_ACRES_NBR",
              returnGeometry="true")
sr = basins.get("spatialReference")

print(f"{'basin':10} {'name':26} {'drains to':22} {'acres':>6} {'drainage':>9} {'all pipes':>9}")
for feat in sorted(basins["features"], key=lambda f: -f["attributes"]["DBASIN_AREA_ACRES_NBR"]):
    a = feat["attributes"]
    geom = dict(feat["geometry"], spatialReference=sr)
    common = dict(geometry=json.dumps(geom), geometryType="esriGeometryPolygon",
                  spatialRel="esriSpatialRelIntersects", returnCountOnly="true")
    drainage = post(PIPES, where="MNL_PRBL_FLOW_TEXT = 'Drainage'", **common)["count"]
    total = post(PIPES, where="1=1", **common)["count"]
    print(f"{a['DBASIN_NAME']:10} {str(a['DBASIN_ALT_NAME'])[:26]:26} {a['DBASIN_REC_WTRBDY_NAME'][:22]:22} "
          f"{a['DBASIN_AREA_ACRES_NBR']:6.0f} {drainage:9d} {total:9d}")

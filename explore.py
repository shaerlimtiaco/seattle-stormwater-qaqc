"""Step 1: look at Seattle Public Utilities' public drainage data before downloading any of it.

For each service this prints its layers, and for the layers we care about, the field names and
how many features they hold. It also lists the drainage basin names, so we can pick one basin.

Run:  python explore.py
"""
import requests

AGOL = "https://services.arcgis.com/ZOyb2t4B0UYuYNYH/arcgis/rest/services"
SERVICES = {
    "pipes (mainlines)": f"{AGOL}/SPU_DWW_Mainlines_External/FeatureServer",
    "structures (maintenance holes, end points)": f"{AGOL}/SPU_DWW_Mainline_Points_External/FeatureServer",
    "drainage basins": f"{AGOL}/SPU_DWW_Drainage_Basins_Internal/FeatureServer",
    "catch basins (city map server)": "https://gisdata.seattle.gov/server/rest/services/SPU/SPU_DWW_DSO/MapServer",
}


def get_json(url, **params):
    params["f"] = "json"
    r = requests.get(url, params=params, timeout=60)
    r.raise_for_status()
    data = r.json()
    if "error" in data:
        raise RuntimeError(f"{url}: {data['error']}")
    return data


def count(layer_url):
    return get_json(f"{layer_url}/query", where="1=1", returnCountOnly="true").get("count")


for label, url in SERVICES.items():
    print(f"\n=== {label} ===\n{url}")
    try:
        layers = get_json(url).get("layers", [])
    except Exception as exc:  # keep going so one broken service doesn't hide the others
        print(f"  could not read this service: {exc}")
        continue
    for lyr in layers:
        print(f"  layer {lyr['id']}: {lyr['name']}")

# Field names and counts for the layers we plan to use.
DETAIL = [
    ("active pipes, probable flow", f"{SERVICES['pipes (mainlines)']}/11"),
    ("drainage basins", f"{SERVICES['drainage basins']}/0"),
]
for label, layer_url in DETAIL:
    print(f"\n--- {label}: {layer_url}")
    try:
        info = get_json(layer_url)
        print(f"  features: {count(layer_url)}  |  geometry: {info.get('geometryType')}  |  "
              f"max per request: {info.get('maxRecordCount')}")
        print("  fields: " + ", ".join(f["name"] for f in info.get("fields", [])))
    except Exception as exc:
        print(f"  could not read this layer: {exc}")

# Drainage basin names, so we can choose one to work in.
print("\n--- drainage basin names")
try:
    basins = get_json(f"{SERVICES['drainage basins']}/0/query", where="1=1", outFields="*",
                      returnGeometry="false", resultRecordCount=200)
    for feat in basins.get("features", [])[:200]:
        attrs = feat["attributes"]
        name_fields = [k for k in attrs if "NAME" in k.upper() or "BASIN" in k.upper()]
        print("  " + " | ".join(f"{k}={attrs[k]}" for k in name_fields))
except Exception as exc:
    print(f"  could not list basins: {exc}")

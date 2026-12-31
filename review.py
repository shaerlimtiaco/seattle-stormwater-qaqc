"""Step 8: list every error and warning with the attributes needed to judge it.

Prints each flagged feature and writes outputs/review_log.csv, a review sheet with blank
"verdict" and "notes" columns. Filling those in (data error, real condition, or false alarm)
is the human half of QA/QC: a check only flags; a person decides.

Run:  python review.py
"""
import geopandas as gpd
import pandas as pd

GDB = "data/stormwater.gpkg"
issues = pd.read_csv("outputs/qaqc_issues.csv")
pipes = gpd.read_file(GDB, layer="pipes")
structures = gpd.read_file(GDB, layer="structures")
pd.set_option("display.width", 200, "display.max_colwidth", 60, "display.max_rows", 200)

serious = issues[issues["severity"].isin(["error", "warning"])].copy()
pipe_cols = ["pipe_id", "owner", "pipe_type", "flow_type", "us_node_id", "ds_node_id", "material",
             "diameter_in", "slope_pct", "us_depth_ft", "ds_depth_ft", "install_year", "study_basin"]
st_cols = ["node_id", "owner", "structure_id", "structure_type", "system", "depth_ft", "rim_elev_ft"]

rows = []
for kind, layer, cols in [("pipe", pipes, pipe_cols), ("structure", structures, st_cols)]:
    part = serious[serious["feature"] == kind]
    attrs = layer.loc[part["fid"], cols].reset_index(drop=True)
    centroid = layer.loc[part["fid"]].geometry.centroid.to_crs(4326).reset_index(drop=True)
    merged = pd.concat([part.reset_index(drop=True), attrs], axis=1)
    merged["lon"], merged["lat"] = centroid.x.round(6), centroid.y.round(6)
    rows.append(merged)
log = pd.concat(rows, ignore_index=True)
log["verdict"], log["notes"] = "", ""
log.to_csv("outputs/review_log.csv", index=False)

for check, group in log.groupby("check", sort=False):
    sev = group["severity"].iloc[0]
    print(f"\n=== {check} ({sev}, {len(group)}) ===")
    cols = ["fid", "detail"] + [c for c in dict.fromkeys(pipe_cols + st_cols) if c in group and group[c].notna().any()]
    print(group[cols].head(25).to_string(index=False))

print("\n=== Owner of every flagged feature ===")
print(log.pivot_table(index="check", columns="owner", values="fid", aggfunc="count", fill_value=0).to_string())
print(f"\nsaved outputs/review_log.csv ({len(log)} rows, with lat/lon to look each one up on a map)")

"""Step 5: profile the raw data before designing the geodatabase.

Profiling means measuring what is actually in each field (blanks, value ranges, categories) and
testing how the layers link together, instead of assuming. The answers decide the schema and the
QA/QC rules in the next steps.

Run:  python profile_data.py
"""
import geopandas as gpd
import pandas as pd
from shapely.geometry import Point

GPKG = "data/raw/sw_seattle.gpkg"
pipes = gpd.read_file(GPKG, layer="pipes")
structures = gpd.read_file(GPKG, layer="structures")
pd.set_option("display.width", 160)


def heading(text):
    print(f"\n=== {text} ===")


def blanks(df, cols):
    for c in cols:
        s = df[c]
        empty = s.isna() | (s.astype(str).str.strip().isin(["", "None", "nan"]))
        print(f"  {c:26} {empty.sum():5d} blank of {len(s)}")


def counts(df, col, top=12):
    print(f"\n  {col}:")
    print("    " + df[col].fillna("(blank)").value_counts().head(top).to_string().replace("\n", "\n    "))


heading("Pipes: key fields")
blanks(pipes, ["MNL_EQNUM_ID", "MNL_UPS_ENDPT_ID", "MNL_DNS_ENDPT_ID", "MNL_MATERIAL_TYPE",
               "MNL_INSTALL_DATE", "MNL_UPS_ELEV_FT_NBR", "MNL_DNS_ELEV_FT_NBR", "MNL_SLOPE_PCT_NBR",
               "MNL_WIDTH_IN_NBR", "MNL_CCTV_DATE"])
for col in ["MNL_FEATYPE_TEXT", "MNL_OWNER_NAME", "MNL_LIFECYCLE_STAT", "MNL_MATERIAL_TYPE",
            "MNL_PIPE_SHP_TEXT", "MNL_CCTV_COLLAPSE_FLAG"]:
    counts(pipes, col)

heading("Pipes: number ranges")
nums = ["MNL_LENGTH_FT_NBR", "MNL_WIDTH_IN_NBR", "MNL_SLOPE_PCT_NBR", "MNL_UPS_ELEV_FT_NBR",
        "MNL_DNS_ELEV_FT_NBR", "MNL_UPS_DEPTH_FT_NBR", "MNL_DNS_DEPTH_FT_NBR"]
print(pipes[nums].describe().T[["count", "min", "50%", "max"]].round(2).to_string())
years = pd.to_datetime(pipes["MNL_INSTALL_DATE"], unit="ms", errors="coerce").dt.year
print(f"\n  install years: {years.min():.0f} to {years.max():.0f}, median {years.median():.0f}, "
      f"{years.isna().sum()} unknown")
print(f"  mapped length vs MNL_LENGTH_FT_NBR: median difference "
      f"{(pipes.length - pipes['MNL_LENGTH_FT_NBR']).abs().median():.2f} ft")

heading("Structures: key fields")
blanks(structures, ["MNLEP_EQNUM_ID", "MNLEP_S_ENDPT_ID", "MNLEP_D_ENDPT_ID", "MNLEP_DEPTH_FT_NBR",
                    "MNLEP_CVR_ELEV_FT_NBR", "MNLEP_INSTALL_DATE"])
for col in ["MNLEP_FEATYPE_TEXT", "MNLEP_OWNER_NAME", "MNLEP_LIFECYCLE_STAT"]:
    counts(structures, col)

heading("Sample IDs (first 5 of each)")
print(pipes[["MNL_EQNUM_ID", "MNL_UPS_ENDPT_ID", "MNL_DNS_ENDPT_ID", "MNL_PRBL_FLOW_TEXT"]].head().to_string())
print(structures[["MNLEP_EQNUM_ID", "MNLEP_S_ENDPT_ID", "MNLEP_D_ENDPT_ID", "MNLEP_FEATYPE_TEXT"]].head().to_string())

heading("Do pipe end IDs match structure IDs?")
id_sets = {c: set(structures[c].dropna().astype(str).str.strip())
           for c in ["MNLEP_EQNUM_ID", "MNLEP_S_ENDPT_ID", "MNLEP_D_ENDPT_ID"]}
for end in ["MNL_UPS_ENDPT_ID", "MNL_DNS_ENDPT_ID"]:
    ids = pipes[end].dropna().astype(str).str.strip()
    print(f"  {end} ({len(ids)} non-blank):")
    for name, s in id_sets.items():
        print(f"    found in {name:18} {ids.isin(s).mean():6.1%}")

heading("How far is each pipe end from the nearest structure? (feet)")
ends = []
for geom in pipes.geometry:
    line = geom.geoms[0] if geom.geom_type == "MultiLineString" else geom
    ends += [Point(line.coords[0]), Point(line.coords[-1])]
ends = gpd.GeoSeries(ends, crs=pipes.crs)
_, dist = structures.sindex.nearest(ends, return_distance=True, return_all=False)
dist = pd.Series(dist)
print(f"  pipe ends: {len(dist)}  |  median {dist.median():.2f}  |  90th pct {dist.quantile(.9):.2f}  |  max {dist.max():.1f}")
for t in [0.1, 1, 5, 25]:
    print(f"    within {t:>4} ft: {(dist <= t).mean():6.1%}")

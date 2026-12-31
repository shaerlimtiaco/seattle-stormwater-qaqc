"""Step 6: build the stormwater geodatabase from the raw download.

1. Fetch the structures just outside the study area that pipes connect to (pipes that cross the
   boundary end at structures the first download didn't include).
2. Translate SPU's fields into the schema in schema.py: clean names, coded domains, years instead
   of timestamps, one node_id per structure.
3. Write data/stormwater.gpkg (pipes, structures and one lookup table per domain) and
   docs/data_dictionary.md.

Run:  python build_gdb.py
"""
from pathlib import Path

import geopandas as gpd
import pandas as pd

from fetch import STRUCTURES, fetch_all, to_gdf
from schema import DOMAINS, PIPE_FIELDS, SOURCE_TO_CODE, STRUCTURE_FIELDS, write_data_dictionary

RAW = "data/raw/sw_seattle.gpkg"
OUT = Path("data/stormwater.gpkg")


def text(s):
    """Strip spaces and turn empty strings into missing values."""
    s = s.astype("string").str.strip()
    return s.mask(s.isin(["", "None", "nan"]))


def node_ids(structures):
    """A structure's ID as pipes reference it: its drainage ID if it has one, else its sewer ID."""
    return text(structures["MNLEP_D_ENDPT_ID"]).fillna(text(structures["MNLEP_S_ENDPT_ID"]))


def system_of(raw):
    """DRN (drainage ID only), SEW (sewer ID only) or BOTH (a shared structure with both IDs)."""
    d, s = text(raw["MNLEP_D_ENDPT_ID"]).notna(), text(raw["MNLEP_S_ENDPT_ID"]).notna()
    return pd.Series(["BOTH" if a and b else "DRN" if a else "SEW" for a, b in zip(d, s)], index=raw.index)


def missing_end_ids(pipes, structures):
    """Pipe end IDs that no downloaded structure carries (in either ID field)."""
    known = set(text(structures["MNLEP_D_ENDPT_ID"]).dropna()) | set(text(structures["MNLEP_S_ENDPT_ID"]).dropna())
    ends = pd.concat([text(pipes["MNL_UPS_ENDPT_ID"]), text(pipes["MNL_DNS_ENDPT_ID"])]).dropna()
    return sorted(set(ends) - known)


def fetch_structures_by_id(ids, chunk=100):
    feats = []
    for i in range(0, len(ids), chunk):
        quoted = ",".join("'" + x.replace("'", "''") + "'" for x in ids[i:i + chunk])
        feats += fetch_all(STRUCTURES, where=f"MNLEP_D_ENDPT_ID IN ({quoted}) OR MNLEP_S_ENDPT_ID IN ({quoted})")
    return to_gdf(feats) if feats else None


def code(series, domain):
    """Source text -> domain code; anything not in the domain becomes UNK."""
    return text(series).map(SOURCE_TO_CODE[domain]).fillna("UNK")


def year(ms):
    return pd.to_datetime(ms, unit="ms", errors="coerce").dt.year.astype("Int64")


def build_pipes(raw):
    out = pd.DataFrame({
        "pipe_id": text(raw["MNL_EQNUM_ID"]),
        "us_node_id": text(raw["MNL_UPS_ENDPT_ID"]),
        "ds_node_id": text(raw["MNL_DNS_ENDPT_ID"]),
        "flow_type": code(raw["MNL_PRBL_FLOW_TEXT"], "flow_type"),
        "pipe_type": text(raw["MNL_FEATYPE_TEXT"]).map(SOURCE_TO_CODE["pipe_type"]),
        "material": code(raw["MNL_MATERIAL_TYPE"], "material"),
        "owner": code(raw["MNL_OWNER_NAME"], "owner"),
        "diameter_in": raw["MNL_WIDTH_IN_NBR"],
        "length_ft": raw["MNL_LENGTH_FT_NBR"],
        "slope_pct": raw["MNL_SLOPE_PCT_NBR"],
        "us_depth_ft": raw["MNL_UPS_DEPTH_FT_NBR"],
        "ds_depth_ft": raw["MNL_DNS_DEPTH_FT_NBR"],
        "install_year": year(raw["MNL_INSTALL_DATE"]),
        "last_cctv_year": year(raw["MNL_CCTV_DATE"]),
        "study_basin": raw["study_basin"],
    })
    assert list(out.columns) == list(PIPE_FIELDS)
    return gpd.GeoDataFrame(out, geometry=raw.geometry.values, crs=raw.crs)


def build_structures(raw, in_study_area):
    out = pd.DataFrame({
        "node_id": node_ids(raw),
        "alt_node_id": text(raw["MNLEP_S_ENDPT_ID"]).where(text(raw["MNLEP_D_ENDPT_ID"]).notna()),
        "structure_id": text(raw["MNLEP_EQNUM_ID"]),
        "structure_type": code(raw["MNLEP_FEATYPE_TEXT"], "structure_type"),
        "system": system_of(raw),
        "owner": code(raw["MNLEP_OWNER_NAME"], "owner"),
        "depth_ft": raw["MNLEP_DEPTH_FT_NBR"],
        "rim_elev_ft": raw["MNLEP_CVR_ELEV_FT_NBR"],
        "in_study_area": in_study_area,
    })
    assert list(out.columns) == list(STRUCTURE_FIELDS)
    return gpd.GeoDataFrame(out, geometry=raw.geometry.values, crs=raw.crs)


def main():
    pipes_raw = gpd.read_file(RAW, layer="pipes")
    st_raw = gpd.read_file(RAW, layer="structures")

    missing = missing_end_ids(pipes_raw, st_raw)
    print(f"pipe end IDs with no downloaded structure: {len(missing)}")
    extra = fetch_structures_by_id(missing) if missing else None
    parts = [build_structures(st_raw, 1)]
    if extra is not None:
        extra = extra[~extra["OBJECTID"].isin(st_raw["OBJECTID"])]
        parts.append(build_structures(extra, 0))
        print(f"  fetched {len(extra)} structures just outside the study area")
    structures = pd.concat(parts, ignore_index=True)
    pipes = build_pipes(pipes_raw)

    still = missing_end_ids(pipes_raw, pd.concat([st_raw, extra]) if extra is not None else st_raw)
    print(f"  pipe end IDs still unmatched after that: {len(still)}")

    if OUT.exists():
        OUT.unlink()
    pipes.to_file(OUT, layer="pipes", driver="GPKG")
    structures.to_file(OUT, layer="structures", driver="GPKG")
    for name, values in DOMAINS.items():
        table = pd.DataFrame({"code": list(values), "description": list(values.values())})
        gpd.GeoDataFrame(table).to_file(OUT, layer=f"domain_{name}", driver="GPKG")
    print(f"\nsaved {OUT}: {len(pipes)} pipes, {len(structures)} structures, {len(DOMAINS)} domain tables")
    print(f"wrote {write_data_dictionary()}")
    for col in ["flow_type", "material", "pipe_type"]:
        print(f"\n{col}: " + ", ".join(f"{k} {v}" for k, v in pipes[col].fillna("(blank)").value_counts().items()))
    print("\nstructures by system and study area:")
    print(structures.groupby(["system", "in_study_area"]).size().to_string())


if __name__ == "__main__":
    main()

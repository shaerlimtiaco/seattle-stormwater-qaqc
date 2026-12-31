"""The stormwater geodatabase design: tables, fields and domains (allowed values) in one place.

build_gdb.py uses this to build the GeoPackage, qaqc.py uses it to check the data, and
write_data_dictionary() turns it into docs/data_dictionary.md, so the documentation can't drift
from the code.
"""
from pathlib import Path

# Domains: the values a field is allowed to hold. Codes are short; descriptions are for people.
DOMAINS = {
    "flow_type": {"DRN": "Drainage (stormwater)", "CMB": "Combined (sewage and stormwater)",
                  "SAN": "Sanitary (sewage)", "UNK": "Unknown"},
    "material": {"RCP": "Reinforced Concrete Pipe", "VC": "Vitrified Clay", "CONC": "Concrete",
                 "DIP": "Ductile Iron Pipe", "CIP": "Cast Iron Pipe", "BRK": "Brick",
                 "AC": "Asbestos Cement", "PVC": "Polyvinyl Chloride", "CRP": "Corrugated Rigid Plastic",
                 "CMP": "Corrugated Metal Pipe", "UNK": "Unknown"},
    "pipe_type": {"MAIN": "Mainline", "STUB": "Stub", "PHAN": "Phantom connector"},
    "owner": {"SPU": "Seattle Public Utilities", "KC": "King County", "PRI": "Private", "UNK": "Unknown"},
    "structure_type": {"MH": "Maintenance Hole", "DMH": "Drop MH", "PLUG": "Plug", "TEE": "Tee",
                       "RED": "Reducer", "CBMH": "Catch Basin MH", "OMH": "Overflow MH",
                       "MISC": "Misc Structures", "FT": "Flush Tank", "MAT": "Material Change",
                       "PS": "Pump Station", "UNK": "Unknown"},
}

# Source text (from Seattle Public Utilities) -> domain code.
SOURCE_TO_CODE = {
    "flow_type": {"Drainage": "DRN", "Combined": "CMB", "Sanitary": "SAN"},
    "material": {v: k for k, v in DOMAINS["material"].items()},
    "pipe_type": {"Mainline": "MAIN", "Stub": "STUB", "PHANTOM CONNECTOR": "PHAN"},
    "owner": {v: k for k, v in DOMAINS["owner"].items()},
    "structure_type": {v: k for k, v in DOMAINS["structure_type"].items()},
}

# Field definitions: name -> (type, domain or None, description, source field)
PIPE_FIELDS = {
    "pipe_id": ("text", None, "SPU equipment number (unique ID)", "MNL_EQNUM_ID"),
    "us_node_id": ("text", None, "Structure at the upstream end", "MNL_UPS_ENDPT_ID"),
    "ds_node_id": ("text", None, "Structure at the downstream end", "MNL_DNS_ENDPT_ID"),
    "flow_type": ("text", "flow_type", "What the pipe carries (SPU probable flow)", "MNL_PRBL_FLOW_TEXT"),
    "pipe_type": ("text", "pipe_type", "Mainline, stub or phantom connector", "MNL_FEATYPE_TEXT"),
    "material": ("text", "material", "Pipe material", "MNL_MATERIAL_TYPE"),
    "owner": ("text", "owner", "Owning agency", "MNL_OWNER_NAME"),
    "diameter_in": ("real", None, "Inside width, inches", "MNL_WIDTH_IN_NBR"),
    "length_ft": ("real", None, "Recorded length, feet", "MNL_LENGTH_FT_NBR"),
    "slope_pct": ("real", None, "Recorded slope, percent (positive = downhill)", "MNL_SLOPE_PCT_NBR"),
    "us_depth_ft": ("real", None, "Depth below ground at the upstream end, feet", "MNL_UPS_DEPTH_FT_NBR"),
    "ds_depth_ft": ("real", None, "Depth below ground at the downstream end, feet", "MNL_DNS_DEPTH_FT_NBR"),
    "install_year": ("integer", None, "Year installed", "MNL_INSTALL_DATE"),
    "last_cctv_year": ("integer", None, "Year of the most recent camera (CCTV) inspection", "MNL_CCTV_DATE"),
    "study_basin": ("text", None, "SPU drainage basin the pipe crosses", "study_basin"),
}
STRUCTURE_FIELDS = {
    "node_id": ("text", None, "End point ID that pipes reference (drainage D-ID, else sewer ID)",
                "MNLEP_D_ENDPT_ID / MNLEP_S_ENDPT_ID"),
    "alt_node_id": ("text", None, "Sewer ID too, for the few structures that carry both IDs", "MNLEP_S_ENDPT_ID"),
    "structure_id": ("text", None, "SPU equipment number", "MNLEP_EQNUM_ID"),
    "structure_type": ("text", "structure_type", "Kind of structure", "MNLEP_FEATYPE_TEXT"),
    "system": ("text", None, "DRN (drainage ID only), SEW (sewer ID only) or BOTH (shared structure)", "derived"),
    "owner": ("text", "owner", "Owning agency", "MNLEP_OWNER_NAME"),
    "depth_ft": ("real", None, "Depth, feet", "MNLEP_DEPTH_FT_NBR"),
    "rim_elev_ft": ("real", None, "Cover (rim) elevation, feet", "MNLEP_CVR_ELEV_FT_NBR"),
    "in_study_area": ("integer", None, "1 if inside the four basins, 0 if fetched because a pipe ends there", "derived"),
}


def write_data_dictionary(path="docs/data_dictionary.md"):
    lines = ["# Data dictionary", "", "Generated from `schema.py`. Coordinate system: EPSG:2926 "
             "(NAD83(HARN) / Washington North, US feet).", ""]
    for table, fields in [("pipes", PIPE_FIELDS), ("structures", STRUCTURE_FIELDS)]:
        lines += [f"## {table}", "", "| Field | Type | Domain | Description | Source |", "|---|---|---|---|---|"]
        lines += [f"| {n} | {t} | {d or ''} | {desc} | `{src}` |" for n, (t, d, desc, src) in fields.items()]
        lines.append("")
    lines += ["## Domains", ""]
    for name, values in DOMAINS.items():
        lines += [f"**{name}**: " + "; ".join(f"`{c}` {v}" for c, v in values.items()), ""]
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_text("\n".join(lines), encoding="utf-8")
    return path

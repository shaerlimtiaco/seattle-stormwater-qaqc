"""Tests for the geodatabase build, on tiny made-up tables (no internet needed)."""
import geopandas as gpd
import pandas as pd
from shapely.geometry import LineString, Point

from build_gdb import build_pipes, build_structures, code, missing_end_ids, node_ids, year
from schema import DOMAINS, PIPE_FIELDS, STRUCTURE_FIELDS, write_data_dictionary


def raw_structures():
    return gpd.GeoDataFrame({
        "OBJECTID": [1, 2, 3],
        "MNLEP_EQNUM_ID": ["600067", "705232", " "],
        "MNLEP_D_ENDPT_ID": ["D075-214", None, None],
        "MNLEP_S_ENDPT_ID": [None, "075-494", None],
        "MNLEP_FEATYPE_TEXT": ["Maintenance Hole", "Plug", "Something New"],
        "MNLEP_OWNER_NAME": ["Seattle Public Utilities", "King County", None],
        "MNLEP_DEPTH_FT_NBR": [8.0, 4.0, None],
        "MNLEP_CVR_ELEV_FT_NBR": [250.0, 240.0, 230.0],
    }, geometry=[Point(0, 0), Point(1, 0), Point(2, 0)], crs=2926)


def raw_pipes():
    return gpd.GeoDataFrame({
        "MNL_EQNUM_ID": ["612500", "661492"],
        "MNL_UPS_ENDPT_ID": ["D075-214", "075-494"],
        "MNL_DNS_ENDPT_ID": ["D075-213", "075-494 "],
        "MNL_PRBL_FLOW_TEXT": ["Drainage", None],
        "MNL_FEATYPE_TEXT": ["Mainline", "PHANTOM CONNECTOR"],
        "MNL_MATERIAL_TYPE": ["Reinforced Concrete Pipe", "Mystery Material"],
        "MNL_OWNER_NAME": ["Seattle Public Utilities", None],
        "MNL_WIDTH_IN_NBR": [12.0, 8.0], "MNL_LENGTH_FT_NBR": [100.0, 50.0],
        "MNL_SLOPE_PCT_NBR": [2.0, -1.0], "MNL_UPS_DEPTH_FT_NBR": [5.0, 6.0],
        "MNL_DNS_DEPTH_FT_NBR": [6.0, 7.0],
        "MNL_INSTALL_DATE": [pd.Timestamp("1954-06-01").value // 10**6, None],
        "MNL_CCTV_DATE": [None, pd.Timestamp("2019-01-15").value // 10**6],
        "study_basin": ["PS_DB_183", "PS_DB_184"],
    }, geometry=[LineString([(0, 0), (1, 0)]), LineString([(1, 0), (2, 0)])], crs=2926)


def test_node_id_prefers_drainage_id_then_sewer_id():
    assert list(node_ids(raw_structures())) == ["D075-214", "075-494", pd.NA]


def test_missing_end_ids_ignores_spaces_and_checks_both_id_fields():
    # D075-213 is the only end no structure carries; "075-494 " matches after stripping.
    assert missing_end_ids(raw_pipes(), raw_structures()) == ["D075-213"]


def test_codes_fall_back_to_unknown():
    assert list(code(pd.Series(["Brick", "Mystery", None]), "material")) == ["BRK", "UNK", "UNK"]


def test_year_from_milliseconds():
    assert list(year(pd.Series([pd.Timestamp("1914-03-02").value // 10**6, None]))) == [1914, pd.NA]


def test_build_pipes_matches_schema():
    pipes = build_pipes(raw_pipes())
    assert list(pipes.columns[:-1]) == list(PIPE_FIELDS)
    assert pipes.loc[0, "material"] == "RCP" and pipes.loc[1, "material"] == "UNK"
    assert pipes.loc[1, "flow_type"] == "UNK" and pipes.loc[1, "pipe_type"] == "PHAN"
    assert pipes.loc[0, "install_year"] == 1954 and pipes.loc[1, "last_cctv_year"] == 2019
    assert pipes.loc[1, "ds_node_id"] == "075-494"


def test_build_structures_matches_schema():
    raw = raw_structures()
    raw.loc[0, "MNLEP_S_ENDPT_ID"] = "075-777"          # a structure with both IDs
    st = build_structures(raw, 1)
    assert st.loc[0, "node_id"] == "D075-214" and st.loc[0, "alt_node_id"] == "075-777"
    assert st["alt_node_id"].iloc[1:].isna().all()       # sewer-only structures keep it blank
    assert list(st.columns[:-1]) == list(STRUCTURE_FIELDS)
    assert list(st["system"]) == ["BOTH", "SEW", "SEW"]
    assert list(st["structure_type"]) == ["MH", "PLUG", "UNK"]
    assert st.loc[2, "structure_id"] is pd.NA


def test_every_domain_has_an_unknown_or_is_closed():
    for name, values in DOMAINS.items():
        assert name == "pipe_type" or "UNK" in values


def test_data_dictionary_lists_every_field(tmp_path):
    text = open(write_data_dictionary(tmp_path / "dd.md"), encoding="utf-8").read()
    for field in list(PIPE_FIELDS) + list(STRUCTURE_FIELDS):
        assert f"| {field} |" in text

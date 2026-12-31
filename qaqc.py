"""Step 7: QA/QC the stormwater geodatabase.

Every check returns rows for an issues table: which check, how serious, which feature, and the
detail a GIS technician needs to fix it. Severity follows a common utility convention:
  error    the data is wrong or breaks the network (fix it)
  warning  probably wrong, or right but worth an engineer's look (review it)
  info     not an error, but useful for asset management (report it)

Outputs:
  data/qaqc_issues.gpkg   one layer of flagged pipes and one of flagged structures, for mapping
  outputs/qaqc_issues.csv every issue as a table
  outputs/qaqc_summary.csv one row per check with counts

Run:  python qaqc.py
"""
from collections import defaultdict
from pathlib import Path

import geopandas as gpd
import pandas as pd
from shapely.geometry import Point

from schema import DOMAINS

GDB = "data/stormwater.gpkg"
SNAP_TOL_FT = 1.0           # a pipe end within 1 ft of its structure counts as connected
LARGE_STRUCTURES = {"PS", "OMH"}  # pump stations and overflow structures: pipes meet their walls,
LARGE_TOL_FT = 25.0               # not the center point, so ends up to 25 ft away are expected
MAX_DEPTH_FT = 60.0         # deeper than this is almost certainly a typo for this system
LENGTH_TOL_FT, LENGTH_TOL_PCT = 5.0, 0.05

CHECKS = {  # name: (severity, what it means)
    "missing_pipe_id": ("error", "SPU pipe has no equipment ID"),
    "other_agency_no_id": ("info", "King County or private pipe without an SPU ID (expected)"),
    "duplicate_pipe_id": ("error", "Two or more pipes share one ID"),
    "missing_end_id": ("error", "Pipe does not say which structure is at one end"),
    "end_id_not_found": ("error", "Pipe references a structure ID that does not exist"),
    "self_loop": ("error", "Pipe starts and ends at the same structure"),
    "end_not_at_structure": ("error", "Pipe's mapped end is not at its referenced structure"),
    "misplaced_structure": ("error", "Two or more pipes miss this structure: the point is likely in the wrong place"),
    "flow_loop": ("error", "Pipes form a loop, so water would flow in a circle"),
    "drawn_against_flow": ("warning", "Line is digitized from downstream to upstream"),
    "adverse_slope": ("warning", "Recorded slope is negative (pipe runs uphill)"),
    "force_main_uphill": ("info", "Pipe leaving a pump station runs uphill (normal for a pumped force main)"),
    "impossible_depth": ("warning", f"Depth is negative or deeper than {MAX_DEPTH_FT:.0f} ft"),
    "length_mismatch": ("warning", "Mapped length differs from recorded length"),
    "sewer_into_storm": ("warning", "Sanitary or combined pipe flows into a drainage structure"),
    "isolated_fragment": ("warning", "Small group of pipes connected to nothing else"),
    "duplicate_node_id": ("error", "Two or more structures share one ID"),
    "missing_node_id": ("warning", "Structure has no end point ID"),
    "orphan_structure": ("warning", "Structure in the study area that no pipe connects to"),
    "unknown_material": ("info", "Material is unknown"),
    "unknown_install_year": ("info", "Install year is unknown"),
    "drains_to_combined": ("info", "Drainage pipe flows into the combined sewer"),
    "never_inspected": ("info", "No CCTV (camera) inspection on record"),
}


def issue(check, kind, fid, detail=""):
    return {"check": check, "severity": CHECKS[check][0], "feature": kind, "fid": fid, "detail": detail}


def line_ends(geom):
    coords = [c for part in getattr(geom, "geoms", [geom]) for c in part.coords]
    return Point(coords[0]), Point(coords[-1])


def node_lookup(structures):
    """Structures indexed by every ID a pipe might use: node_id, plus alt_node_id for the few
    structures that carry both a drainage and a sewer ID."""
    structures = structures.assign(_fid=structures.index)
    main = structures.dropna(subset=["node_id"]).set_index("node_id")
    alt = structures.dropna(subset=["alt_node_id"]).set_index("alt_node_id") if "alt_node_id" in structures else main.iloc[0:0]
    both = pd.concat([main, alt])
    return both[~both.index.duplicated()]


def check_pipes(pipes, structures):
    out = []
    real = pipes[pipes["pipe_type"] != "PHAN"]           # phantom connectors carry no attributes
    lookup = node_lookup(structures)
    node_xy, system, kind = lookup.geometry, lookup["system"], lookup["structure_type"]
    missed = defaultdict(list)                           # structure -> pipes whose end misses it

    for fid in real.index[real["pipe_id"].isna()]:
        other = real.at[fid, "owner"] in ("KC", "PRI")
        out.append(issue("other_agency_no_id" if other else "missing_pipe_id", "pipe", fid, real.at[fid, "owner"]))
    dup = real["pipe_id"].notna() & real["pipe_id"].duplicated(keep=False)
    for fid in real.index[dup]:
        out.append(issue("duplicate_pipe_id", "pipe", fid, real.at[fid, "pipe_id"]))

    for fid, row in real.iterrows():
        us, ds = row["us_node_id"], row["ds_node_id"]
        for end, nid in [("upstream", us), ("downstream", ds)]:
            if pd.isna(nid):
                out.append(issue("missing_end_id", "pipe", fid, end))
            elif nid not in node_xy.index:
                out.append(issue("end_id_not_found", "pipe", fid, f"{end} {nid}"))
        if pd.notna(us) and us == ds:
            out.append(issue("self_loop", "pipe", fid, us))
        if pd.notna(us) and pd.notna(ds) and us in node_xy.index and ds in node_xy.index and us != ds:
            start, end = line_ends(row.geometry)
            d_us, d_ds = start.distance(node_xy[us]), end.distance(node_xy[ds])
            tol = {n: LARGE_TOL_FT if kind[n] in LARGE_STRUCTURES else SNAP_TOL_FT for n in (us, ds)}
            if d_us > tol[us] or d_ds > tol[ds]:
                if start.distance(node_xy[ds]) <= tol[ds] and end.distance(node_xy[us]) <= tol[us]:
                    out.append(issue("drawn_against_flow", "pipe", fid))
                else:
                    out.append(issue("end_not_at_structure", "pipe", fid,
                                     f"upstream off by {d_us:.1f} ft, downstream off by {d_ds:.1f} ft"))
                    for nid, d in [(us, d_us), (ds, d_ds)]:
                        if d > tol[nid]:
                            missed[nid].append(fid)
        if pd.notna(row["slope_pct"]) and row["slope_pct"] < 0:
            from_pump = pd.notna(us) and us in kind.index and kind[us] == "PS"
            out.append(issue("force_main_uphill" if from_pump else "adverse_slope", "pipe", fid,
                             f"{row['slope_pct']:.2f}%"))
        for end, depth in [("upstream", row["us_depth_ft"]), ("downstream", row["ds_depth_ft"])]:
            if pd.notna(depth) and (depth < 0 or depth > MAX_DEPTH_FT):
                out.append(issue("impossible_depth", "pipe", fid, f"{end} {depth:.1f} ft"))
        if pd.notna(row["length_ft"]):
            diff = abs(row.geometry.length - row["length_ft"])
            if diff > max(LENGTH_TOL_FT, LENGTH_TOL_PCT * row["length_ft"]):
                out.append(issue("length_mismatch", "pipe", fid,
                                 f"mapped {row.geometry.length:.0f} ft vs recorded {row['length_ft']:.0f} ft"))
        ds_system = system.get(ds) if pd.notna(ds) else None
        if row["flow_type"] in ("SAN", "CMB") and ds_system == "DRN":
            out.append(issue("sewer_into_storm", "pipe", fid, f"{row['flow_type']} into {ds}"))
        if row["flow_type"] == "DRN" and ds_system == "SEW":
            out.append(issue("drains_to_combined", "pipe", fid, ds))
        if row["material"] == "UNK":
            out.append(issue("unknown_material", "pipe", fid))
        if pd.isna(row["install_year"]):
            out.append(issue("unknown_install_year", "pipe", fid))
        if pd.isna(row["last_cctv_year"]) and row["pipe_type"] == "MAIN":
            out.append(issue("never_inspected", "pipe", fid))
    # When several pipes all miss the same structure, the structure point is the likely error:
    # moving one point fixes them all, instead of editing each pipe.
    for nid, fids in missed.items():
        if len(fids) >= 2:
            out.append(issue("misplaced_structure", "structure", int(lookup.at[nid, "_fid"]),
                             f"{nid}: missed by {len(fids)} pipes"))
    return out


def strongly_connected(edges):
    """Groups of nodes that can all reach each other along the flow direction (Kosaraju's method)."""
    graph, rgraph, nodes = defaultdict(list), defaultdict(list), set()
    for a, b in edges:
        graph[a].append(b)
        rgraph[b].append(a)
        nodes |= {a, b}
    order, seen = [], set()
    for start in nodes:                      # pass 1: order nodes by when their search finishes
        if start in seen:
            continue
        seen.add(start)
        stack = [(start, iter(graph[start]))]
        while stack:
            node, it = stack[-1]
            nxt = next((n for n in it if n not in seen), None)
            if nxt is None:
                order.append(node)
                stack.pop()
            else:
                seen.add(nxt)
                stack.append((nxt, iter(graph[nxt])))
    group, label = {}, 0
    for start in reversed(order):            # pass 2: search the reversed graph in that order
        if start in group:
            continue
        stack = [start]
        group[start] = label
        while stack:
            for n in rgraph[stack.pop()]:
                if n not in group:
                    group[n] = label
                    stack.append(n)
        label += 1
    return group


def check_network(pipes, structures, max_fragment=3):
    out = []
    real = pipes[(pipes["pipe_type"] != "PHAN") & pipes["us_node_id"].notna() & pipes["ds_node_id"].notna()]
    real = real[real["us_node_id"] != real["ds_node_id"]]

    group = strongly_connected(zip(real["us_node_id"], real["ds_node_id"]))
    size = pd.Series(group).value_counts()
    for fid, row in real.iterrows():
        g = group[row["us_node_id"]]
        if group[row["ds_node_id"]] == g and size[g] > 1:
            out.append(issue("flow_loop", "pipe", fid, f"loop of {size[g]} structures"))

    parent = {}                              # union-find: which pipes touch each other at all
    def find(x):
        parent.setdefault(x, x)
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x
    for us, ds in zip(real["us_node_id"], real["ds_node_id"]):
        parent[find(us)] = find(ds)
    comp = real["us_node_id"].map(find)
    outside = set(structures.loc[structures["in_study_area"] == 0, "node_id"].dropna())
    for c, members in real.groupby(comp):
        nodes = set(members["us_node_id"]) | set(members["ds_node_id"])
        if len(members) <= max_fragment and not nodes & outside:
            for fid in members.index:
                out.append(issue("isolated_fragment", "pipe", fid, f"group of {len(members)} pipes"))
    return out


def check_structures(pipes, structures):
    out = []
    inside = structures[structures["in_study_area"] == 1]
    referenced = set(pipes["us_node_id"].dropna()) | set(pipes["ds_node_id"].dropna())
    alt = inside["alt_node_id"] if "alt_node_id" in inside else pd.Series(pd.NA, index=inside.index)
    for fid in inside.index[inside["node_id"].isna()]:
        out.append(issue("missing_node_id", "structure", fid))
    dup = structures["node_id"].notna() & structures["node_id"].duplicated(keep=False)
    for fid in structures.index[dup]:
        out.append(issue("duplicate_node_id", "structure", fid, structures.at[fid, "node_id"]))
    used = inside["node_id"].isin(referenced) | alt.isin(referenced)
    for fid in inside.index[inside["node_id"].notna() & ~used]:
        out.append(issue("orphan_structure", "structure", fid, inside.at[fid, "node_id"]))
    return out


def run(pipes, structures):
    rows = check_pipes(pipes, structures) + check_network(pipes, structures) + check_structures(pipes, structures)
    return pd.DataFrame(rows, columns=["check", "severity", "feature", "fid", "detail"])


def summarize(issues, pipes, structures):
    rows = []
    for name, (sev, meaning) in CHECKS.items():
        hits = issues[issues["check"] == name]
        kind = "structure" if name in ("duplicate_node_id", "missing_node_id", "orphan_structure",
                                       "misplaced_structure") else "pipe"
        rows.append({"check": name, "severity": sev, "meaning": meaning, "issues": len(hits),
                     "features": hits["fid"].nunique(), "of": len(structures if kind == "structure" else pipes)})
    order = {"error": 0, "warning": 1, "info": 2}
    return pd.DataFrame(rows).sort_values(["severity", "issues"], key=lambda s: s.map(order) if s.name == "severity" else -s)


def main():
    pipes = gpd.read_file(GDB, layer="pipes")
    structures = gpd.read_file(GDB, layer="structures")
    issues = run(pipes, structures)
    summary = summarize(issues, pipes, structures)

    Path("outputs").mkdir(exist_ok=True)
    issues.to_csv("outputs/qaqc_issues.csv", index=False)
    summary.to_csv("outputs/qaqc_summary.csv", index=False)
    out = Path("data/qaqc_issues.gpkg")
    if out.exists():
        out.unlink()
    for kind, layer in [("pipe", pipes), ("structure", structures)]:
        flagged = issues[issues["feature"] == kind]
        if len(flagged):
            gdf = layer.loc[flagged["fid"]].reset_index(drop=True)
            # "fid" is reserved in GeoPackages, so the row number is saved as source_row.
            tags = flagged.rename(columns={"fid": "source_row"}).reset_index(drop=True)
            gdf = gpd.GeoDataFrame(pd.concat([tags, gdf], axis=1), crs=layer.crs)
            gdf.to_file(out, layer=f"{kind}_issues", driver="GPKG")

    pd.set_option("display.width", 160)
    print(summary[["severity", "check", "issues", "features", "of", "meaning"]].to_string(index=False))
    flagged = issues.loc[issues["severity"].isin(["error", "warning"]) & (issues["feature"] == "pipe"), "fid"].nunique()
    print(f"\npipes with at least one error or warning: {flagged} of {len(pipes)} ({flagged / len(pipes):.1%})")
    print("saved outputs/qaqc_issues.csv, outputs/qaqc_summary.csv, data/qaqc_issues.gpkg")


if __name__ == "__main__":
    main()

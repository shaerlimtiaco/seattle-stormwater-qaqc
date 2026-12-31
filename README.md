# Seattle Stormwater Asset Geodatabase and QA/QC

A stormwater asset geodatabase for four Southwest Seattle drainage basins, built from Seattle Public Utilities'
(SPU) public pipe and structure data, with automated quality checks, a human review log, and rules refined from
that review. Every check has a test.

Part of my portfolio: [shaerlimtiaco.github.io](https://shaerlimtiaco.github.io)

## Study area and data

Four neighboring drainage basins in Fauntleroy and Arbor Heights that drain to Puget Sound: Lincoln Park Way SW
(PS_DB_183), SW Barton St (PS_DB_184), 56th Ave SW (PS_DB_178) and SW Canada Dr (PS_DB_182).

| | Count |
|---|---|
| Pipes | 3,409 (125.8 miles): 1,989 combined, 1,270 drainage, 134 sanitary, 16 phantom connectors |
| Structures | 3,448 (3,333 inside the basins plus 115 just outside that boundary pipes connect to) |
| Install years | 1914 to 2026, median 1954 |

Source: SPU's public ArcGIS feature services (DWW Mainlines, Mainline End Points, Drainage Basins), downloaded
2,000 features per request. The area is a **partially separated** system: storm drains carry street runoff while
most homes still connect to combined sewers.

## Pipeline

| Step | Script | What it does |
|---|---|---|
| 1 | `explore.py` | Lists the services' layers, fields and feature counts |
| 2–3 | `pick_basin.py`, `count_candidates.py` | Uses server-side statistics to choose a study area with enough drainage pipes |
| 4 | `fetch.py` | Downloads basins, pipes and structures with paging; converts to WA State Plane North (EPSG:2926) |
| 5 | `profile_data.py` | Measures blanks, ranges and categories, and tests how pipes link to structures |
| 6 | `build_gdb.py` | Builds `data/stormwater.gpkg` from the schema in `schema.py`, with domain tables and `docs/data_dictionary.md` |
| 7 | `qaqc.py` | Runs the checks and saves an issues table, a summary and a GeoPackage of flagged features |
| 8 | `review.py` | Lists every error and warning with attributes, owner and location, in `outputs/review_log.csv` |

## Schema

Two tables, `pipes` and `structures`, with clean field names and five coded domains (flow type, material, pipe
type, owner, structure type). `schema.py` is the single source: the build, the checks and the
[data dictionary](docs/data_dictionary.md) all read from it, so the documentation can't drift from the code.

Profiling showed that **each structure can carry two IDs**: a drainage ID (`D075-060`) and a sewer ID (`075-009`).
Pipes reference whichever system they belong to, so structures store `node_id` plus `alt_node_id` for the few that
carry both. Joining on the structure's equipment number, the obvious-looking field, matches 0% of pipe ends.

## Checks

| Severity | Checks |
|---|---|
| **Error** (fix it) | missing SPU pipe ID, duplicate IDs, missing or unknown end IDs, self-loops, pipe ends not at their structure, misplaced structures, flow loops (strongly connected components) |
| **Warning** (review it) | uphill slopes, impossible depths, length mismatches, lines drawn against flow, sewer flowing into storm drains, isolated fragments, orphan or unlabeled structures |
| **Info** (report it) | unknown material or install year, never camera-inspected, drainage into the combined sewer, other agencies' pipes without SPU IDs, force mains running uphill from pump stations |

Final counts for each check are in [`outputs/qaqc_summary.csv`](outputs/qaqc_summary.csv).

## Findings

- **The network's links are complete.** After fetching the 115 structures just outside the study area, every pipe
  end references a structure that exists. Without that step, every boundary pipe would have been falsely flagged.
- **1.0% of pipes (33 of 3,409) have an error or warning** after the review-driven rules below, down from 1.8%
  (61) on the first run. No flow loops, duplicate IDs, backwards lines or length mismatches turned up.
- **What's left to fix:** 1 SPU pipe with no ID, 4 pipes missing an end ID, 3 structures that are likely misplaced
  (missed by 7 pipes between them), 12 pipe ends off their structure, 7 uphill slopes and 10 impossible depths.
- **31% of mainlines (923 of 2,998) have no camera inspection on record**, the clearest asset management finding.
- **No drainage pipes flow into the combined sewer** in these basins: storm drains run to their own outfalls.

## Review: what the flags really meant

A check only flags; a person decides. Reviewing each flag changed the results:

| Flag | What the review found | Change |
|---|---|---|
| 23 pipes with no ID | 18 belong to King County (a 1959 shoreline trunk sewer) and 4 are private. **Only 1 SPU pipe truly lacks an ID.** | Other agencies' pipes became info, not errors |
| 22 pipes not at their structure | They clustered on 6 structures. Two are **pump stations** and one an overflow structure, where pipes meet the walls, not the center point | Large structures allow ends up to 25 ft away; a new check names the misplaced structure instead of each pipe |
| 9 uphill slopes | Two are pipes **leaving those pump stations**: pumped force mains, which legitimately run uphill | Uphill pipes from pump stations became info |
| 3 references to missing structures | **A bug in my checker**: it stored only one of a structure's two IDs. The build said 0 unmatched while the checks said 3, and that contradiction exposed it | Added `alt_node_id`; regression test |
| 1 sewer pipe into a storm drain | It enters a **shared structure** carrying both IDs, not a storm drain | Shared structures get system `BOTH`; regression test |
| Impossible depths | 494.5 ft and 257.3 ft are likely elevations typed into the depth field. Negative depths on 2001 ductile iron pipes suggest above-ground ravine crossings | Kept as warnings for field verification |

## Limitations

- Pipe-bottom elevations are blank for about 90% of pipes, so flow direction is checked with the slope field, not elevations.
- The CCTV collapse flag is "N" on every pipe, so it can't inform risk.
- The catch basin service was down during this work, so catch basins aren't included yet.
- Verdicts come from attributes and geometry, not field visits.

## Run it

```
pip install -r requirements.txt
python -m pytest -q tests
python fetch.py
python build_gdb.py
python qaqc.py
python review.py
```

Downloaded data stays in `data/` (not committed). The tests use small made-up networks and need no internet.

## AI disclosure

Built with AI-assisted coding (Claude). I chose the study area, ran every step, reviewed every flag and decided
which findings became rules.

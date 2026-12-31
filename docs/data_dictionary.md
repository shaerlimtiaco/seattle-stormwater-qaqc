# Data dictionary

Generated from `schema.py`. Coordinate system: EPSG:2926 (NAD83(HARN) / Washington North, US feet).

## pipes

| Field | Type | Domain | Description | Source |
|---|---|---|---|---|
| pipe_id | text |  | SPU equipment number (unique ID) | `MNL_EQNUM_ID` |
| us_node_id | text |  | Structure at the upstream end | `MNL_UPS_ENDPT_ID` |
| ds_node_id | text |  | Structure at the downstream end | `MNL_DNS_ENDPT_ID` |
| flow_type | text | flow_type | What the pipe carries (SPU probable flow) | `MNL_PRBL_FLOW_TEXT` |
| pipe_type | text | pipe_type | Mainline, stub or phantom connector | `MNL_FEATYPE_TEXT` |
| material | text | material | Pipe material | `MNL_MATERIAL_TYPE` |
| owner | text | owner | Owning agency | `MNL_OWNER_NAME` |
| diameter_in | real |  | Inside width, inches | `MNL_WIDTH_IN_NBR` |
| length_ft | real |  | Recorded length, feet | `MNL_LENGTH_FT_NBR` |
| slope_pct | real |  | Recorded slope, percent (positive = downhill) | `MNL_SLOPE_PCT_NBR` |
| us_depth_ft | real |  | Depth below ground at the upstream end, feet | `MNL_UPS_DEPTH_FT_NBR` |
| ds_depth_ft | real |  | Depth below ground at the downstream end, feet | `MNL_DNS_DEPTH_FT_NBR` |
| install_year | integer |  | Year installed | `MNL_INSTALL_DATE` |
| last_cctv_year | integer |  | Year of the most recent camera (CCTV) inspection | `MNL_CCTV_DATE` |
| study_basin | text |  | SPU drainage basin the pipe crosses | `study_basin` |

## structures

| Field | Type | Domain | Description | Source |
|---|---|---|---|---|
| node_id | text |  | End point ID that pipes reference (drainage D-ID, else sewer ID) | `MNLEP_D_ENDPT_ID / MNLEP_S_ENDPT_ID` |
| alt_node_id | text |  | Sewer ID too, for the few structures that carry both IDs | `MNLEP_S_ENDPT_ID` |
| structure_id | text |  | SPU equipment number | `MNLEP_EQNUM_ID` |
| structure_type | text | structure_type | Kind of structure | `MNLEP_FEATYPE_TEXT` |
| system | text |  | DRN (drainage ID only), SEW (sewer ID only) or BOTH (shared structure) | `derived` |
| owner | text | owner | Owning agency | `MNLEP_OWNER_NAME` |
| depth_ft | real |  | Depth, feet | `MNLEP_DEPTH_FT_NBR` |
| rim_elev_ft | real |  | Cover (rim) elevation, feet | `MNLEP_CVR_ELEV_FT_NBR` |
| in_study_area | integer |  | 1 if inside the four basins, 0 if fetched because a pipe ends there | `derived` |

## Domains

**flow_type**: `DRN` Drainage (stormwater); `CMB` Combined (sewage and stormwater); `SAN` Sanitary (sewage); `UNK` Unknown

**material**: `RCP` Reinforced Concrete Pipe; `VC` Vitrified Clay; `CONC` Concrete; `DIP` Ductile Iron Pipe; `CIP` Cast Iron Pipe; `BRK` Brick; `AC` Asbestos Cement; `PVC` Polyvinyl Chloride; `CRP` Corrugated Rigid Plastic; `CMP` Corrugated Metal Pipe; `UNK` Unknown

**pipe_type**: `MAIN` Mainline; `STUB` Stub; `PHAN` Phantom connector

**owner**: `SPU` Seattle Public Utilities; `KC` King County; `PRI` Private; `UNK` Unknown

**structure_type**: `MH` Maintenance Hole; `DMH` Drop MH; `PLUG` Plug; `TEE` Tee; `RED` Reducer; `CBMH` Catch Basin MH; `OMH` Overflow MH; `MISC` Misc Structures; `FT` Flush Tank; `MAT` Material Change; `PS` Pump Station; `UNK` Unknown

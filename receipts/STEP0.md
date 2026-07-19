# Step 0 — Integration, Workbook Repair, and Baseline Receipt

Run date: 2026-07-19 (America/Toronto)

## Integration

Commands executed:

```text
git checkout main
git merge v3 --no-ff -m "Merge v3 territory intelligence patch"
git checkout -b v5
```

Result: merge commit `7a15391`; active branch `v5`.

## Workbook root cause and repair

The LEADS export has 20 fields. `build_workbook.mjs` declared the table as `A1:U11`, which forced a 21st synthetic table column (`Column21`) into `xl/tables/table4.xml`. The builder now declares `A1:T11`, uses 20 widths, and inspects the same exact range. The WEEK_PLAN resurfaced conditional format was also corrected from column N to its actual column M.

Post-repair XML evidence:

```text
<x:table id="4" name="LeadsTable" displayName="LeadsTable" ref="A1:T11" ...>
<x:autoFilter ref="A1:T11" />
<x:tableColumns count="20">
...
<x:tableColumn id="20" name="municipal_source_url" />
```

`workbook_validation.py` independently validates every table part, relationship, table ID/name, range width, column count, exact worksheet header, and data-row presence. `tests/test_workbook_xml.py` makes this a regression gate.

## Exact baseline gate

Command executed in one uninterrupted shell:

```text
PYTHONPATH=. .venv/bin/python tests/test_engine.py && ./demo.sh && PYTHONPATH=. .venv/bin/python tests/test_workbook_xml.py
```

Observed output:

```text
Ran 9 tests in 70.105s
OK
OUTPUT VERIFICATION PASSED
daily_shape=10x15 required_fields_blank=0
snapshot_join=10/10 duplicate_osm_ids=0
map_remote_runtime_dependencies=0 markers=11 route_polylines=1 osm_attribution=present
workbook_table_parts=5 headers_exact=true repair_required=false
Demo artifacts are in outputs/2026-07-18/
Ran 1 test in 0.007s
OK
```

## Manual Excel open

The repaired workbook was launched through macOS LaunchServices:

```text
open -a 'Microsoft Excel' '/Users/alimehdi/Documents/wherethey@/outputs/2026-07-18/daily_list.xlsx'
```

Observed: Microsoft Excel displayed the current `daily_list.xlsx` with the ROUTE, SCHEDULE, WEEK_PLAN, LEADS, and FEEDBACK sheets and no repair dialog for this workbook. A separate macOS permission prompt about ChatGPT controlling Excel was produced by an attempted AppleScript inspection; it was not a workbook-repair warning and LaunchServices did not require that permission.

# v6 Step 0 Receipt

Date: 2026-07-19. Branch base: `d415923 Build v5 Southern Ontario territory intelligence engine`.

```text
$ git checkout v5
Already on 'v5'

$ git pull --ff-only
exit=1
There is no tracking information for the current branch.

$ git checkout -b v6
Switched to a new branch 'v6'

$ for test_file in tests/test_*.py; do PYTHONPATH=. .venv/bin/python "$test_file"; done
test_engine.py: Ran 9 tests in 121.077s — OK
remaining test modules: 9 tests — OK
total: 18 tests — PASS

$ ./demo.sh
exit=0
OUTPUT VERIFICATION PASSED
daily_shape=10x15 required_fields_blank=0
snapshot_join=10/10 duplicate_osm_ids=0
map_remote_runtime_dependencies=0
workbook_table_parts=7 headers_exact=true repair_required=false
config_change_verified=true
feedback_demo_verified=true; default feedback log was not changed
```

The initial v5 tree contained regenerated 2026-07-18 demo artifacts. They were preserved, not discarded, in `stash@{0}` before branching. Running the mandated baseline demo regenerated the same artifact set; that second recoverable state was placed in a separate stash. The v6 baseline source tree was clean before the first documentation edit.

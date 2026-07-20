# v7 Step 0 Receipt

```text
$ git add -A && git commit -m "v6 checkpoint: terminal backend + shell"
[v6 eaaf9fb] v6 checkpoint: terminal backend + shell
30 files changed, 291290 insertions(+), 254755 deletions(-)

$ git checkout -b v7
Switched to a new branch 'v7'

$ for test_file in tests/test_*.py; do PYTHONPATH=. .venv/bin/python "$test_file"; done
29 tests passed
tests/test_engine.py: Ran 9 tests in 148.138s — OK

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

# Master Universe SQLite Schema

`data/master_universe.sqlite` is the append-only-by-date local history store.

- `universe_history`: one row per `run_date + osm_id`, including both expected-value and risk-adjusted scores, confidence, chosen engine, route flag, source URL, snapshot hash, and config hash.
- `run_history`: one row per run date with universe/route counts and reproducibility hashes.
- Same-date reruns replace the same primary keys; prior dates are never mutated.
- Default retention is `keep_all`. A future configured retention policy must archive before deletion and record the affected dates in a receipt.

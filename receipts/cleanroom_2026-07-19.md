# Clean-room receipt

- Temporary root: `/tmp/cre-v5-cleanroom.nfpPwG/repo`
- Copy exclusions: `.git`, `.venv`, `node_modules`, all prior outputs, v5 bulk snapshots, and the master SQLite file.
- `./setup.sh`: PASS; fresh Python 3.12 virtual environment, pinned requirements, and artifact-tool symlink verified.
- `./demo.sh`: PASS (exit 0).
- Output verification: 10 x 15 route, 10/10 snapshot join, 0 duplicate route IDs, 0 remote runtime dependencies, 7 strict workbook tables, no repair required.
- Configuration sensitivity: PASS; radius 25 km -> 0.45 km replaced all 10 candidates.
- Guarded learning: PASS; first two eligible observations made no update, third changed the future prior and score.
- Simulation disclosure: PASS; validation output explicitly labelled `SIMULATED` / not measured or backtested.

# Final acceptance receipt — 2026-07-19

## Production artifacts

- Workbook SHA-256: `4fa9f4e4cf83c2ac1eabf977607f9c6d32fb7d6e0b8d64b1a8271710e76d7a5d`
- Printable route PDF SHA-256: `e8b23a3f829cd2417104261a3c4b22d401c88b09ba46574f369e24f9b13e4003`
- Offline map SHA-256: `fa7c97f3cfe5d0a5ebd593d190e9164994b75e0de810fd3cdddd621f9de68fad`
- Run manifest SHA-256: `6be461aa53415f876f9a54885f20594ab4cadd3fbbe6529215646ed4c56c8c69`

## Final gates

- Full tests: PASS — 9 legacy engine tests + 9 v5 tests.
- Output verification: PASS — 10 x 15 route, 10/10 source join, 0 duplicate route IDs.
- Workbook: PASS — 7 exact table parts, formula scan empty, `repair_required=false`, 34,173 CANDIDATES rows.
- Workbook visual QA: PASS — all seven bounded previews inspected; missing-website and stale-version labels fixed and re-rendered.
- Excel manual open: PASS — `open -a 'Microsoft Excel' .../daily_list.xlsx`; AppleScript returned active workbook `daily_list.xlsx` and active sheet `ROUTE`; no repair interruption.
- Privacy: PASS — 34,441 output rows scanned, 0 person patterns, 0 forbidden columns.
- Attribution: PASS — row source URLs complete; OSM and Esri captions present.
- Rep routes: PASS — East 10, West 10, global overlap 0; assignment load range 0.
- Health: `HEALTHY`; required-source killed fixture exits 1 as designed.
- Same-day repeat: 0 new candidates, 0 closures.
- Performance: 31.469 seconds scoring-only versus 300-second limit.
- Clean room: fresh venv `setup.sh` and `demo.sh` exit 0.

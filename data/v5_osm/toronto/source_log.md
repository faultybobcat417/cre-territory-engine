# Source Attempt Log

This file records live-source attempts. Optional-source failures do not affect the offline demo.

## Fetch run 2026-07-19T15:33:38+00:00

- 2026-07-19T15:34:56+00:00 | PRIMARY | https://overpass-api.de/api/interpreter | Toronto | SUCCESS | 25573 parsed locations
- 2026-07-19T15:34:57+00:00 | PRIMARY | https://overpass-api.de/api/interpreter | ACCEPTED | 25573 verified rows
- 2026-07-19T15:35:08+00:00 | SUPPORTING | https://overpass-api.de/api/interpreter | Toronto roads | FAILED HTTPError: 504 Server Error: Gateway Timeout for url: https://overpass-api.de/api/interpreter
- 2026-07-19T15:36:38+00:00 | SUPPORTING | https://overpass.kumi.systems/api/interpreter | Toronto roads | FAILED ReadTimeout: HTTPSConnectionPool(host='overpass.kumi.systems', port=443): Read timed out. (read timeout=90)
- 2026-07-19T15:38:08+00:00 | SUPPORTING | https://overpass.private.coffee/api/interpreter | Toronto roads | FAILED ReadTimeout: HTTPSConnectionPool(host='overpass.private.coffee', port=443): Read timed out. (read timeout=90)
- 2026-07-19T15:38:10+00:00 | OPTIONAL | Mississauga ArcGIS open-data catalog | HTTP 200 | keyword counts {'business licence': 2, 'business license': 0, 'building permit': 11, 'vacancy': 0} | Not ingested: no stable, directly suitable location-level feed was established.
- 2026-07-19T15:38:12+00:00 | OPTIONAL | Brampton ArcGIS open-data catalog | HTTP 200 | keyword counts {'business licence': 0, 'business license': 0, 'building permit': 4, 'vacancy': 0} | Not ingested: no stable, directly suitable location-level feed was established.

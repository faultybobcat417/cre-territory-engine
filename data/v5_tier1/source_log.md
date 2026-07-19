# Source Attempt Log

This file records live-source attempts. Optional-source failures do not affect the offline demo.

## Fetch run 2026-07-19T15:19:57+00:00

- 2026-07-19T15:21:22+00:00 | PRIMARY | https://overpass-api.de/api/interpreter | Toronto | SUCCESS | 25573 parsed locations
- 2026-07-19T15:21:29+00:00 | PRIMARY | https://overpass-api.de/api/interpreter | Hamilton | FAILED HTTPError: 504 Server Error: Gateway Timeout for url: https://overpass-api.de/api/interpreter
- 2026-07-19T15:24:29+00:00 | PRIMARY | https://overpass.kumi.systems/api/interpreter | Toronto | FAILED ReadTimeout: HTTPSConnectionPool(host='overpass.kumi.systems', port=443): Read timed out. (read timeout=180)
- 2026-07-19T15:27:30+00:00 | PRIMARY | https://overpass.private.coffee/api/interpreter | Toronto | FAILED ReadTimeout: HTTPSConnectionPool(host='overpass.private.coffee', port=443): Read timed out. (read timeout=180)
- 2026-07-19T15:27:31+00:00 | OPTIONAL | Mississauga ArcGIS open-data catalog | HTTP 200 | keyword counts {'business licence': 2, 'business license': 0, 'building permit': 11, 'vacancy': 0} | Not ingested: no stable, directly suitable location-level feed was established.
- 2026-07-19T15:27:33+00:00 | OPTIONAL | Brampton ArcGIS open-data catalog | HTTP 200 | keyword counts {'business licence': 0, 'business license': 0, 'building permit': 4, 'vacancy': 0} | Not ingested: no stable, directly suitable location-level feed was established.

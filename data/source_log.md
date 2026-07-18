# Source Attempt Log

This file records live-source attempts. Optional-source failures do not affect the offline demo.

- 2026-07-18T19:26:27+00:00 | PRIMARY | https://overpass-api.de/api/interpreter | Mississauga | SUCCESS | 5794 parsed locations
- 2026-07-18T19:27:12+00:00 | PRIMARY | https://overpass-api.de/api/interpreter | Brampton | SUCCESS | 2609 parsed locations
- 2026-07-18T19:27:12+00:00 | PRIMARY | https://overpass-api.de/api/interpreter | REJECTED | 61 coordinates outside Southern Ontario bounds
- 2026-07-18T19:30:13+00:00 | PRIMARY | https://overpass.kumi.systems/api/interpreter | Mississauga | FAILED ReadTimeout: HTTPSConnectionPool(host='overpass.kumi.systems', port=443): Read timed out. (read timeout=180)
- 2026-07-18T19:32:04+00:00 | PRIMARY | https://overpass.private.coffee/api/interpreter | Mississauga | FAILED HTTPError: 504 Server Error: Gateway Timeout for url: https://overpass.private.coffee/api/interpreter
- 2026-07-18T19:32:05+00:00 | OPTIONAL | Mississauga ArcGIS open-data catalog | HTTP 200 | keyword counts {'business licence': 2, 'business license': 0, 'building permit': 11, 'vacancy': 0} | Not ingested: no stable, directly suitable location-level feed was established.
- 2026-07-18T19:32:07+00:00 | OPTIONAL | Brampton ArcGIS open-data catalog | HTTP 200 | keyword counts {'business licence': 0, 'business license': 0, 'building permit': 4, 'vacancy': 0} | Not ingested: no stable, directly suitable location-level feed was established.

## Fetch run 2026-07-18T19:32:53+00:00

- 2026-07-18T19:33:03+00:00 | PRIMARY | https://overpass-api.de/api/interpreter | Mississauga | SUCCESS | 5794 parsed locations
- 2026-07-18T19:33:12+00:00 | PRIMARY | https://overpass-api.de/api/interpreter | Brampton | SUCCESS | 0 parsed locations
- 2026-07-18T19:33:12+00:00 | PRIMARY | https://overpass-api.de/api/interpreter | ACCEPTED | 5794 verified rows
- 2026-07-18T19:33:19+00:00 | SUPPORTING | https://overpass-api.de/api/interpreter | Mississauga roads | FAILED HTTPError: 504 Server Error: Gateway Timeout for url: https://overpass-api.de/api/interpreter
- 2026-07-18T19:33:21+00:00 | SUPPORTING | https://overpass-api.de/api/interpreter | Brampton roads | SUCCESS | 0 rows
- 2026-07-18T19:33:23+00:00 | OPTIONAL | Mississauga ArcGIS open-data catalog | HTTP 200 | keyword counts {'business licence': 2, 'business license': 0, 'building permit': 11, 'vacancy': 0} | Not ingested: no stable, directly suitable location-level feed was established.
- 2026-07-18T19:33:25+00:00 | OPTIONAL | Brampton ArcGIS open-data catalog | HTTP 200 | keyword counts {'business licence': 0, 'business license': 0, 'building permit': 4, 'vacancy': 0} | Not ingested: no stable, directly suitable location-level feed was established.

## Fetch run 2026-07-18T19:34:13+00:00

- 2026-07-18T19:34:24+00:00 | PRIMARY | https://overpass-api.de/api/interpreter | Mississauga | SUCCESS | 5794 parsed locations
- 2026-07-18T19:34:44+00:00 | PRIMARY | https://overpass-api.de/api/interpreter | Brampton | SUCCESS | 2548 parsed locations
- 2026-07-18T19:34:44+00:00 | PRIMARY | https://overpass-api.de/api/interpreter | ACCEPTED | 8342 verified rows
- 2026-07-18T19:34:52+00:00 | SUPPORTING | https://overpass-api.de/api/interpreter | Mississauga roads | FAILED HTTPError: 504 Server Error: Gateway Timeout for url: https://overpass-api.de/api/interpreter
- 2026-07-18T19:36:22+00:00 | SUPPORTING | https://overpass.kumi.systems/api/interpreter | Mississauga roads | FAILED ReadTimeout: HTTPSConnectionPool(host='overpass.kumi.systems', port=443): Read timed out. (read timeout=90)
- 2026-07-18T19:37:53+00:00 | SUPPORTING | https://overpass.private.coffee/api/interpreter | Mississauga roads | FAILED ReadTimeout: HTTPSConnectionPool(host='overpass.private.coffee', port=443): Read timed out. (read timeout=90)
- 2026-07-18T19:37:56+00:00 | SUPPORTING | https://overpass-api.de/api/interpreter | Brampton roads | SUCCESS | 4522 rows
- 2026-07-18T19:37:57+00:00 | OPTIONAL | Mississauga ArcGIS open-data catalog | HTTP 200 | keyword counts {'business licence': 2, 'business license': 0, 'building permit': 11, 'vacancy': 0} | Not ingested: no stable, directly suitable location-level feed was established.
- 2026-07-18T19:37:59+00:00 | OPTIONAL | Brampton ArcGIS open-data catalog | HTTP 200 | keyword counts {'business licence': 0, 'business license': 0, 'building permit': 4, 'vacancy': 0} | Not ingested: no stable, directly suitable location-level feed was established.

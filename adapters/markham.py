"""Markham adapter declaration; OSM is the accepted open candidate source."""

from dataclasses import dataclass


@dataclass(frozen=True)
class MarkhamAdapter:
    municipality: str = "Markham"
    adapter_name: str = "markham_osm_v1"
    wikidata_id: str = "Q44016"
    source_url: str = "https://www.openstreetmap.org/copyright"


ADAPTER = MarkhamAdapter()

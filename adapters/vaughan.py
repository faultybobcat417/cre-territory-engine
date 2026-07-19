"""Vaughan adapter declaration; OSM is the accepted open candidate source."""

from dataclasses import dataclass


@dataclass(frozen=True)
class VaughanAdapter:
    municipality: str = "Vaughan"
    adapter_name: str = "vaughan_osm_v1"
    wikidata_id: str = "Q44013"
    source_url: str = "https://www.openstreetmap.org/copyright"


ADAPTER = VaughanAdapter()

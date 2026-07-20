#!/usr/bin/env python3
"""Regression contracts for the independently reported v7 defects."""

from __future__ import annotations

import threading
import tempfile
import unittest
from pathlib import Path
from urllib.request import urlopen

import pandas as pd

from engine import load_config, score_candidates
from terminal_app import create_server


class StaticService:
    def __init__(self) -> None:
        self.candidates = pd.DataFrame()
        self.config = {
            "p_close": {"stage_label": "HEURISTIC"},
            "pagination": {"default_page_size": 50},
        }


class V7DefectTests(unittest.TestCase):
    def test_d1_vendored_assets_resolve_and_map_uses_one_canvas_renderer(self) -> None:
        server = create_server(StaticService(), port=0)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        base = f"http://127.0.0.1:{server.server_address[1]}"
        try:
            with urlopen(base, timeout=3) as response:
                html = response.read().decode("utf-8")
            self.assertIn('href="/assets/leaflet.css"', html)
            self.assertIn('src="/assets/leaflet.js"', html)
            with urlopen(f"{base}/assets/leaflet.css", timeout=3) as response:
                self.assertGreater(len(response.read()), 10000)
            with urlopen(f"{base}/assets/leaflet.js", timeout=3) as response:
                leaflet = response.read().decode("utf-8")
            self.assertIn('version="1.9.3"', leaflet)
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=3)
        app_js = Path("terminal/static/app.js").read_text(encoding="utf-8")
        self.assertNotIn("renderer:L.canvas()", app_js)
        self.assertLessEqual(app_js.count("L.canvas("), 1)

    def test_d2_table_and_dossier_content_have_explicit_vertical_scroll(self) -> None:
        css = Path("terminal/static/styles.css").read_text(encoding="utf-8")
        compact = css.replace(" ", "").replace("\n", "")
        self.assertIn(".table-wrap{flex:1;min-height:0;overflow-y:auto", compact)
        self.assertIn("#dossier-content{overflow-y:auto", compact)

    def test_d3_chain_operator_cannot_win_local_disposition_engines(self) -> None:
        config = load_config("config.yaml")
        controls = config["engine_eligibility"]["chain_operator"]
        blocked = set(controls["blocked_engines"])
        rows = []
        for chain in (False, True):
            rows.append(
                {
                    "category": "retail",
                    "local_density_score": 0.5,
                    "corridor_access_score": 0.5,
                    "property_mix_imbalance": 0.5,
                    "anchor_proximity_score": 0.5,
                    "low_competitive_saturation": 0.5,
                    "recent_edit_proxy": 0.5,
                    "permit_intent_score": 0.5,
                    "market_change_score": 0.5,
                    "freshness_score": 1.0,
                    "permit_freshness_score": 0.5,
                    "start_distance_km": 2.0,
                    "source_reliability": 0.8,
                    "signal_coverage": 0.8,
                    "lease_expiry_score": 0.0,
                    "transit_access_score": 0.5,
                    "vacancy_context_score": 0.5,
                    "corporate_playbook_fit": 1.0 if chain else 0.0,
                    "chain_flag": chain,
                }
            )
        scored = score_candidates(pd.DataFrame(rows), config, {})
        self.assertIn(scored.loc[0, "recommended_engine"], blocked)
        self.assertNotIn(scored.loc[1, "recommended_engine"], blocked)
        self.assertEqual(scored.loc[1, "engine_suppression_reason"], controls["reason_label"])
        for engine in blocked:
            self.assertEqual(scored.loc[1, f"probability_{engine}"], 0.0)

    def test_d4_assumed_category_mandate_family_is_governance_capped(self) -> None:
        config = load_config("config.yaml")
        maximum = float(config["scoring_guardrails"]["max_mandate_value_weight"])
        self.assertLessEqual(maximum, 0.18)
        for engine, weights in config["engine_family_weights"].items():
            self.assertLessEqual(float(weights["mandate_value"]), maximum, engine)
            positive = sum(float(value) for family, value in weights.items() if family != "cost")
            self.assertAlmostEqual(positive, 1.0, places=10)

    def test_config_duplicate_keys_fail_loudly(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "duplicate.yaml"
            path.write_text(
                f'extends: "{Path("config.yaml").resolve()}"\n'
                'date: "2026-07-19"\n'
                'date: "2026-07-20"\n',
                encoding="utf-8",
            )
            with self.assertRaisesRegex(Exception, "duplicate key.*date"):
                load_config(path)

    def test_config_unknown_root_key_fails_loudly(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "unknown.yaml"
            path.write_text(
                f'extends: "{Path("config.yaml").resolve()}"\n'
                'maximum_travel_raduis_km: 10\n',
                encoding="utf-8",
            )
            with self.assertRaisesRegex(Exception, "unknown top-level config keys"):
                load_config(path)


if __name__ == "__main__":
    unittest.main(verbosity=2)

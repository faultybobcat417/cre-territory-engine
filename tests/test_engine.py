from __future__ import annotations

import csv
import tempfile
import unittest
from pathlib import Path

import yaml

from engine import FEEDBACK_COLUMNS, execute_engine, load_config
from feedback import append_feedback


class EngineAcceptanceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.base_config = load_config("config.yaml")
        cls.baseline = execute_engine("config.yaml", write_outputs=False)

    def write_config(self, directory: Path, config: dict) -> Path:
        path = directory / "config.yaml"
        path.write_text(yaml.safe_dump(config, sort_keys=False, allow_unicode=True), encoding="utf-8")
        return path

    def test_exact_output_and_reproducibility(self) -> None:
        second = execute_engine("config.yaml", write_outputs=False)
        self.assertEqual(self.baseline.recommendations.shape, (10, 15))
        self.assertEqual(
            self.baseline.manifest["priority_scores_route_order"],
            second.manifest["priority_scores_route_order"],
        )
        self.assertEqual(
            self.baseline.manifest["recommendation_osm_ids"],
            second.manifest["recommendation_osm_ids"],
        )

    def test_populated_exclusions_are_respected(self) -> None:
        names = self.baseline.recommendations["name"].tolist()
        with tempfile.TemporaryDirectory() as temp:
            config = dict(self.base_config)
            config["previously_visited"] = [names[0]]
            config["excluded_businesses"] = [names[1]]
            path = self.write_config(Path(temp), config)
            changed = execute_engine(path, write_outputs=False)
        changed_names = set(changed.recommendations["name"])
        self.assertNotIn(names[0], changed_names)
        self.assertNotIn(names[1], changed_names)
        self.assertNotEqual(set(names), changed_names)

    def test_radius_change_visibly_changes_list(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            config = dict(self.base_config)
            config["max_travel_radius_km"] = 5.0
            path = self.write_config(Path(temp), config)
            changed = execute_engine(path, write_outputs=False)
        self.assertNotEqual(
            set(self.baseline.recommendations["name"]), set(changed.recommendations["name"])
        )

    def test_buyer_only_configuration_uses_buyer_engine(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            config = dict(self.base_config)
            config["opportunity_types"] = ["buyer"]
            path = self.write_config(Path(temp), config)
            buyer_run = execute_engine(path, write_outputs=False)
        self.assertEqual(len(buyer_run.recommendations), 10)
        self.assertEqual(set(buyer_run.recommendations["most-likely opportunity type"]), {"Buyer"})

    def test_third_guarded_feedback_entry_changes_future_prior(self) -> None:
        target = self.baseline.internal_recommendations.iloc[1]
        with tempfile.TemporaryDirectory() as temp:
            temp_path = Path(temp)
            config = dict(self.base_config)
            feedback_path = temp_path / "feedback.csv"
            update_path = temp_path / "updates.jsonl"
            with feedback_path.open("w", newline="", encoding="utf-8") as handle:
                csv.DictWriter(handle, fieldnames=FEEDBACK_COLUMNS).writeheader()
            config["feedback_path"] = str(feedback_path)
            config["update_log_path"] = str(update_path)
            config["feedback_learning"] = dict(config["feedback_learning"])
            config["feedback_learning"]["visited_cooldown_days"] = 0
            config["feedback_learning"]["accepted_evidence_status"] = [
                "FIELD_OBSERVED",
                "SIMULATED_DEMO",
            ]
            config_path = self.write_config(temp_path, config)
            update = None
            for number in range(1, 4):
                record = {column: "" for column in FEEDBACK_COLUMNS}
                record.update(
                    {
                        "recorded_at": f"2026-01-0{number}T12:00:00+00:00",
                        "run_date": str(config["date"]),
                        "representative": str(config["representative"]),
                        "osm_id": str(target["osm_id"]),
                        "business_name": str(target["name"]),
                        "category": str(target["category"]),
                        "recommended_engine": str(target["recommended_engine"]),
                        "visited": "true",
                        "decision_maker_reached": "true",
                        "conversation_completed": "true",
                        "interest_level": "high",
                        "opportunity_type_discovered": str(target["recommended_engine"]),
                        "follow_up_required": "true",
                        "appointment_booked": "true",
                        "lead_created": "true",
                        "incorrect_recommendation": "false",
                        "notes": "Guardrail acceptance test",
                        "evidence_status": "SIMULATED_DEMO",
                    }
                )
                update = append_feedback(config, record)
            future = execute_engine(config_path, write_outputs=False)
        self.assertIsNotNone(update)
        self.assertTrue(update["prior_changed"])
        key = f"{target['category']}|{target['recommended_engine']}"
        self.assertIn(key, future.manifest["feedback_adjustments_applied"])
        self.assertNotEqual(update["old_prior"], update["new_prior"])


if __name__ == "__main__":
    unittest.main(verbosity=2)

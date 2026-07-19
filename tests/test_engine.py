from __future__ import annotations

import csv
import tempfile
import unittest
from pathlib import Path

import numpy as np
import pandas as pd
import yaml

from engine import FEEDBACK_COLUMNS, execute_engine, feedback_prior_adjustments, load_config, normalize_address_key, read_feedback, score_candidates
from feedback import append_feedback
from market_change import detect_market_changes
from operations import build_week_plan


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
        self.assertGreaterEqual(len(self.baseline.manifest["eligible_engine_winner_counts"]), 3)
        addresses = self.baseline.recommendations.apply(
            lambda row: normalize_address_key(row["full address"], row["municipality"]), axis=1
        )
        self.assertLessEqual(
            int(addresses.value_counts().max()),
            int(self.base_config["selection_constraints"]["max_per_address"]),
        )
        self.assertLessEqual(
            int(self.baseline.recommendations["category"].value_counts().max()),
            int(self.base_config["selection_constraints"]["max_per_category"]),
        )

    def test_missed_visit_resurfaces_in_week_plan(self) -> None:
        target = self.baseline.internal_recommendations.iloc[0]
        copies = []
        for copy_number in range(5):
            copy = self.baseline.internal_recommendations.copy()
            if copy_number:
                copy["osm_id"] = copy["osm_id"].astype(str) + f"/test-copy-{copy_number}"
                copy["full_address"] = copy["full_address"].astype(str) + f", test {copy_number}"
            copies.append(copy)
        planning_pool = pd.concat(copies, ignore_index=True)
        feedback = pd.DataFrame([{column: "" for column in FEEDBACK_COLUMNS}])
        feedback.loc[0, "osm_id"] = str(target["osm_id"])
        feedback.loc[0, "outcome"] = "not_home"
        feedback.loc[0, "visited"] = "true"
        feedback.loc[0, "quarantined"] = "false"
        feedback.loc[0, "follow_up_due"] = str(self.base_config["date"])
        plan = build_week_plan(planning_pool, self.base_config, feedback)
        row = plan[plan["osm_id"].astype(str).eq(str(target["osm_id"]))]
        self.assertEqual(len(row), 1)
        self.assertTrue(bool(row.iloc[0]["resurfaced"]))
        for _, group in plan.groupby("plan_date"):
            addresses = group.apply(
                lambda row: normalize_address_key(row["full_address"], row["municipality"]), axis=1
            )
            self.assertLessEqual(
                int(addresses.value_counts().max()),
                int(self.base_config["selection_constraints"]["max_per_address"]),
            )
            self.assertLessEqual(
                int(group["category"].value_counts().max()),
                int(self.base_config["selection_constraints"]["max_per_category"]),
            )

    def test_synthetic_varied_signals_allow_at_least_three_engines_to_win(self) -> None:
        categories = list(self.base_config["category_priors"])
        count = len(categories)
        varied = np.linspace(0.15, 0.90, count)
        synthetic = pd.DataFrame(
            {
                "category": categories,
                "local_density_score": varied,
                "corridor_access_score": varied[::-1],
                "property_mix_imbalance": np.roll(varied, 1),
                "anchor_proximity_score": np.roll(varied, 2),
                "low_competitive_saturation": np.roll(varied, 3),
                "recent_edit_proxy": np.roll(varied, 4),
                "permit_intent_score": np.roll(varied, 5),
                "market_change_score": np.roll(varied, 6),
                "freshness_score": np.ones(count),
                "permit_freshness_score": varied,
                "start_distance_km": np.linspace(1.0, 7.0, count),
                "source_reliability": np.full(count, 0.8),
                "signal_coverage": np.full(count, 0.8),
            }
        )
        scored = score_candidates(synthetic, self.base_config, {})
        self.assertGreaterEqual(scored["recommended_engine"].nunique(), 3)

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
            config["max_travel_radius_km"] = 0.45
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
                        "appointment_booked": "false",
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

    def test_anomalous_feedback_is_quarantined_and_cannot_learn(self) -> None:
        target = self.baseline.internal_recommendations.iloc[0]
        with tempfile.TemporaryDirectory() as temp:
            temp_path = Path(temp)
            config = dict(self.base_config)
            feedback_path = temp_path / "feedback.csv"
            update_path = temp_path / "updates.jsonl"
            with feedback_path.open("w", newline="", encoding="utf-8") as handle:
                csv.DictWriter(handle, fieldnames=FEEDBACK_COLUMNS).writeheader()
            config["feedback_path"] = str(feedback_path)
            config["update_log_path"] = str(update_path)
            record = {column: "" for column in FEEDBACK_COLUMNS}
            record.update(
                {
                    "recorded_at": "2099-01-01T12:00:00+00:00",
                    "run_date": str(config["date"]),
                    "representative": str(config["representative"]),
                    "osm_id": str(target["osm_id"]),
                    "business_name": str(target["name"]),
                    "category": str(target["category"]),
                    "recommended_engine": str(target["recommended_engine"]),
                    "visited": "true",
                    "decision_maker_reached": "true",
                    "conversation_completed": "true",
                    "follow_up_required": "true",
                    "appointment_booked": "true",
                    "lead_created": "true",
                    "incorrect_recommendation": "false",
                    "interest_level": "high",
                    "evidence_status": "FIELD_OBSERVED",
                }
            )
            update = append_feedback(config, record)
            adjustments = feedback_prior_adjustments(config, read_feedback(feedback_path))
        self.assertEqual(update["quarantined"], "true")
        self.assertEqual(update["manager_review"], "required")
        self.assertIn("future_recorded_at", update["anomaly_reason"])
        self.assertIn("all_true_outcome_pattern", update["anomaly_reason"])
        self.assertEqual(adjustments, {})

    def test_synthetic_snapshot_and_permit_changes_fire_without_mutation(self) -> None:
        current = pd.read_csv(self.base_config["snapshot_path"]).head(8).copy()
        previous = current.copy(deep=True)
        current = current.iloc[3:].copy()
        current.loc[current.index[0], "category"] = "synthetic_changed_category"
        municipal = pd.DataFrame(
            [
                {
                    "municipal_id": f"synthetic-{number}",
                    "municipality": "Mississauga",
                    "record_type": "building_permit",
                    "event_date": f"2026-07-{10 + number:02d}",
                    "lat": 43.60,
                    "lon": -79.65,
                    "source_url": "https://example.invalid/synthetic-test-only",
                }
                for number in range(4)
            ]
        )
        current_before = current.copy(deep=True)
        previous_before = previous.copy(deep=True)
        changes, _ = detect_market_changes(current, previous, municipal, self.base_config)
        self.assertTrue({"removed_location", "category_shift", "permit_spike"}.issubset(set(changes["change_type"])))
        pd.testing.assert_frame_equal(current, current_before)
        pd.testing.assert_frame_equal(previous, previous_before)


if __name__ == "__main__":
    unittest.main(verbosity=2)

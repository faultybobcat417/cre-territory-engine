#!/usr/bin/env python3
"""Compare the engine with four baselines under an explicitly simulated outcome model."""

from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np
import pandas as pd

from engine import (
    apply_post_score_filters,
    apply_pre_score_filters,
    feedback_prior_adjustments,
    load_and_engineer,
    load_config,
    optimize_route,
    read_feedback,
    score_candidates,
    select_daily_territory,
)


def select_strategies(scored: pd.DataFrame, config: dict) -> dict[str, pd.DataFrame]:
    n = int(config["number_of_recommendations"])
    rng = np.random.default_rng(int(config["validation_simulation"]["random_seed"]))
    engine_selected, _ = select_daily_territory(scored, config)
    fixed = config["validation_simulation"]
    fixed_score = (
        float(fixed["fixed_rule_density_weight"]) * scored["local_density_score"]
        + float(fixed["fixed_rule_access_weight"]) * scored["corridor_access_score"]
        + float(fixed["fixed_rule_value_weight"]) * scored["mandate_value_index"]
        - float(fixed["fixed_rule_travel_penalty"]) * scored["start_distance_km"]
    )
    fixed_frame = scored.assign(_fixed_rule_score=fixed_score)
    random_indexes = rng.choice(scored.index.to_numpy(), size=n, replace=False)
    return {
        "engine": engine_selected.copy(),
        "random": scored.loc[random_indexes].copy(),
        "nearest_business": scored.sort_values(["start_distance_km", "osm_id"], kind="mergesort").head(n).copy(),
        "business_density": scored.nlargest(n, ["local_density_score", "priority_score"]).copy(),
        "fixed_rule": fixed_frame.nlargest(n, ["_fixed_rule_score", "priority_score"]).copy(),
    }


def simulated_metrics(frame: pd.DataFrame, config: dict) -> dict[str, float]:
    sim = config["validation_simulation"]
    p_dm = np.clip(
        float(sim["decision_maker_intercept"])
        + float(sim["decision_maker_reach_multiplier"]) * frame["p_reach"].to_numpy(),
        0.0,
        1.0,
    )
    p_conversation = p_dm * float(sim["conversation_given_reach"])
    p_lead_given_conversation = np.clip(
        float(sim["lead_given_conversation_intercept"])
        + float(sim["lead_need_multiplier"]) * frame["p_need"].to_numpy(),
        0.0,
        1.0,
    )
    p_lead = p_conversation * p_lead_given_conversation
    _, route = optimize_route(frame.reset_index(drop=True), config)
    pipeline = float(
        np.sum(
            p_lead
            * frame["mandate_value_index"].to_numpy()
            * float(sim["pipeline_value_scale_cad"])
        )
    )
    return {
        "expected_decision_makers_reached": float(np.sum(p_dm)),
        "expected_qualified_conversations": float(np.sum(p_conversation)),
        "expected_leads": float(np.sum(p_lead)),
        "expected_pipeline_value_cad": pipeline,
        "estimated_driving_km": float(route["estimated_driving_km"]),
        "false_positive_rate": float(1.0 - np.mean(p_lead)),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", default="config.yaml")
    args = parser.parse_args()
    config = load_config(args.config)
    candidates, _ = load_and_engineer(config)
    feedback = read_feedback(config["feedback_path"])
    filtered, counts = apply_pre_score_filters(candidates, config, feedback)
    scored = score_candidates(filtered, config, feedback_prior_adjustments(config, feedback))
    scored, _ = apply_post_score_filters(scored, config, counts)
    strategies = select_strategies(scored, config)
    records = []
    for strategy, selected in strategies.items():
        records.append({"strategy": strategy, "evidence_status": "SIMULATED", **simulated_metrics(selected, config)})
    results = pd.DataFrame(records)
    engine_leads = float(results.loc[results["strategy"] == "engine", "expected_leads"].iloc[0])
    results["engine_lead_lift_vs_strategy_pct"] = np.where(
        results["strategy"].eq("engine"),
        0.0,
        (engine_leads / results["expected_leads"] - 1.0) * 100.0,
    )
    numeric_columns = results.select_dtypes(include=["number"]).columns
    results[numeric_columns] = results[numeric_columns].round(3)
    output_dir = Path("outputs") / str(config["date"])
    output_dir.mkdir(parents=True, exist_ok=True)
    output_path = output_dir / "validation_results.csv"
    results.to_csv(output_path, index=False, lineterminator="\n")
    print("ALL OUTCOMES BELOW ARE SIMULATED — NOT MEASURED OR BACKTESTED")
    print(results.to_string(index=False))
    print(f"validation_results={output_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

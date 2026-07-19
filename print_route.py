#!/usr/bin/env python3
"""Create a polished printable one-page route brief."""

from __future__ import annotations

import argparse
from pathlib import Path

import pandas as pd
from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle


def load_brief_config(path: str | Path) -> dict:
    """Read the few scalar fields needed here without importing the geo stack."""
    config_path = Path(path)
    lines = config_path.read_text(encoding="utf-8").splitlines()
    values: dict = {}
    extends = next((line.split(":", 1)[1].strip().strip("\"'") for line in lines if line.startswith("extends:")), "")
    if extends:
        values.update(load_brief_config(config_path.parent / extends))
    for key in ("date", "representative"):
        prefix = f"{key}:"
        match = next((line for line in lines if line.startswith(prefix)), None)
        if match:
            values[key] = match.split(":", 1)[1].strip().strip("\"'")
    for index, line in enumerate(lines):
        if line == "start_location:":
            for child in lines[index + 1 :]:
                if child and not child.startswith(" "):
                    break
                if child.startswith("  name:"):
                    values["start_location"] = {"name": child.split(":", 1)[1].strip().strip("\"'")}
                    break
    required = {"date", "representative", "start_location"}
    missing = sorted(required.difference(values))
    if missing:
        raise ValueError(f"brief config is missing {missing}")
    return values


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", default="config.yaml")
    parser.add_argument("--output", type=Path, default=Path("output/pdf/daily_route_one_pager.pdf"))
    args = parser.parse_args()
    config = load_brief_config(args.config)
    output_dir = Path("outputs") / str(config["date"])
    route = pd.read_csv(output_dir / "daily_list.csv")
    schedule = pd.read_csv(output_dir / "day_schedule.csv")
    merged = route.merge(schedule[["route_position", "arrival_local"]], left_on="route position", right_on="route_position", validate="one_to_one")
    args.output.parent.mkdir(parents=True, exist_ok=True)
    unicode_font_path = Path("/System/Library/Fonts/Supplemental/Arial Unicode.ttf")
    body_font = "Helvetica"
    if unicode_font_path.exists():
        pdfmetrics.registerFont(TTFont("ArialUnicodeV5", str(unicode_font_path)))
        pdfmetrics.registerFontFamily(
            "ArialUnicodeV5",
            normal="ArialUnicodeV5",
            bold="ArialUnicodeV5",
            italic="ArialUnicodeV5",
            boldItalic="ArialUnicodeV5",
        )
        body_font = "ArialUnicodeV5"
    styles = getSampleStyleSheet()
    title = ParagraphStyle("TitleV5", parent=styles["Title"], fontName="Helvetica-Bold", fontSize=17, textColor=colors.HexColor("#0F2942"), leading=20, spaceAfter=4)
    small = ParagraphStyle("SmallV5", parent=styles["BodyText"], fontName=body_font, fontSize=6.6, leading=7.9, textColor=colors.HexColor("#172033"), alignment=TA_LEFT)
    label = ParagraphStyle("LabelV5", parent=small, fontName=body_font, textColor=colors.white, alignment=TA_LEFT)
    doc = SimpleDocTemplate(str(args.output), pagesize=letter, leftMargin=0.38 * inch, rightMargin=0.38 * inch, topMargin=0.34 * inch, bottomMargin=0.34 * inch)
    story = [
        Paragraph(f"{config['representative']} - CRE Field Route", title),
        Paragraph(f"{config['date']} | Start: {config['start_location']['name']} | 10 evidence-ranked business visits", ParagraphStyle("Sub", parent=small, fontSize=8, leading=10, textColor=colors.HexColor("#475569"))),
        Spacer(1, 0.10 * inch),
    ]
    data = [[Paragraph(value, label) for value in ("# / time", "Business / address", "Opportunity", "Specific opening")]]
    for _, row in merged.sort_values("route position").iterrows():
        arrival = str(row["arrival_local"]).split("T")[-1]
        data.append(
            [
                Paragraph(f"<b>{int(row['route position'])}</b><br/>{arrival}", small),
                Paragraph(f"<b>{row['name']}</b><br/>{row['full address']}", small),
                Paragraph(f"{row['most-likely opportunity type']}<br/>Score {float(row['priority score']):.2f}", small),
                Paragraph(str(row["conversation angle"]), small),
            ]
        )
    table = Table(data, colWidths=[0.58 * inch, 2.18 * inch, 1.20 * inch, 3.34 * inch], repeatRows=1)
    table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0F2942")),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("GRID", (0, 0), (-1, -1), 0.35, colors.HexColor("#CBD5E1")),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F8FAFC")]),
                ("TOPPADDING", (0, 1), (-1, -1), 4),
                ("BOTTOMPADDING", (0, 1), (-1, -1), 4),
                ("LEFTPADDING", (0, 0), (-1, -1), 4),
                ("RIGHTPADDING", (0, 0), (-1, -1), 4),
            ]
        )
    )
    story.extend(
        [
            table,
            Spacer(1, 0.08 * inch),
            Paragraph(
                "Use: verify the business and decision-maker on site; capture outcome, follow-up date, and lease expiry only when field-observed. Scores are inferred priorities, not transaction predictions. Data attribution: OpenStreetMap contributors (ODbL) and cited municipal open-data sources.",
                ParagraphStyle("FooterV5", parent=small, fontSize=6.3, leading=7.4, textColor=colors.HexColor("#475569")),
            ),
        ]
    )
    doc.build(story)
    print(f"route_one_pager={args.output} bytes={args.output.stat().st_size}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

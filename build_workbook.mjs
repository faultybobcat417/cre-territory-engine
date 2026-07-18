#!/usr/bin/env node
import fs from "node:fs/promises";
import path from "node:path";
import { SpreadsheetFile, Workbook } from "@oai/artifact-tool";

const [csvPath, outputPath, verifyDir = ""] = process.argv.slice(2);
if (!csvPath || !outputPath) {
  throw new Error("usage: build_workbook.mjs <daily_list.csv> <daily_list.xlsx> [verification-directory]");
}

const csvText = await fs.readFile(csvPath, "utf8");
const workbook = await Workbook.fromCSV(csvText, { sheetName: "ROUTE" });
const route = workbook.worksheets.getItem("ROUTE");
const feedback = workbook.worksheets.add("FEEDBACK");
route.getRange("F2:F11").values = route.getRange("F2:F11").values.map(([value]) => [Number(value)]);
route.getRange("O2:O11").values = route.getRange("O2:O11").values.map(([value]) => [Number(value)]);

route.showGridLines = false;
route.freezePanes.freezeRows(1);
route.getRange("A1:O11").format = {
  font: { name: "Aptos", size: 10, color: "#172033" },
  verticalAlignment: "top",
};
route.getRange("A1:O1").format = {
  fill: "#0F2942",
  font: { name: "Aptos Display", size: 10, bold: true, color: "#FFFFFF" },
  horizontalAlignment: "center",
  verticalAlignment: "center",
  wrapText: true,
  borders: { preset: "outside", style: "medium", color: "#0F2942" },
};
route.getRange("A2:O11").format.wrapText = true;
route.getRange("A2:O11").format.rowHeightPx = 94;
route.getRange("A1:O1").format.rowHeightPx = 42;
route.getRange("F2:F11").format.numberFormat = "0.00";
route.getRange("F2:F11").format.horizontalAlignment = "right";
route.getRange("O2:O11").format.numberFormat = "0";
route.getRange("O2:O11").format.horizontalAlignment = "center";
const widths = [180, 250, 105, 150, 165, 88, 210, 430, 430, 285, 210, 340, 340, 390, 82];
for (let col = 0; col < widths.length; col += 1) {
  route.getRangeByIndexes(0, col, 11, 1).format.columnWidthPx = widths[col];
}
route.getRange("G2:G11").conditionalFormats.add("containsText", {
  text: "High",
  format: { fill: "#DCFCE7", font: { color: "#166534", bold: true } },
});
route.getRange("G2:G11").conditionalFormats.add("containsText", {
  text: "Medium",
  format: { fill: "#FEF3C7", font: { color: "#92400E", bold: true } },
});
route.getRange("G2:G11").conditionalFormats.add("containsText", {
  text: "Low",
  format: { fill: "#FEE2E2", font: { color: "#991B1B", bold: true } },
});
const routeTable = route.tables.add("A1:O11", true, "DailyRouteTable");
routeTable.style = "TableStyleMedium2";
routeTable.showFilterButton = true;

const feedbackHeaders = [
  "recorded_at",
  "run_date",
  "representative",
  "osm_id",
  "business_name",
  "category",
  "recommended_engine",
  "visited",
  "decision_maker_reached",
  "conversation_completed",
  "interest_level",
  "opportunity_type_discovered",
  "follow_up_required",
  "appointment_booked",
  "lead_created",
  "incorrect_recommendation",
  "failure_reason",
  "notes",
  "evidence_status",
];
feedback.getRange("A1:S1").values = [feedbackHeaders];
feedback.getRange("A2:S51").values = Array.from({ length: 50 }, () => Array(19).fill(null));
feedback.showGridLines = false;
feedback.freezePanes.freezeRows(1);
feedback.getRange("A1:S1").format = {
  fill: "#0F2942",
  font: { name: "Aptos Display", size: 10, bold: true, color: "#FFFFFF" },
  horizontalAlignment: "center",
  verticalAlignment: "center",
  wrapText: true,
};
feedback.getRange("A1:S1").format.rowHeightPx = 44;
feedback.getRange("A2:S51").format = {
  font: { name: "Aptos", size: 10, color: "#172033" },
  verticalAlignment: "top",
  wrapText: true,
};
feedback.getRange("A2:S51").format.rowHeightPx = 32;
const feedbackWidths = [170, 100, 160, 120, 190, 125, 165, 85, 165, 160, 100, 185, 145, 145, 110, 175, 190, 260, 150];
for (let col = 0; col < feedbackWidths.length; col += 1) {
  feedback.getRangeByIndexes(0, col, 51, 1).format.columnWidthPx = feedbackWidths[col];
}
for (const column of ["H", "I", "J", "M", "N", "O", "P"]) {
  feedback.getRange(`${column}2:${column}51`).dataValidation = {
    rule: { type: "list", values: ["true", "false"] },
  };
}
feedback.getRange("K2:K51").dataValidation = {
  rule: { type: "list", values: ["none", "low", "medium", "high"] },
};
feedback.getRange("L2:L51").dataValidation = {
  rule: { type: "list", values: ["buyer", "seller", "investor", "leasing_landlord", "leasing_tenant", "none"] },
};
feedback.getRange("S2:S51").dataValidation = {
  rule: { type: "list", values: ["FIELD_OBSERVED", "SIMULATED_DEMO"] },
};
const feedbackTable = feedback.tables.add("A1:S51", true, "FeedbackTable");
feedbackTable.style = "TableStyleMedium2";
feedbackTable.showFilterButton = true;

const routeCheck = await workbook.inspect({
  kind: "table",
  range: "ROUTE!A1:O11",
  include: "values,formulas",
  tableMaxRows: 11,
  tableMaxCols: 15,
  maxChars: 5000,
});
const errors = await workbook.inspect({
  kind: "match",
  searchTerm: "#REF!|#DIV/0!|#VALUE!|#NAME\\?|#N/A",
  options: { useRegex: true, maxResults: 100 },
  summary: "final formula error scan",
  maxChars: 2000,
});
console.log("WORKBOOK_ROUTE_CHECK");
console.log(routeCheck.ndjson);
console.log("WORKBOOK_FORMULA_ERROR_SCAN");
console.log(errors.ndjson);

if (verifyDir) {
  await fs.mkdir(verifyDir, { recursive: true });
  for (const sheetName of ["ROUTE", "FEEDBACK"]) {
    const preview = await workbook.render({ sheetName, autoCrop: "all", scale: 1, format: "png" });
    const safeName = sheetName.toLowerCase();
    await fs.writeFile(path.join(verifyDir, `${safeName}.png`), new Uint8Array(await preview.arrayBuffer()));
  }
}

await fs.mkdir(path.dirname(outputPath), { recursive: true });
const xlsx = await SpreadsheetFile.exportXlsx(workbook);
await xlsx.save(outputPath);
console.log(`WORKBOOK_SAVED ${outputPath}`);

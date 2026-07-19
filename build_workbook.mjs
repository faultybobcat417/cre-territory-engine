#!/usr/bin/env node
import fs from "node:fs/promises";
import path from "node:path";
import { SpreadsheetFile, Workbook } from "@oai/artifact-tool";

const [csvPath, outputPath, verifyDir = ""] = process.argv.slice(2);
if (!csvPath || !outputPath) {
  throw new Error("usage: build_workbook.mjs <daily_list.csv> <daily_list.xlsx> [verification-directory]");
}

const outputDir = path.dirname(csvPath);
const workbook = await Workbook.fromCSV(await fs.readFile(csvPath, "utf8"), { sheetName: "ROUTE" });
for (const [filename, sheetName] of [
  ["day_schedule.csv", "SCHEDULE"],
  ["week_plan.csv", "WEEK_PLAN"],
  ["leads_export.csv", "LEADS"],
]) {
  await workbook.fromCSV(await fs.readFile(path.join(outputDir, filename), "utf8"), { sheetName });
}

const headerFormat = {
  fill: "#0F2942",
  font: { name: "Aptos Display", size: 10, bold: true, color: "#FFFFFF" },
  horizontalAlignment: "center",
  verticalAlignment: "center",
  wrapText: true,
  borders: { preset: "outside", style: "medium", color: "#0F2942" },
};
const bodyFormat = {
  font: { name: "Aptos", size: 10, color: "#172033" },
  verticalAlignment: "top",
  wrapText: true,
};

function styleImportedSheet(sheetName, rangeAddress, headerAddress, tableName, widths, rowCount) {
  const sheet = workbook.worksheets.getItem(sheetName);
  sheet.showGridLines = false;
  sheet.freezePanes.freezeRows(1);
  sheet.getRange(rangeAddress).format = bodyFormat;
  sheet.getRange(headerAddress).format = headerFormat;
  sheet.getRange(headerAddress).format.rowHeightPx = 42;
  if (rowCount > 1) sheet.getRangeByIndexes(1, 0, rowCount - 1, widths.length).format.rowHeightPx = 46;
  for (let col = 0; col < widths.length; col += 1) {
    sheet.getRangeByIndexes(0, col, rowCount, 1).format.columnWidthPx = widths[col];
  }
  const table = sheet.tables.add(rangeAddress, true, tableName);
  table.style = "TableStyleMedium2";
  table.showFilterButton = true;
  return sheet;
}

const route = styleImportedSheet(
  "ROUTE", "A1:O11", "A1:O1", "DailyRouteTable",
  [180, 250, 105, 150, 165, 88, 210, 430, 430, 285, 210, 340, 340, 390, 82], 11,
);
route.getRange("F2:F11").values = route.getRange("F2:F11").values.map(([value]) => [Number(value)]);
route.getRange("O2:O11").values = route.getRange("O2:O11").values.map(([value]) => [Number(value)]);
route.getRange("F2:F11").format.numberFormat = "0.00";
route.getRange("O2:O11").format.numberFormat = "0";
route.getRange("A2:O11").format.rowHeightPx = 94;
for (const [text, fill, color] of [
  ["High", "#DCFCE7", "#166534"],
  ["Medium", "#FEF3C7", "#92400E"],
  ["Low", "#FEE2E2", "#991B1B"],
]) {
  route.getRange("G2:G11").conditionalFormats.add("containsText", {
    text, format: { fill, font: { color, bold: true } },
  });
}

const schedule = styleImportedSheet(
  "SCHEDULE", "A1:L11", "A1:L1", "ScheduleTable",
  [72, 180, 120, 250, 105, 145, 145, 95, 90, 95, 95, 105], 11,
);
schedule.getRange("H2:I11").format.numberFormat = "0.0";
schedule.getRange("L2:L11").conditionalFormats.add("containsText", {
  text: "false", format: { fill: "#FEE2E2", font: { color: "#991B1B", bold: true } },
});

const week = styleImportedSheet(
  "WEEK_PLAN", "A1:M51", "A1:M1", "WeekPlanTable",
  [105, 72, 78, 180, 120, 250, 105, 140, 165, 95, 145, 145, 105], 51,
);
week.getRange("J2:J51").format.numberFormat = "0.00";
week.getRange("N2:N51").conditionalFormats.add("containsText", {
  text: "true", format: { fill: "#DBEAFE", font: { color: "#1D4ED8", bold: true } },
});

const leads = styleImportedSheet(
  "LEADS", "A1:U11", "A1:U1", "LeadsTable",
  [125, 190, 250, 105, 95, 105, 80, 160, 115, 105, 165, 160, 150, 95, 125, 150, 340, 120, 225, 225, 225], 11,
);
leads.getRange("N2:N11").format.numberFormat = "0.00";

const feedback = workbook.worksheets.add("FEEDBACK");
const feedbackHeaders = [
  "recorded_at", "run_date", "representative", "osm_id", "business_name", "category",
  "recommended_engine", "visited", "decision_maker_reached", "conversation_completed",
  "interest_level", "opportunity_type_discovered", "follow_up_required", "appointment_booked",
  "lead_created", "incorrect_recommendation", "outcome", "follow_up_due", "checkin_lat",
  "checkin_lon", "checkin_at", "failure_reason", "notes", "manager_review", "quarantined",
  "anomaly_reason", "evidence_status",
];
feedback.getRange("A1:AA1").values = [feedbackHeaders];
feedback.getRange("A2:AA51").values = Array.from({ length: 50 }, () => Array(27).fill(null));
feedback.showGridLines = false;
feedback.freezePanes.freezeRows(1);
feedback.getRange("A1:AA1").format = headerFormat;
feedback.getRange("A1:AA1").format.rowHeightPx = 44;
feedback.getRange("A2:AA51").format = bodyFormat;
feedback.getRange("A2:AA51").format.rowHeightPx = 32;
const feedbackWidths = [170, 100, 160, 120, 190, 125, 165, 85, 165, 160, 100, 185, 145, 145, 110, 175, 120, 110, 105, 105, 170, 190, 260, 130, 105, 220, 150];
for (let col = 0; col < feedbackWidths.length; col += 1) {
  feedback.getRangeByIndexes(0, col, 51, 1).format.columnWidthPx = feedbackWidths[col];
}
for (const column of ["H", "I", "J", "M", "N", "O", "P", "Y"]) {
  feedback.getRange(`${column}2:${column}51`).dataValidation = { rule: { type: "list", values: ["true", "false"] } };
}
feedback.getRange("K2:K51").dataValidation = { rule: { type: "list", values: ["none", "low", "medium", "high"] } };
feedback.getRange("L2:L51").dataValidation = { rule: { type: "list", values: ["buyer", "seller", "investor", "leasing_landlord", "leasing_tenant", "none"] } };
feedback.getRange("Q2:Q51").dataValidation = { rule: { type: "list", values: ["completed", "not_home", "missed_visit", "follow_up", "declined"] } };
feedback.getRange("X2:X51").dataValidation = { rule: { type: "list", values: ["not_required", "required", "approved", "rejected"] } };
feedback.getRange("AA2:AA51").dataValidation = { rule: { type: "list", values: ["FIELD_OBSERVED", "SIMULATED_DEMO"] } };
const feedbackTable = feedback.tables.add("A1:AA51", true, "FeedbackTable");
feedbackTable.style = "TableStyleMedium2";
feedbackTable.showFilterButton = true;

for (const [sheetName, range] of [
  ["ROUTE", "A1:O11"], ["SCHEDULE", "A1:L11"], ["WEEK_PLAN", "A1:M12"],
  ["LEADS", "A1:U11"], ["FEEDBACK", "A1:AA4"],
]) {
  const check = await workbook.inspect({ kind: "table", range: `${sheetName}!${range}`, include: "values,formulas", tableMaxRows: 12, tableMaxCols: 27, maxChars: 5000 });
  console.log(`WORKBOOK_${sheetName}_CHECK`);
  console.log(check.ndjson);
}
const errors = await workbook.inspect({
  kind: "match", searchTerm: "#REF!|#DIV/0!|#VALUE!|#NAME\\?|#N/A",
  options: { useRegex: true, maxResults: 100 }, summary: "final formula error scan", maxChars: 2000,
});
console.log("WORKBOOK_FORMULA_ERROR_SCAN");
console.log(errors.ndjson);

if (verifyDir) {
  await fs.mkdir(verifyDir, { recursive: true });
  for (const sheetName of ["ROUTE", "SCHEDULE", "WEEK_PLAN", "LEADS", "FEEDBACK"]) {
    const preview = await workbook.render({ sheetName, autoCrop: "all", scale: 1, format: "png" });
    await fs.writeFile(path.join(verifyDir, `${sheetName.toLowerCase()}.png`), new Uint8Array(await preview.arrayBuffer()));
  }
}

await fs.mkdir(path.dirname(outputPath), { recursive: true });
const xlsx = await SpreadsheetFile.exportXlsx(workbook);
await xlsx.save(outputPath);
console.log(`WORKBOOK_SAVED ${outputPath}`);

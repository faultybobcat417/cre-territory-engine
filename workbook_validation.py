"""Strict structural validation for generated XLSX table parts."""

from __future__ import annotations

import posixpath
import re
import zipfile
from pathlib import Path
from typing import Any
from xml.etree import ElementTree as ET


MAIN_NS = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
DOC_REL_NS = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
PKG_REL_NS = "http://schemas.openxmlformats.org/package/2006/relationships"
CELL_RANGE = re.compile(r"^([A-Z]+)([1-9][0-9]*):([A-Z]+)([1-9][0-9]*)$")
TABLE_NAME = re.compile(r"^[A-Za-z_\\][A-Za-z0-9_.]*$")


class WorkbookValidationError(AssertionError):
    """Raised when an XLSX part would require repair by Excel."""


def _column_number(label: str) -> int:
    value = 0
    for character in label:
        value = value * 26 + ord(character) - ord("A") + 1
    return value


def _cell_text(cell: ET.Element, shared_strings: list[str]) -> str:
    kind = cell.get("t", "")
    value = cell.findtext(f"{{{MAIN_NS}}}v", default="")
    if kind == "s":
        return shared_strings[int(value)] if value else ""
    if kind == "inlineStr":
        return "".join(cell.itertext())
    return value


def validate_xlsx_tables(path: str | Path) -> dict[str, Any]:
    """Validate all XLSX tables against their worksheet headers and dimensions."""
    workbook_path = Path(path)
    errors: list[str] = []
    receipts: list[dict[str, Any]] = []
    with zipfile.ZipFile(workbook_path) as archive:
        names = set(archive.namelist())
        table_parts = sorted(
            name for name in names if re.fullmatch(r"xl/tables/table[0-9]+\.xml", name)
        )
        if not table_parts:
            errors.append("workbook has no table parts")
        shared_strings: list[str] = []
        if "xl/sharedStrings.xml" in names:
            root = ET.fromstring(archive.read("xl/sharedStrings.xml"))
            shared_strings = ["".join(item.itertext()) for item in root]

        table_to_sheet: dict[str, str] = {}
        for rel_name in sorted(
            name for name in names if re.fullmatch(r"xl/worksheets/_rels/sheet[0-9]+\.xml\.rels", name)
        ):
            sheet_name = "xl/worksheets/" + Path(rel_name).name.removesuffix(".rels")
            rel_root = ET.fromstring(archive.read(rel_name))
            for relation in rel_root.findall(f"{{{PKG_REL_NS}}}Relationship"):
                if not relation.get("Type", "").endswith("/table"):
                    continue
                raw_target = relation.get("Target", "")
                target = (
                    raw_target.lstrip("/")
                    if raw_target.startswith("/")
                    else posixpath.normpath(
                        posixpath.join(posixpath.dirname(sheet_name), raw_target)
                    )
                )
                table_to_sheet[target] = sheet_name

        seen_ids: set[str] = set()
        seen_names: set[str] = set()
        for table_part in table_parts:
            root = ET.fromstring(archive.read(table_part))
            table_id = root.get("id", "")
            name = root.get("name", "")
            display_name = root.get("displayName", "")
            ref = root.get("ref", "")
            for candidate, label in ((name, "name"), (display_name, "displayName")):
                if not TABLE_NAME.fullmatch(candidate):
                    errors.append(f"{table_part}: invalid {label} {candidate!r}")
            if name != display_name:
                errors.append(f"{table_part}: name/displayName mismatch")
            if table_id in seen_ids:
                errors.append(f"{table_part}: duplicate table id {table_id}")
            if name.casefold() in seen_names:
                errors.append(f"{table_part}: duplicate table name {name}")
            seen_ids.add(table_id)
            seen_names.add(name.casefold())

            match = CELL_RANGE.fullmatch(ref)
            if not match:
                errors.append(f"{table_part}: invalid table ref {ref!r}")
                continue
            start_col, start_row, end_col, end_row = match.groups()
            width = _column_number(end_col) - _column_number(start_col) + 1
            if int(end_row) <= int(start_row):
                errors.append(f"{table_part}: table must include a data row")
            columns_parent = root.find(f"{{{MAIN_NS}}}tableColumns")
            columns = (
                columns_parent.findall(f"{{{MAIN_NS}}}tableColumn")
                if columns_parent is not None
                else []
            )
            declared_count = int(columns_parent.get("count", "-1")) if columns_parent is not None else -1
            if width != declared_count or width != len(columns):
                errors.append(
                    f"{table_part}: ref width={width}, declared columns={declared_count}, actual columns={len(columns)}"
                )
            auto_filter = root.find(f"{{{MAIN_NS}}}autoFilter")
            if auto_filter is None or auto_filter.get("ref") != ref:
                errors.append(f"{table_part}: autoFilter ref does not equal table ref")
            column_names = [column.get("name", "") for column in columns]
            if any(not value.strip() for value in column_names):
                errors.append(f"{table_part}: blank table-column name")
            if len({value.casefold() for value in column_names}) != len(column_names):
                errors.append(f"{table_part}: duplicate table-column names")

            sheet_part = table_to_sheet.get(table_part)
            if not sheet_part or sheet_part not in names:
                errors.append(f"{table_part}: missing worksheet relationship")
                continue
            sheet = ET.fromstring(archive.read(sheet_part))
            dimension = sheet.find(f"{{{MAIN_NS}}}dimension")
            dimension_ref = dimension.get("ref", "") if dimension is not None else ""
            header_by_column = {
                re.match(r"^[A-Z]+", cell.get("r", "")).group(): _cell_text(cell, shared_strings)
                for cell in sheet.findall(f".//{{{MAIN_NS}}}row[@r='{start_row}']/{{{MAIN_NS}}}c")
                if re.match(r"^[A-Z]+", cell.get("r", ""))
            }
            header_values = []
            for column_number in range(_column_number(start_col), _column_number(end_col) + 1):
                number, label = column_number, ""
                while number:
                    number, remainder = divmod(number - 1, 26)
                    label = chr(ord("A") + remainder) + label
                header_values.append(header_by_column.get(label, ""))
            if header_values != column_names:
                errors.append(
                    f"{table_part}: worksheet headers {header_values!r} do not equal table columns {column_names!r}"
                )
            receipts.append(
                {
                    "table_part": table_part,
                    "worksheet_part": sheet_part,
                    "name": name,
                    "ref": ref,
                    "columns": width,
                    "worksheet_dimension": dimension_ref,
                    "headers_exact": header_values == column_names,
                }
            )
    if errors:
        raise WorkbookValidationError("; ".join(errors))
    return {"workbook": str(workbook_path), "tables": receipts, "table_count": len(receipts)}

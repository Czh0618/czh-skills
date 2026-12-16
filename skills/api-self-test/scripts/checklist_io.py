import argparse
import json
import sys
from collections import Counter
from datetime import datetime
from pathlib import Path

import openpyxl
from openpyxl.styles import Alignment, Font, PatternFill

RESULT_HEADERS = [
    "后端归属",
    "自测结果",
    "验证方式",
    "证据与代码定位",
    "备注/阻塞原因",
]

STATUS_FILLS = {
    "PASS": PatternFill("solid", fgColor="D9F2E6"),
    "PASS(仅后端)": PatternFill("solid", fgColor="E6F4EA"),
    "FAIL": PatternFill("solid", fgColor="FCE8E6"),
    "FAIL(后端)": PatternFill("solid", fgColor="FCE8E6"),
    "SKIP(UI)": PatternFill("solid", fgColor="F1F3F4"),
    "PENDING": PatternFill("solid", fgColor="FFFFFF"),
}
BLOCKED_FILL = PatternFill("solid", fgColor="FEF7E0")
HEADER_FILL = PatternFill("solid", fgColor="1A73E8")
HEADER_FONT = Font(color="FFFFFF", bold=True)


def cell_text(value) -> str:
    if value is None:
        return ""
    return str(value).strip()


def expand_merged_values(ws) -> dict[tuple[int, int], str]:
    merged = {}
    for rng in ws.merged_cells.ranges:
        top_left = cell_text(ws.cell(rng.min_row, rng.min_col).value)
        for r in range(rng.min_row, rng.max_row + 1):
            for c in range(rng.min_col, rng.max_col + 1):
                merged[(r, c)] = top_left
    return merged


def read_row(ws, row_idx: int, merged: dict[tuple[int, int], str]) -> list[str]:
    values = []
    for c in range(1, ws.max_column + 1):
        val = cell_text(ws.cell(row_idx, c).value)
        if not val and (row_idx, c) in merged:
            val = merged[(row_idx, c)]
        values.append(val)
    return values


def detect_sheet_kind(headers: list[str]) -> str:
    joined = "|".join(headers)
    if "自测项" in joined and "要点" in joined:
        return "checklist"
    if "场景" in joined and "预期结果" in joined:
        return "smoke"
    if "规则" in joined and "说明" in joined:
        return "rules"
    return "other"


def parse_workbook(xlsx_path: Path) -> dict:
    wb = openpyxl.load_workbook(xlsx_path, data_only=True)
    items = []
    smoke_items = []
    rules = []
    sheet_meta = {}

    for sheet_name in wb.sheetnames:
        ws = wb[sheet_name]
        if ws.max_row < 2:
            continue
        merged = expand_merged_values(ws)
        headers = read_row(ws, 1, merged)
        kind = detect_sheet_kind(headers)
        sheet_meta[sheet_name] = {
            "kind": kind,
            "headers": headers,
            "max_row": ws.max_row,
            "max_col": ws.max_column,
        }

        if kind == "checklist":
            current_flow = ""
            current_group = ""
            for r in range(2, ws.max_row + 1):
                vals = read_row(ws, r, merged)
                if not any(vals):
                    continue
                seq = vals[0] if len(vals) > 0 else ""
                flow = vals[1] if len(vals) > 1 else ""
                title = vals[2] if len(vals) > 2 else ""
                points = vals[3] if len(vals) > 3 else ""
                if flow:
                    current_flow = flow
                if not seq and title and not points:
                    current_group = title
                    continue
                if not title and not points:
                    continue
                item_id = f"#{seq}" if seq else f"{sheet_name}:R{r}"
                items.append(
                    {
                        "id": item_id,
                        "seq": seq,
                        "sheet": sheet_name,
                        "row": r,
                        "flow": current_flow,
                        "group": current_group,
                        "title": title,
                        "points": points,
                        "scope": "",
                        "rw": "",
                        "status": "PENDING",
                        "method": "",
                        "evidence": "",
                        "note": "",
                    }
                )
        elif kind == "smoke":
            for r in range(2, ws.max_row + 1):
                vals = read_row(ws, r, merged)
                if not any(vals):
                    continue
                smoke_items.append(
                    {
                        "id": f"SMOKE-{r - 1}",
                        "sheet": sheet_name,
                        "row": r,
                        "title": vals[0] if len(vals) > 0 else "",
                        "steps": vals[1] if len(vals) > 1 else "",
                        "expected": vals[2] if len(vals) > 2 else "",
                        "scope": "",
                        "rw": "",
                        "status": "PENDING",
                        "method": "",
                        "evidence": "",
                        "note": "",
                    }
                )
        elif kind == "rules":
            for r in range(2, ws.max_row + 1):
                vals = read_row(ws, r, merged)
                if any(vals):
                    rules.append(
                        {
                            "rule": vals[0] if len(vals) > 0 else "",
                            "detail": vals[1] if len(vals) > 1 else "",
                        }
                    )

    return {
        "source_file": str(xlsx_path),
        "parsed_at": datetime.now().isoformat(timespec="seconds"),
        "sheets": sheet_meta,
        "smoke_items": smoke_items,
        "items": items,
        "rules": rules,
    }


def fill_for_status(status: str) -> PatternFill:
    if status in STATUS_FILLS:
        return STATUS_FILLS[status]
    if status.startswith("BLOCKED"):
        return BLOCKED_FILL
    return STATUS_FILLS["PENDING"]


def write_sheet_results(ws, rows_by_row: dict[int, dict]) -> None:
    existing_headers = [cell_text(ws.cell(1, c).value) for c in range(1, ws.max_column + 1)]
    if RESULT_HEADERS[0] in existing_headers:
        start_col = existing_headers.index(RESULT_HEADERS[0]) + 1
    else:
        start_col = ws.max_column + 1

    for offset, header in enumerate(RESULT_HEADERS):
        cell = ws.cell(1, start_col + offset, header)
        cell.fill = HEADER_FILL
        cell.font = HEADER_FONT
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)

    for row_idx, item in rows_by_row.items():
        status = item.get("status", "PENDING")
        values = [
            item.get("scope", ""),
            status,
            item.get("method", ""),
            item.get("evidence", ""),
            item.get("note", ""),
        ]
        for offset, val in enumerate(values):
            cell = ws.cell(row_idx, start_col + offset, val)
            cell.alignment = Alignment(vertical="top", wrap_text=True)
            if offset == 1:
                cell.fill = fill_for_status(status)

    widths = [14, 20, 22, 48, 36]
    for offset, width in enumerate(widths):
        col_letter = openpyxl.utils.get_column_letter(start_col + offset)
        ws.column_dimensions[col_letter].width = width


def build_summary_sheet(wb, state: dict) -> None:
    name = "后端自测汇总"
    if name in wb.sheetnames:
        del wb[name]
    ws = wb.create_sheet(title=name, index=0)

    all_items = state.get("items", [])
    smoke_items = state.get("smoke_items", [])
    counts = Counter(item.get("status", "PENDING") for item in all_items)
    smoke_counts = Counter(item.get("status", "PENDING") for item in smoke_items)

    ws.append(["指标", "数量"])
    for cell in ws[1]:
        cell.fill = HEADER_FILL
        cell.font = HEADER_FONT
    ws.append(["生成时间", datetime.now().isoformat(timespec="seconds")])
    ws.append(["自测项总数", len(all_items)])
    for status, cnt in sorted(counts.items()):
        ws.append([f"自测项 · {status}", cnt])
    ws.append(["核心链路冒烟总数", len(smoke_items)])
    for status, cnt in sorted(smoke_counts.items()):
        ws.append([f"冒烟 · {status}", cnt])

    ws.append([])
    ws.append(["编号", "流程", "自测项", "结果", "证据与代码定位", "备注/阻塞原因"])
    header_row = ws.max_row
    for cell in ws[header_row]:
        cell.fill = HEADER_FILL
        cell.font = HEADER_FONT

    for item in smoke_items + all_items:
        status = item.get("status", "PENDING")
        if status.startswith("FAIL") or status.startswith("BLOCKED"):
            ws.append(
                [
                    item.get("id", ""),
                    item.get("flow", "核心链路冒烟"),
                    item.get("title", ""),
                    status,
                    item.get("evidence", ""),
                    item.get("note", ""),
                ]
            )
            ws.cell(ws.max_row, 4).fill = fill_for_status(status)

    for col, width in zip(["A", "B", "C", "D", "E", "F"], [14, 24, 38, 22, 48, 36]):
        ws.column_dimensions[col].width = width


def writeback_workbook(xlsx_path: Path, state: dict, out_path: Path) -> None:
    if xlsx_path.resolve() == out_path.resolve():
        raise ValueError("结果文件必须使用与原始清单不同的路径")
    wb = openpyxl.load_workbook(xlsx_path, rich_text=True)
    grouped: dict[str, dict[int, dict]] = {}
    for item in state.get("smoke_items", []) + state.get("items", []):
        sheet = item.get("sheet")
        row = item.get("row")
        if sheet and row:
            grouped.setdefault(sheet, {})[int(row)] = item

    for sheet_name, rows_by_row in grouped.items():
        if sheet_name not in wb.sheetnames:
            raise ValueError(f"状态引用的工作表不存在：{sheet_name}")
        ws = wb[sheet_name]
        if any(row < 2 or row > ws.max_row for row in rows_by_row):
            raise ValueError(f"状态引用的行超出原始清单范围：{sheet_name}")
        write_sheet_results(ws, rows_by_row)

    build_summary_sheet(wb, state)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    wb.save(out_path)


def print_summary(state: dict) -> None:
    items = state.get("items", [])
    smoke = state.get("smoke_items", [])
    print(f"Smoke items: {len(smoke)} | Checklist items: {len(items)}")
    print("Status breakdown:", dict(Counter(i.get("status", "PENDING") for i in items)))
    print("Scope breakdown:", dict(Counter(i.get("scope", "UNASSIGNED") or "UNASSIGNED" for i in items)))
    flows = Counter(i.get("flow", "") for i in items)
    print("By flow:")
    for flow, cnt in flows.items():
        flow_statuses = Counter(i.get("status", "PENDING") for i in items if i.get("flow", "") == flow)
        print(f"  - {flow}: {cnt} {dict(flow_statuses)}")


def main() -> int:
    parser = argparse.ArgumentParser(description="Parse and writeback RD self-test Excel checklists")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_parse = sub.add_parser("parse")
    p_parse.add_argument("input_xlsx", type=Path)
    p_parse.add_argument("--out", type=Path, required=True)

    p_wb = sub.add_parser("writeback")
    p_wb.add_argument("input_xlsx", type=Path)
    p_wb.add_argument("--state", type=Path, required=True)
    p_wb.add_argument("--out", type=Path, required=True)

    p_sum = sub.add_parser("summary")
    p_sum.add_argument("--state", type=Path, required=True)

    args = parser.parse_args()
    if args.cmd == "parse":
        state = parse_workbook(args.input_xlsx)
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")
        print_summary(state)
        return 0
    if args.cmd == "writeback":
        state = json.loads(args.state.read_text(encoding="utf-8"))
        writeback_workbook(args.input_xlsx, state, args.out)
        print(f"Wrote back results to {args.out}")
        print_summary(state)
        return 0
    if args.cmd == "summary":
        state = json.loads(args.state.read_text(encoding="utf-8"))
        print_summary(state)
        return 0
    return 1


if __name__ == "__main__":
    sys.exit(main())

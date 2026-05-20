from __future__ import annotations

import json
from pathlib import Path

from openpyxl import load_workbook


FILES = [
    Path(r"D:\月份底稿\2026年\202603\202603\202603爱尔泰\待认证进项税额明细账.XLSX"),
    Path(r"D:\月份底稿\2026年\202603\202603\202603爱尔泰\增值税抵扣发票明细.xlsx"),
]


def value_to_text(value):
    if value is None:
        return ""
    return str(value).strip()


def inspect_file(path: Path):
    wb = load_workbook(path, read_only=False, data_only=True)
    result = {
        "path": str(path),
        "sheets": [],
    }
    for ws in wb.worksheets:
        rows = []
        max_r = min(ws.max_row or 0, 18)
        max_c = min(ws.max_column or 0, 18)
        non_empty_rows = []
        for row_idx in range(1, max_r + 1):
            row = [value_to_text(ws.cell(row_idx, col_idx).value) for col_idx in range(1, max_c + 1)]
            if any(row):
                non_empty_rows.append(row_idx)
            rows.append(row)
        result["sheets"].append(
            {
                "name": ws.title,
                "max_row": ws.max_row,
                "max_column": ws.max_column,
                "merged_ranges": [str(rng) for rng in ws.merged_cells.ranges][:20],
                "non_empty_rows_sample": non_empty_rows[:10],
                "preview": rows,
            }
        )
    return result


def main():
    report = [inspect_file(path) for path in FILES]
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()

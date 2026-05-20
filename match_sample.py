from __future__ import annotations

import json
import re
from collections import Counter, defaultdict
from dataclasses import asdict, dataclass
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from pathlib import Path

from openpyxl import load_workbook


LEDGER_PATH = Path(r"D:\月份底稿\2026年\202603\202603\202603爱尔泰\待认证进项税额明细账.XLSX")
INVOICE_PATH = Path(r"D:\月份底稿\2026年\202603\202603\202603爱尔泰\增值税抵扣发票明细.xlsx")
OUTPUT_PATH = Path("sample-match-report.json")
JS_OUTPUT_PATH = Path("sample-data.js")

INVOICE_NO_RE = re.compile(r"\d{20}")


def money(value) -> Decimal:
    if value is None or value == "":
        return Decimal("0.00")
    try:
        return Decimal(str(value)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    except (InvalidOperation, ValueError):
        return Decimal("0.00")


def text(value) -> str:
    if value is None:
        return ""
    return str(value).strip()


def find_invoice_no(*values: str) -> str:
    for value in values:
        match = INVOICE_NO_RE.search(value or "")
        if match:
            return match.group(0)
    return ""


@dataclass
class Invoice:
    row: int
    invoice_no: str
    invoice_type: str
    vendor: str
    date: str
    amount: str
    tax: str
    deductible_tax: str
    source: str


@dataclass
class LedgerLine:
    row: int
    month: str
    day: str
    voucher: str
    summary: str
    debit: str
    credit: str
    category: str
    helper_invoice_no: str
    extracted_invoice_no: str


@dataclass
class LedgerHelper:
    row: int
    tax: str
    invoice_no: str
    source_sheet: str


def read_invoices() -> list[Invoice]:
    wb = load_workbook(INVOICE_PATH, data_only=True, read_only=True)
    records: list[Invoice] = []

    ws = wb["发票"]
    header = [text(cell.value) for cell in ws[3]]
    index = {name: pos + 1 for pos, name in enumerate(header) if name}
    for row_idx in range(4, ws.max_row + 1):
        serial = text(ws.cell(row_idx, index.get("序号", 1)).value)
        if not serial or serial == "合计":
            continue
        no = text(ws.cell(row_idx, index.get("数电发票号码", 5)).value) or text(
            ws.cell(row_idx, index.get("发票号码", 7)).value
        )
        if not find_invoice_no(no):
            continue
        records.append(
            Invoice(
                row=row_idx,
                invoice_no=find_invoice_no(no),
                invoice_type=text(ws.cell(row_idx, index.get("票种标签", 15)).value),
                vendor=text(ws.cell(row_idx, index.get("销售方纳税人名称", 10)).value),
                date=text(ws.cell(row_idx, index.get("开票日期", 8)).value),
                amount=str(money(ws.cell(row_idx, index.get("金额", 11)).value)),
                tax=str(money(ws.cell(row_idx, index.get("税额", 12)).value)),
                deductible_tax=str(money(ws.cell(row_idx, index.get("有效抵扣税额", 13)).value)),
                source="发票",
            )
        )

    if "代扣代缴" in wb.sheetnames:
        ws = wb["代扣代缴"]
        header = [text(cell.value) for cell in ws[3]]
        index = {name: pos + 1 for pos, name in enumerate(header) if name}
        for row_idx in range(4, ws.max_row + 1):
            serial = text(ws.cell(row_idx, index.get("序号", 1)).value)
            if not serial or serial == "合计":
                continue
            cert_no = text(ws.cell(row_idx, index.get("代扣代缴完税凭证号", 3)).value)
            records.append(
                Invoice(
                    row=row_idx,
                    invoice_no=cert_no,
                    invoice_type="代扣代缴",
                    vendor=text(ws.cell(row_idx, index.get("被扣缴人纳税人名称", 7)).value),
                    date=text(ws.cell(row_idx, index.get("填发日期", 5)).value),
                    amount=str(money(ws.cell(row_idx, index.get("计税金额", 8)).value)),
                    tax=str(money(ws.cell(row_idx, index.get("实缴金额", 9)).value)),
                    deductible_tax=str(money(ws.cell(row_idx, index.get("有效抵扣税额", 10)).value)),
                    source="代扣代缴",
                )
            )

    return records


def read_ledger() -> list[LedgerLine]:
    wb = load_workbook(LEDGER_PATH, data_only=True, read_only=False)
    ws = wb["待认证进项税额明细账"]
    rows: list[LedgerLine] = []
    for row_idx in range(5, ws.max_row + 1):
        seq = text(ws.cell(row_idx, 1).value)
        summary = text(ws.cell(row_idx, 5).value)
        debit = money(ws.cell(row_idx, 6).value)
        credit = money(ws.cell(row_idx, 7).value)
        if not seq or seq in {"本期合计", "本年累计"}:
            continue
        if not summary and debit == 0 and credit == 0:
            continue
        helper_summary = text(ws.cell(row_idx, 14).value)
        helper_invoice_no = text(ws.cell(row_idx, 18).value)
        extracted = find_invoice_no(summary, helper_summary, helper_invoice_no)
        rows.append(
            LedgerLine(
                row=row_idx,
                month=text(ws.cell(row_idx, 2).value),
                day=text(ws.cell(row_idx, 3).value),
                voucher=text(ws.cell(row_idx, 4).value),
                summary=summary,
                debit=str(debit),
                credit=str(credit),
                category=text(ws.cell(row_idx, 17).value),
                helper_invoice_no=helper_invoice_no,
                extracted_invoice_no=extracted,
            )
        )
    return rows


def read_ledger_helpers() -> list[LedgerHelper]:
    wb = load_workbook(LEDGER_PATH, data_only=True, read_only=True)
    helpers: list[LedgerHelper] = []
    for sheet_name in ("Sheet2",):
        if sheet_name not in wb.sheetnames:
            continue
        ws = wb[sheet_name]
        for row_idx in range(1, ws.max_row + 1):
            tax = money(ws.cell(row_idx, 1).value)
            invoice_no = find_invoice_no(text(ws.cell(row_idx, 2).value))
            if tax != 0 and invoice_no:
                helpers.append(
                    LedgerHelper(
                        row=row_idx,
                        tax=str(tax),
                        invoice_no=invoice_no,
                        source_sheet=sheet_name,
                    )
                )
    return helpers


def classify(invoices: list[Invoice], ledger: list[LedgerLine], helpers: list[LedgerHelper]):
    ledger_by_no: dict[str, list[LedgerLine]] = defaultdict(list)
    ledger_by_tax: dict[str, list[LedgerLine]] = defaultdict(list)
    helper_by_no: dict[str, list[LedgerHelper]] = defaultdict(list)
    for line in ledger:
        if line.extracted_invoice_no:
            ledger_by_no[line.extracted_invoice_no].append(line)
        if Decimal(line.debit) != 0:
            ledger_by_tax[line.debit].append(line)
    for helper in helpers:
        helper_by_no[helper.invoice_no].append(helper)

    invoice_tax_counts = Counter(inv.tax for inv in invoices)
    ledger_tax_counts = Counter(line.debit for line in ledger if Decimal(line.debit) != 0)
    rows = []

    for inv in invoices:
        by_no = ledger_by_no.get(inv.invoice_no, [])
        if len(by_no) == 1:
            line = by_no[0]
            status = "精确匹配"
            confidence = 98 if inv.tax == line.debit else 90
            reason = "发票号码在账务摘要/辅助列中唯一命中"
        elif len(by_no) > 1:
            line = by_no[0]
            status = "需复核"
            confidence = 78
            reason = f"发票号码命中 {len(by_no)} 条账务行，需确认重复或拆分"
        elif invoice_tax_counts[inv.tax] == 1 and ledger_tax_counts[inv.tax] == 1:
            line = ledger_by_tax[inv.tax][0]
            status = "金额唯一匹配"
            confidence = 72
            reason = "未识别到发票号，但税额在两表中均唯一"
        elif helper_by_no.get(inv.invoice_no):
            helper = helper_by_no[inv.invoice_no][0]
            candidates = ledger_by_tax.get(inv.tax, [])
            line = candidates[0] if len(candidates) == 1 else None
            status = "辅助表命中"
            confidence = 84 if line else 70
            reason = f"账务辅助页 {helper.source_sheet} 命中发票号，仍需定位主账凭证" if not line else "账务辅助页命中发票号，且税额唯一定位主账行"
        else:
            candidates = ledger_by_tax.get(inv.tax, [])
            line = candidates[0] if candidates else None
            status = "未匹配" if not candidates else "需复核"
            confidence = 0 if not candidates else 55
            reason = "未找到同税额账务行" if not candidates else f"同税额候选 {len(candidates)} 条，需人工选择"

        rows.append(
            {
                "invoice_row": inv.row,
                "invoice_no": inv.invoice_no,
                "vendor": inv.vendor,
                "invoice_type": inv.invoice_type,
                "invoice_date": inv.date,
                "amount": inv.amount,
                "tax": inv.tax,
                "deductible_tax": inv.deductible_tax,
                "source": inv.source,
                "status": status,
                "confidence": confidence,
                "reason": reason,
                "ledger_row": line.row if line else None,
                "voucher": line.voucher if line else "",
                "ledger_date": f"2026-{line.month.zfill(2)}-{line.day.zfill(2)}" if line and line.month and line.day else "",
                "ledger_summary": line.summary if line else "",
                "ledger_debit": line.debit if line else "",
                "category": line.category if line else "",
                "matched_invoice_no": line.extracted_invoice_no if line else "",
            }
        )

    return rows


def main():
    invoices = read_invoices()
    ledger = read_ledger()
    helpers = read_ledger_helpers()
    matches = classify(invoices, ledger, helpers)
    status_counter = Counter(row["status"] for row in matches)
    total = len(matches)
    auto = status_counter["精确匹配"] + status_counter["金额唯一匹配"] + status_counter["辅助表命中"]
    review = status_counter["需复核"] + status_counter["未匹配"]
    report = {
        "source_files": {
            "ledger": str(LEDGER_PATH),
            "invoices": str(INVOICE_PATH),
        },
        "summary": {
            "invoice_count": total,
            "ledger_line_count": len(ledger),
            "auto_match_count": auto,
            "review_count": review,
            "exact_count": status_counter["精确匹配"],
            "unique_amount_count": status_counter["金额唯一匹配"],
            "helper_match_count": status_counter["辅助表命中"],
            "manual_review_count": status_counter["需复核"],
            "unmatched_count": status_counter["未匹配"],
            "auto_match_rate": round(auto / total, 4) if total else 0,
            "rework_rate": round(review / total, 4) if total else 0,
        },
        "matches": matches,
        "ledger_sample": [asdict(line) for line in ledger[:10]],
        "ledger_helper_count": len(helpers),
    }
    OUTPUT_PATH.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    JS_OUTPUT_PATH.write_text(
        "window.SAMPLE_REPORT = "
        + json.dumps(report, ensure_ascii=False, separators=(",", ":"))
        + ";\n",
        encoding="utf-8",
    )
    print(json.dumps(report["summary"], ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()

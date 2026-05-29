from __future__ import annotations

import json
import re
import time
import zipfile
from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import datetime, time as dt_time
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from pathlib import Path
from typing import Iterable

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

try:
    import xlrd
except ImportError:
    xlrd = None


INVOICE_NO_RE = re.compile(r"\d{14,24}")
BASE_DIR = Path(__file__).resolve().parent
OUTPUT_DIR = BASE_DIR / "outputs"
REPAIRED_DIR = BASE_DIR / "repaired_workbooks"

MINIMAL_STYLES_XML = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<styleSheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">
  <numFmts count="0"/>
  <fonts count="1"><font><sz val="11"/><color theme="1"/><name val="Calibri"/><family val="2"/><scheme val="minor"/></font></fonts>
  <fills count="2"><fill><patternFill patternType="none"/></fill><fill><patternFill patternType="gray125"/></fill></fills>
  <borders count="1"><border><left/><right/><top/><bottom/><diagonal/></border></borders>
  <cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs>
  <cellXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0"/></cellXfs>
  <cellStyles count="1"><cellStyle name="Normal" xfId="0" builtinId="0"/></cellStyles>
  <dxfs count="0"/>
  <tableStyles count="0" defaultTableStyle="TableStyleMedium2" defaultPivotStyle="PivotStyleLight16"/>
</styleSheet>""".encode("utf-8")


class CellValue:
    def __init__(self, value):
        self.value = value


class XlrdSheetAdapter:
    def __init__(self, book, sheet):
        self._book = book
        self._sheet = sheet
        self.title = sheet.name
        self.max_row = sheet.nrows
        self.max_column = sheet.ncols

    def cell(self, row_idx: int, col_idx: int) -> CellValue:
        if row_idx < 1 or col_idx < 1:
            return CellValue(None)
        row_zero = row_idx - 1
        col_zero = col_idx - 1
        if row_zero >= self._sheet.nrows or col_zero >= self._sheet.ncols:
            return CellValue(None)

        cell_type = self._sheet.cell_type(row_zero, col_zero)
        value = self._sheet.cell_value(row_zero, col_zero)
        if cell_type == xlrd.XL_CELL_DATE:
            value = xlrd.xldate.xldate_as_datetime(value, self._book.datemode)
            if isinstance(value, datetime) and value.time() == dt_time.min:
                value = value.date()
        elif cell_type == xlrd.XL_CELL_NUMBER and isinstance(value, float) and value.is_integer():
            value = int(value)
        return CellValue(value)


class WorkbookAdapter:
    def __init__(self, workbook, worksheets):
        self._workbook = workbook
        self.worksheets = worksheets

    def close(self):
        close = getattr(self._workbook, "close", None)
        if callable(close):
            close()
        release = getattr(self._workbook, "release_resources", None)
        if callable(release):
            release()


def text(value) -> str:
    if value is None:
        return ""
    return str(value).strip()


def repair_workbook_styles(path: Path) -> Path:
    REPAIRED_DIR.mkdir(exist_ok=True)
    repaired_path = REPAIRED_DIR / f"{path.stem}_styles_repaired_{int(time.time() * 1000)}.xlsx"
    with zipfile.ZipFile(path, "r") as src, zipfile.ZipFile(repaired_path, "w", zipfile.ZIP_DEFLATED) as dst:
        names = set(src.namelist())
        for item in src.infolist():
            if item.filename == "xl/styles.xml":
                dst.writestr(item, MINIMAL_STYLES_XML)
            else:
                dst.writestr(item, src.read(item.filename))
        if "xl/styles.xml" not in names:
            dst.writestr("xl/styles.xml", MINIMAL_STYLES_XML)
    return repaired_path


def load_workbook_safe(path: Path, **kwargs):
    try:
        return load_workbook(path, **kwargs)
    except Exception as exc:
        message = str(exc)
        if "stylesheet" not in message and "styles.xml" not in message and "invalid XML" not in message:
            raise
        repaired_path = repair_workbook_styles(path)
        return load_workbook(repaired_path, **kwargs)


def load_xls_workbook(path: Path) -> WorkbookAdapter:
    if xlrd is None:
        raise RuntimeError(
            "当前环境缺少 xlrd，无法读取 .xls 文件。请先安装 xlrd>=2.0.1，或将文件另存为 .xlsx 后重试。"
        )
    book = xlrd.open_workbook(str(path))
    sheets = [XlrdSheetAdapter(book, sheet) for sheet in book.sheets()]
    return WorkbookAdapter(book, sheets)


def open_excel_workbook(path: Path, **kwargs) -> WorkbookAdapter:
    suffix = path.suffix.lower()
    if suffix == ".xls":
        return load_xls_workbook(path)
    workbook = load_workbook_safe(path, **kwargs)
    return WorkbookAdapter(workbook, workbook.worksheets)


def money(value) -> Decimal:
    if value is None or value == "":
        return Decimal("0.00")
    try:
        return Decimal(str(value)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    except (InvalidOperation, ValueError):
        return Decimal("0.00")


def format_period(value: str) -> str:
    raw = text(value)
    match = re.search(r"(20\d{2})\D?(\d{1,2})", raw)
    if not match:
        match = re.search(r"(20\d{2})(\d{2})", raw)
    if not match:
        return ""
    year = match.group(1)
    month = int(match.group(2))
    if not 1 <= month <= 12:
        return ""
    return f"{year}-{month:02d}"


def detect_certification_period(path: Path) -> str:
    wb = open_excel_workbook(path, data_only=True, read_only=True)
    try:
        for ws in wb.worksheets:
            for row_idx in range(1, min(ws.max_row, 12) + 1):
                values = row_values(ws, row_idx, min(ws.max_column, 12))
                for idx, value in enumerate(values):
                    if "税款所属期" in value or "期间" in value:
                        neighbors = values[idx : idx + 3]
                        for neighbor in neighbors:
                            period = format_period(neighbor)
                            if period:
                                return period
                joined = " ".join(values)
                period = format_period(joined)
                if period:
                    return period
    finally:
        wb.close()
    return format_period(path.name)


def cents(value: Decimal | str) -> int:
    return int((money(value) * 100).to_integral_value(rounding=ROUND_HALF_UP))


def find_invoice_no(*values: str) -> str:
    for value in values:
        match = INVOICE_NO_RE.search(value or "")
        if match:
            return match.group(0)
    return ""


def compact_vendor(name: str) -> str:
    value = text(name)
    for token in (
        "有限公司",
        "有限责任公司",
        "股份有限公司",
        "分公司",
        "公司",
        "（普通合伙）",
        "(普通合伙)",
    ):
        value = value.replace(token, "")
    return re.sub(r"\s+", "", value)


def ratio(part: int, total: int) -> float:
    return round(part / total, 4) if total else 0


@dataclass
class InvoiceRecord:
    uid: str
    source_sheet: str
    row: int
    invoice_no: str
    vendor: str
    vendor_key: str
    date: str
    amount: Decimal
    tax: Decimal
    invoice_type: str


@dataclass
class LedgerRecord:
    uid: str
    source_sheet: str
    row: int
    voucher: str
    date: str
    summary: str
    debit: Decimal
    credit: Decimal
    tax: Decimal
    subject: str
    category: str
    invoice_no: str
    evidence_type: str
    auxiliary_invoice_no: str


def row_values(ws, row_idx: int, max_col: int | None = None) -> list[str]:
    last_col = max_col or ws.max_column
    return [text(ws.cell(row_idx, col_idx).value) for col_idx in range(1, last_col + 1)]


def find_header(ws, required_any: Iterable[str], max_scan_rows: int = 25):
    required = tuple(required_any)
    for row_idx in range(1, min(ws.max_row, max_scan_rows) + 1):
        values = row_values(ws, row_idx)
        joined = "|".join(values)
        if any(token in joined for token in required):
            return row_idx, {value: idx + 1 for idx, value in enumerate(values) if value}
    return None, {}


def pick_col(header: dict[str, int], candidates: Iterable[str]) -> int | None:
    for candidate in candidates:
        for key, idx in header.items():
            if candidate == key:
                return idx
    for candidate in candidates:
        for key, idx in header.items():
            if candidate in key:
                return idx
    return None


def is_certification_invoice_sheet(sheet_name: str) -> bool:
    return re.sub(r"\s+", "", text(sheet_name)) == "发票"


def read_certification(path: Path) -> list[InvoiceRecord]:
    wb = open_excel_workbook(path, data_only=True, read_only=True)
    invoices: list[InvoiceRecord] = []
    invoice_no_cols = ("数电发票号码", "发票号码", "代扣代缴完税凭证号", "海关缴款书号码")
    vendor_cols = ("销售方纳税人名称", "销方名称", "供应商", "被扣缴人纳税人名称")
    tax_cols = ("有效抵扣税额", "税额", "实缴金额", "税款金额", "可加计扣除税额", "本期加计扣除税额")
    amount_cols = ("金额", "计税金额", "税款金额")
    date_cols = ("开票日期", "填发日期", "勾选时间")
    type_cols = ("票种标签", "票种")

    try:
        for ws in wb.worksheets:
            if not is_certification_invoice_sheet(ws.title):
                continue
            header_row, header = find_header(ws, invoice_no_cols + tax_cols)
            if not header_row:
                continue
            no_col = pick_col(header, invoice_no_cols)
            tax_col = pick_col(header, tax_cols)
            if not tax_col:
                continue
            vendor_col = pick_col(header, vendor_cols)
            amount_col = pick_col(header, amount_cols)
            date_col = pick_col(header, date_cols)
            type_col = pick_col(header, type_cols)

            for row_idx in range(header_row + 1, ws.max_row + 1):
                marker = text(ws.cell(row_idx, 1).value)
                if not marker or marker == "合计":
                    continue
                tax = money(ws.cell(row_idx, tax_col).value)
                if tax == 0:
                    continue
                invoice_no = find_invoice_no(text(ws.cell(row_idx, no_col).value)) if no_col else ""
                if not invoice_no and no_col:
                    invoice_no = text(ws.cell(row_idx, no_col).value)
                vendor = text(ws.cell(row_idx, vendor_col).value) if vendor_col else ""
                invoice_type = text(ws.cell(row_idx, type_col).value) if type_col else ws.title
                invoices.append(
                    InvoiceRecord(
                        uid=f"I{len(invoices) + 1}",
                        source_sheet=ws.title,
                        row=row_idx,
                        invoice_no=invoice_no,
                        vendor=vendor,
                        vendor_key=compact_vendor(vendor),
                        date=text(ws.cell(row_idx, date_col).value) if date_col else "",
                        amount=money(ws.cell(row_idx, amount_col).value) if amount_col else Decimal("0.00"),
                        tax=tax,
                        invoice_type=invoice_type,
                    )
                )
    finally:
        wb.close()
    if not invoices:
        raise ValueError("认证清单中未找到可读取的“发票”Sheet，请确认上传的是包含发票Sheet的认证清单。")
    return invoices


def detect_ledger_columns(ws):
    best = None
    for row_idx in range(1, min(ws.max_row, 18) + 1):
        current = row_values(ws, row_idx)
        next_row = row_values(ws, row_idx + 1) if row_idx < ws.max_row else ["" for _ in current]
        combined = [f"{a}{b}" for a, b in zip(current, next_row)]
        joined = "|".join(combined)
        if "摘要" not in joined or "凭证" not in joined:
            continue
        summary_col = next((idx + 1 for idx, value in enumerate(combined) if "摘要" in value), None)
        voucher_col = next((idx + 1 for idx, value in enumerate(combined) if "凭证" in value), None)
        debit_col = next((idx + 1 for idx, value in enumerate(combined) if "借方" in value and "金额" in value), None)
        credit_col = next((idx + 1 for idx, value in enumerate(combined) if "贷方" in value and "金额" in value), None)
        month_col = next((idx + 1 for idx, value in enumerate(combined) if value == "月" or value.endswith("月")), None)
        day_col = next((idx + 1 for idx, value in enumerate(combined) if value == "日" or value.endswith("日")), None)
        if summary_col and (debit_col or credit_col):
            best = {
                "header_row": row_idx,
                "data_start": row_idx + 2 if any(value == "金额" for value in next_row) else row_idx + 1,
                "summary_col": summary_col,
                "voucher_col": voucher_col,
                "debit_col": debit_col,
                "credit_col": credit_col,
                "month_col": month_col,
                "day_col": day_col,
            }
            break
    return best


def detect_invoice_no_column(ws, start_row: int, excluded_cols: set[int]) -> int | None:
    scores = Counter()
    for col_idx in range(1, ws.max_column + 1):
        if col_idx in excluded_cols:
            continue
        for row_idx in range(start_row, min(ws.max_row, start_row + 160)):
            if find_invoice_no(text(ws.cell(row_idx, col_idx).value)):
                scores[col_idx] += 1
    if not scores:
        return None
    col, score = scores.most_common(1)[0]
    return col if score >= 2 else None


def read_ledger(path: Path) -> list[LedgerRecord]:
    wb = open_excel_workbook(path, data_only=True, read_only=True)
    records: list[LedgerRecord] = []

    try:
        for ws in wb.worksheets:
            cols = detect_ledger_columns(ws)
            if not cols:
                continue
            excluded = {value for key, value in cols.items() if key.endswith("_col") and value}
            helper_no_col = detect_invoice_no_column(ws, cols["data_start"], excluded)

            for row_idx in range(cols["data_start"], ws.max_row + 1):
                summary = text(ws.cell(row_idx, cols["summary_col"]).value)
                debit = money(ws.cell(row_idx, cols["debit_col"]).value) if cols["debit_col"] else Decimal("0.00")
                credit = money(ws.cell(row_idx, cols["credit_col"]).value) if cols["credit_col"] else Decimal("0.00")
                tax = debit if debit != 0 else credit
                if not summary and tax == 0:
                    continue
                if "本期合计" in summary or "本年累计" in summary or "结转待抵扣" in summary or summary == "合计":
                    continue
                voucher = text(ws.cell(row_idx, cols["voucher_col"]).value) if cols["voucher_col"] else ""
                month = text(ws.cell(row_idx, cols["month_col"]).value) if cols["month_col"] else ""
                day = text(ws.cell(row_idx, cols["day_col"]).value) if cols["day_col"] else ""
                date = f"{month.zfill(2)}-{day.zfill(2)}" if month and day else ""
                helper_no = text(ws.cell(row_idx, helper_no_col).value) if helper_no_col else ""
                invoice_no = find_invoice_no(summary)
                auxiliary_invoice_no = find_invoice_no(helper_no)
                records.append(
                    LedgerRecord(
                        uid=f"L{len(records) + 1}",
                        source_sheet=ws.title,
                        row=row_idx,
                        voucher=voucher,
                        date=date,
                        summary=summary,
                        debit=debit,
                        credit=credit,
                        tax=tax,
                        subject="",
                        category="",
                        invoice_no=invoice_no,
                        evidence_type="主账页",
                        auxiliary_invoice_no=auxiliary_invoice_no,
                    )
                )
    finally:
        wb.close()
    return records


def subset_sum_ids(items, target: int, min_len: int = 1, max_items: int = 40, max_states: int = 80000):
    usable = [(uid, amount) for uid, amount in items if 0 < amount <= target]
    usable.sort(key=lambda item: item[1], reverse=True)
    if len(usable) > max_items:
        usable = usable[:max_items]
    states = {0: ()}
    for uid, amount in usable:
        additions = {}
        for total, ids in list(states.items()):
            new_total = total + amount
            if new_total > target or new_total in states or new_total in additions:
                continue
            new_ids = ids + (uid,)
            if new_total == target and len(new_ids) >= min_len:
                return list(new_ids)
            additions[new_total] = new_ids
            if len(states) + len(additions) > max_states:
                break
        states.update(additions)
        if len(states) > max_states:
            break
    return []


def subset_sum_solutions(items, target: int, min_len: int = 1, max_items: int = 34, max_solutions: int = 2, max_nodes: int = 120000):
    usable = [(uid, amount) for uid, amount in items if 0 < amount <= target]
    usable.sort(key=lambda item: item[1], reverse=True)
    if len(usable) > max_items:
        usable = usable[:max_items]
    suffix = [0] * (len(usable) + 1)
    for idx in range(len(usable) - 1, -1, -1):
        suffix[idx] = suffix[idx + 1] + usable[idx][1]

    solutions = []
    visited = 0

    def dfs(start: int, total: int, picked: tuple[str, ...]):
        nonlocal visited
        if len(solutions) >= max_solutions or visited >= max_nodes:
            return
        visited += 1
        if total == target:
            if len(picked) >= min_len:
                solutions.append(list(picked))
            return
        if total > target or start >= len(usable):
            return
        if total + suffix[start] < target:
            return
        for idx in range(start, len(usable)):
            uid, amount = usable[idx]
            new_total = total + amount
            if new_total > target:
                continue
            dfs(idx + 1, new_total, picked + (uid,))
            if len(solutions) >= max_solutions or visited >= max_nodes:
                return

    dfs(0, 0, ())
    return solutions


def unique_subset_sum(items, target: int, min_len: int = 1, max_items: int = 34):
    solutions = subset_sum_solutions(items, target, min_len=min_len, max_items=max_items, max_solutions=2)
    return solutions[0] if len(solutions) == 1 else []


def ledger_summary_bucket(summary: str) -> str:
    value = text(summary)
    if "结算采购入库单" in value or "采购入库" in value:
        return "结算采购入库单"
    if "进项税" in value and not any(token in value for token in ("客票", "航空", "铁路", "行程")):
        return "进项税摘要"
    return ""


def build_match(group_id, invoices, ledgers, status, method, confidence, reason, review_required=False):
    invoice_tax = sum((inv.tax for inv in invoices), Decimal("0.00"))
    ledger_tax = sum((line.tax for line in ledgers), Decimal("0.00"))
    return {
        "group_id": group_id,
        "invoice_uids": [inv.uid for inv in invoices],
        "ledger_uids": [line.uid for line in ledgers],
        "invoice_count": len(invoices),
        "ledger_count": len(ledgers),
        "invoice_tax": str(invoice_tax),
        "ledger_tax": str(ledger_tax),
        "diff": str((invoice_tax - ledger_tax).quantize(Decimal("0.01"))),
        "status": status,
        "method": method,
        "confidence": confidence,
        "reason": reason,
        "review_required": review_required,
        "decision": "候选复核" if review_required else "自动确认",
        "voucher": " / ".join(sorted({line.voucher for line in ledgers if line.voucher})) or "-",
        "ledger_summary": " | ".join(line.summary for line in ledgers[:3]),
        "ledger_source": " / ".join(sorted({line.source_sheet for line in ledgers})),
    }


def run_matching(invoices: list[InvoiceRecord], ledgers: list[LedgerRecord]):
    invoice_by_uid = {inv.uid: inv for inv in invoices}
    ledger_by_uid = {line.uid: line for line in ledgers}
    unused_invoices = set(invoice_by_uid)
    unused_ledgers = {line.uid for line in ledgers if line.tax != 0}
    matches = []

    def add_match(inv_ids, led_ids, status, method, confidence, reason, review_required=False):
        group_id = f"M{len(matches) + 1}"
        invs = [invoice_by_uid[uid] for uid in inv_ids]
        lines = [ledger_by_uid[uid] for uid in led_ids]
        matches.append(build_match(group_id, invs, lines, status, method, confidence, reason, review_required))
        unused_invoices.difference_update(inv_ids)
        unused_ledgers.difference_update(led_ids)

    def current_tax_counts():
        return (
            Counter(cents(invoice_by_uid[uid].tax) for uid in unused_invoices),
            Counter(cents(ledger_by_uid[uid].tax) for uid in unused_ledgers),
        )

    def stable_invoice_items():
        invoice_tax_count, ledger_tax_count = current_tax_counts()
        items = []
        for uid in unused_invoices:
            tax = cents(invoice_by_uid[uid].tax)
            if invoice_tax_count[tax] == 1 and ledger_tax_count[tax] <= 1:
                items.append((uid, tax))
        return items

    # Step 1: one invoice to one ledger line by unique tax amount.
    changed = True
    while changed:
        changed = False
        invoice_tax_count = Counter(cents(invoice_by_uid[uid].tax) for uid in unused_invoices)
        ledger_tax_count = Counter(cents(ledger_by_uid[uid].tax) for uid in unused_ledgers)
        for inv_uid in list(unused_invoices):
            tax = cents(invoice_by_uid[inv_uid].tax)
            if invoice_tax_count[tax] == 1 and ledger_tax_count[tax] == 1:
                ledger_uid = next(uid for uid in unused_ledgers if cents(ledger_by_uid[uid].tax) == tax)
                add_match([inv_uid], [ledger_uid], "税额唯一匹配", "单笔税额", 88, "认证清单税额与明细账税额在剩余数据中均唯一")
                changed = True
                break

    # Step 2: summary invoice number evidence, mainly rows like "进项税+发票号".
    ledger_by_no = defaultdict(list)
    for uid in unused_ledgers:
        line = ledger_by_uid[uid]
        if line.invoice_no:
            ledger_by_no[line.invoice_no].append(line)
    for inv in list(invoice_by_uid.values()):
        if inv.uid not in unused_invoices or not inv.invoice_no:
            continue
        candidates = [line for line in ledger_by_no.get(inv.invoice_no, []) if line.uid in unused_ledgers and line.tax == inv.tax]
        if candidates:
            picked = candidates[0]
            add_match([inv.uid], [picked.uid], "摘要号码匹配", "税额+摘要发票号", 96, "税额一致，且发票号码出现在明细账摘要中")

    # Step 3: auxiliary invoice number evidence that points back to a main ledger row.
    ledger_by_aux_no = defaultdict(list)
    for uid in unused_ledgers:
        line = ledger_by_uid[uid]
        if line.auxiliary_invoice_no:
            ledger_by_aux_no[line.auxiliary_invoice_no].append(line)
    for inv in list(invoice_by_uid.values()):
        if inv.uid not in unused_invoices or not inv.invoice_no:
            continue
        candidates = [line for line in ledger_by_aux_no.get(inv.invoice_no, []) if line.uid in unused_ledgers and line.tax == inv.tax]
        if candidates:
            picked = candidates[0]
            add_match([inv.uid], [picked.uid], "辅助映射匹配", "税额+辅助列发票号", 90, "税额一致，辅助映射指向主明细账行，导出保留主账摘要")

    # Step 4: same-summary batch amount matching. This handles duplicate tax
    # amounts in routine purchase settlement rows where both sides contain the
    # same number of identical amounts, but no invoice number evidence exists.
    changed = True
    while changed:
        changed = False
        invoice_by_tax = defaultdict(list)
        for uid in unused_invoices:
            invoice_by_tax[cents(invoice_by_uid[uid].tax)].append(uid)
        bucket_ledger = defaultdict(lambda: defaultdict(list))
        for uid in unused_ledgers:
            line = ledger_by_uid[uid]
            bucket = ledger_summary_bucket(line.summary)
            if bucket:
                bucket_ledger[bucket][cents(line.tax)].append(uid)
        for bucket, ledger_tax_map in bucket_ledger.items():
            for tax, ledger_ids in ledger_tax_map.items():
                inv_ids = invoice_by_tax.get(tax, [])
                if not inv_ids or len(inv_ids) < len(ledger_ids):
                    continue
                if len(ledger_ids) == 1 and len(inv_ids) == 1:
                    continue
                for ledger_uid, inv_uid in zip(sorted(ledger_ids), sorted(inv_ids[: len(ledger_ids)])):
                    add_match([inv_uid], [ledger_uid], "同摘要批量匹配", bucket, 78, f"{bucket} 中相同税额的发票数量与明细账数量可一一配对")
                    changed = True
                break
            if changed:
                break

    # Step 5: same vendor invoices combined into one ledger line.
    changed = True
    while changed:
        changed = False
        vendor_groups = defaultdict(list)
        for uid in unused_invoices:
            vendor_groups[invoice_by_uid[uid].vendor_key].append(uid)
        for ledger_uid in sorted(list(unused_ledgers), key=lambda uid: cents(ledger_by_uid[uid].tax), reverse=True):
            target = cents(ledger_by_uid[ledger_uid].tax)
            if target <= 0:
                continue
            for vendor_key, inv_ids in vendor_groups.items():
                if len(inv_ids) < 2:
                    continue
                items = [(uid, cents(invoice_by_uid[uid].tax)) for uid in inv_ids if uid in unused_invoices]
                found = unique_subset_sum(items, target, min_len=2, max_items=28)
                if found:
                    vendor = invoice_by_uid[found[0]].vendor or vendor_key
                    add_match(found, [ledger_uid], "同销方合并匹配", "同销售方合并税额", 84, f"同一销售方 {vendor} 的 {len(found)} 张发票税额合计等于该明细账税额")
                    changed = True
                    break
            if changed:
                break

    # Step 6: one invoice split into multiple ledger lines, first constrained by voucher.
    changed = True
    while changed:
        changed = False
        voucher_groups = defaultdict(list)
        for uid in unused_ledgers:
            voucher = ledger_by_uid[uid].voucher
            if voucher and voucher != "-":
                voucher_groups[voucher].append(uid)
        for inv_uid in sorted(list(unused_invoices), key=lambda uid: cents(invoice_by_uid[uid].tax), reverse=True):
            target = cents(invoice_by_uid[inv_uid].tax)
            for voucher, ledger_ids in voucher_groups.items():
                if len(ledger_ids) < 2:
                    continue
                items = [(uid, cents(ledger_by_uid[uid].tax)) for uid in ledger_ids if uid in unused_ledgers]
                found = unique_subset_sum(items, target, min_len=2, max_items=28)
                if found:
                    add_match([inv_uid], found, "同凭证拆分匹配", "单票拆分到同一凭证", 80, f"该发票税额等于凭证 {voucher} 内 {len(found)} 条明细税额合计")
                    changed = True
                    break
            if changed:
                break

    # Step 7: constrained cross-vendor subset sum for merged posting. It only uses
    # non-repeating tax amounts; broad free-form combinations become review candidates.
    changed = True
    while changed:
        changed = False
        items_all = stable_invoice_items()
        if not items_all:
            break
        for ledger_uid in sorted(list(unused_ledgers), key=lambda uid: cents(ledger_by_uid[uid].tax), reverse=True):
            target = cents(ledger_by_uid[ledger_uid].tax)
            found = unique_subset_sum(items_all, target, min_len=2, max_items=30)
            if found:
                add_match(found, [ledger_uid], "候选凑数匹配", "受约束跨销售方税额组合", 58, f"{len(found)} 张低冲突剩余发票税额组合等于该明细账税额，需人工确认业务合理性", review_required=True)
                changed = True
                break

    # Step 8: weak split candidate across vouchers. Keep it as a review candidate.
    changed = True
    while changed:
        changed = False
        ledger_items = [(uid, cents(ledger_by_uid[uid].tax)) for uid in unused_ledgers]
        for inv_uid in sorted(list(unused_invoices), key=lambda uid: cents(invoice_by_uid[uid].tax), reverse=True):
            target = cents(invoice_by_uid[inv_uid].tax)
            found = unique_subset_sum(ledger_items, target, min_len=2, max_items=30)
            if found:
                add_match([inv_uid], found, "候选拆分匹配", "跨凭证单票拆分候选", 55, f"该发票税额可由 {len(found)} 条剩余明细账税额唯一凑成，但缺少同凭证约束", review_required=True)
                changed = True
                break

    for inv_uid in sorted(unused_invoices):
        add_match([inv_uid], [], "未匹配", "人工复核", 0, "税额、同销售方合并、凑数组合、拆分入账均未找到可用候选", review_required=True)

    return matches


def flatten_matches(matches, invoices: list[InvoiceRecord], ledgers: list[LedgerRecord]):
    invoice_by_uid = {inv.uid: inv for inv in invoices}
    ledger_by_uid = {line.uid: line for line in ledgers}
    invoice_order = {inv.uid: index + 1 for index, inv in enumerate(invoices)}
    rows = []
    for match in matches:
        ledgers_for_match = [ledger_by_uid[uid] for uid in match["ledger_uids"] if uid in ledger_by_uid]
        for inv_uid in match["invoice_uids"]:
            inv = invoice_by_uid[inv_uid]
            rows.append(
                {
                    "group_id": match["group_id"],
                    "invoice_uid": inv.uid,
                    "invoice_order": invoice_order.get(inv.uid, 0),
                    "invoice_source_sheet": inv.source_sheet,
                    "invoice_row": inv.row,
                    "invoice_no": inv.invoice_no,
                    "vendor": inv.vendor,
                    "invoice_date": inv.date,
                    "invoice_type": inv.invoice_type,
                    "amount": str(inv.amount),
                    "tax": str(inv.tax),
                    "status": match["status"],
                    "method": match["method"],
                    "confidence": match["confidence"],
                    "reason": match["reason"],
                    "review_required": match["review_required"],
                    "decision": match["decision"],
                    "invoice_count": match["invoice_count"],
                    "ledger_count": match["ledger_count"],
                    "voucher": match["voucher"],
                    "ledger_tax": match["ledger_tax"],
                    "diff": match["diff"],
                    "ledger_summary": match["ledger_summary"],
                    "ledger_source": match["ledger_source"],
                    "ledger_rows": ", ".join(f"{line.source_sheet}!{line.row}" for line in ledgers_for_match),
                }
            )
    rows.sort(key=lambda row: row["invoice_order"])
    return rows


def build_summary(matches, invoices, ledgers):
    total = len(invoices)
    matched_invoice_uids = {uid for m in matches if m["status"] != "未匹配" and not m["review_required"] for uid in m["invoice_uids"]}
    review_invoice_uids = {uid for m in matches if m["review_required"] or m["status"] == "未匹配" for uid in m["invoice_uids"]}
    candidate_invoice_uids = {uid for m in matches if m["review_required"] and m["status"] != "未匹配" for uid in m["invoice_uids"]}
    status_counter = Counter()
    for match in matches:
        for _ in match["invoice_uids"]:
            status_counter[match["status"]] += 1
    invoice_tax_count = Counter(cents(inv.tax) for inv in invoices)
    ledger_tax_count = Counter(cents(line.tax) for line in ledgers if line.tax != 0)
    duplicate_tax_invoice_count = sum(1 for inv in invoices if invoice_tax_count[cents(inv.tax)] > 1)
    conflicted_tax_invoice_count = sum(
        1
        for inv in invoices
        if invoice_tax_count[cents(inv.tax)] > 1 or ledger_tax_count[cents(inv.tax)] > 1
    )
    return {
        "invoice_count": total,
        "ledger_line_count": len(ledgers),
        "matched_count": len(matched_invoice_uids),
        "review_count": len(review_invoice_uids),
        "candidate_count": len(candidate_invoice_uids),
        "auto_match_rate": ratio(len(matched_invoice_uids), total),
        "rework_rate": ratio(len(review_invoice_uids), total),
        "status_counts": dict(status_counter),
        "group_count": len(matches),
        "combo_group_count": sum(1 for m in matches if m["invoice_count"] > 1 or m["ledger_count"] > 1),
        "split_group_count": sum(1 for m in matches if m["ledger_count"] > 1),
        "unmatched_count": status_counter.get("未匹配", 0),
        "duplicate_tax_invoice_count": duplicate_tax_invoice_count,
        "conflicted_tax_invoice_count": conflicted_tax_invoice_count,
    }


def export_result_xlsx(report: dict) -> Path:
    OUTPUT_DIR.mkdir(exist_ok=True)
    output_path = OUTPUT_DIR / f"match_result_{int(time.time())}.xlsx"
    wb = Workbook()
    ws = wb.active
    ws.title = "匹配概览"
    summary = report["summary"]
    overview = [
        ["指标", "数值"],
        ["认证清单发票数", summary["invoice_count"]],
        ["明细账行数", summary["ledger_line_count"]],
        ["已匹配发票数", summary["matched_count"]],
        ["需人工复核", summary["review_count"]],
        ["自动可确定率", summary["auto_match_rate"]],
        ["预计返工率", summary["rework_rate"]],
        ["组合/拆分匹配组", summary["combo_group_count"]],
    ]
    for row in overview:
        ws.append(row)
    ws["A1"].font = ws["B1"].font = Font(bold=True, color="FFFFFF")
    ws["A1"].fill = ws["B1"].fill = PatternFill("solid", fgColor="12685F")
    ws["B6"].number_format = "0.00%"
    ws["B7"].number_format = "0.00%"

    detail = wb.create_sheet("匹配明细")
    headers = [
        "认证序号",
        "认证来源Sheet",
        "认证清单行号",
        "匹配组",
        "状态",
        "方法",
        "置信度",
        "处理结论",
        "需复核",
        "发票号码",
        "销售方",
        "开票日期",
        "发票税额",
        "凭证号",
        "账务税额",
        "差额",
        "账务来源",
        "账务行",
        "匹配原因",
        "账务摘要",
    ]
    detail.append(headers)
    for row in report["matches"]:
        detail.append(
            [
                row["invoice_order"],
                row["invoice_source_sheet"],
                row["invoice_row"],
                row["group_id"],
                row["status"],
                row["method"],
                row["confidence"],
                row["decision"],
                "是" if row["review_required"] else "否",
                row["invoice_no"],
                row["vendor"],
                row["invoice_date"],
                float(row["tax"]),
                row["voucher"],
                float(row["ledger_tax"] or 0),
                float(row["diff"] or 0),
                row["ledger_source"],
                row["ledger_rows"],
                row["reason"],
                row["ledger_summary"],
            ]
        )
    review = wb.create_sheet("人工复核")
    review.append(headers)
    for row in report["matches"]:
        if row["review_required"] or row["status"] == "未匹配":
            review.append(
                [
                    row["invoice_order"],
                    row["invoice_source_sheet"],
                    row["invoice_row"],
                    row["group_id"],
                    row["status"],
                    row["method"],
                    row["confidence"],
                    row["decision"],
                    "是",
                    row["invoice_no"],
                    row["vendor"],
                    row["invoice_date"],
                    float(row["tax"]),
                    row["voucher"],
                    float(row["ledger_tax"] or 0),
                    float(row["diff"] or 0),
                    row["ledger_source"],
                    row["ledger_rows"],
                    row["reason"],
                    row["ledger_summary"],
                ]
            )

    for sheet in wb.worksheets:
        for cell in sheet[1]:
            cell.font = Font(bold=True, color="FFFFFF")
            cell.fill = PatternFill("solid", fgColor="12685F")
            cell.alignment = Alignment(horizontal="center")
        sheet.freeze_panes = "A2"
        for col in range(1, sheet.max_column + 1):
            sheet.column_dimensions[get_column_letter(col)].width = min(36, max(12, len(text(sheet.cell(1, col).value)) + 4))
    wb.save(output_path)
    return output_path


def match_files(cert_path: Path, ledger_path: Path) -> dict:
    period = detect_certification_period(cert_path)
    invoices = read_certification(cert_path)
    ledgers = read_ledger(ledger_path)
    matches = run_matching(invoices, ledgers)
    flat = flatten_matches(matches, invoices, ledgers)
    report = {
        "summary": build_summary(matches, invoices, ledgers),
        "matches": flat,
        "groups": matches,
        "period": period,
        "source_files": {"certification": str(cert_path), "ledger": str(ledger_path)},
    }
    report["summary"]["period"] = period
    output_path = export_result_xlsx(report)
    report["download_url"] = f"/download/{output_path.name}"
    report["output_path"] = str(output_path)
    return json.loads(json.dumps(report, ensure_ascii=False))

from __future__ import annotations

from collections import Counter, defaultdict
from decimal import Decimal
from pathlib import Path

from matcher_engine import read_certification, read_ledger, cents, find_invoice_no, money, text
from openpyxl import load_workbook


CERT = Path(r"D:\月份底稿\2026年\202603\202603\202603爱尔泰\增值税抵扣发票明细.xlsx")
LEDGER = Path(r"D:\月份底稿\2026年\202603\202603\202603爱尔泰\待认证进项税额明细账.XLSX")


def main():
    cert = read_certification(CERT)
    ledger = [line for line in read_ledger(LEDGER) if line.evidence_type == "主账页" and line.tax != 0]
    print("cert", len(cert), sum((i.tax for i in cert), Decimal("0.00")))
    print("ledger main", len(ledger), sum((l.tax for l in ledger), Decimal("0.00")))
    print("ledger by summary")
    for name, rows in {
        "结算采购入库单": [l for l in ledger if "结算采购入库单" in l.summary],
        "进项税": [l for l in ledger if "进项税" in l.summary],
        "other": [l for l in ledger if "结算采购入库单" not in l.summary and "进项税" not in l.summary],
    }.items():
        print(name, len(rows), sum((l.tax for l in rows), Decimal("0.00")))

    inv_by_no = {i.invoice_no: i for i in cert if i.invoice_no}
    matched_invoice_uids = set()
    matched_ledger_uids = set()

    by_no = defaultdict(list)
    for line in ledger:
        if line.invoice_no:
            by_no[line.invoice_no].append(line)

    strong = []
    for inv in cert:
        candidates = [line for line in by_no.get(inv.invoice_no, []) if line.tax == inv.tax]
        if candidates:
            strong.append((inv, candidates[0]))
            matched_invoice_uids.add(inv.uid)
            matched_ledger_uids.add(candidates[0].uid)
    print("strong by invoice no", len(strong), sum((i.tax for i, _ in strong), Decimal("0.00")))
    print(Counter("结算" if "结算采购入库单" in l.summary else "进项税" if "进项税" in l.summary else "other" for _, l in strong))

    remaining_inv = [i for i in cert if i.uid not in matched_invoice_uids]
    remaining_led = [l for l in ledger if l.uid not in matched_ledger_uids]
    print("remaining after no", len(remaining_inv), sum((i.tax for i in remaining_inv), Decimal("0.00")), len(remaining_led), sum((l.tax for l in remaining_led), Decimal("0.00")))

    inv_tax_count = Counter(cents(i.tax) for i in remaining_inv)
    led_tax_count = Counter(cents(l.tax) for l in remaining_led)
    unique = []
    used_inv = set()
    used_led = set()
    for inv in remaining_inv:
        tax = cents(inv.tax)
        if inv_tax_count[tax] == 1 and led_tax_count[tax] == 1:
            line = next(l for l in remaining_led if cents(l.tax) == tax)
            unique.append((inv, line))
            used_inv.add(inv.uid)
            used_led.add(line.uid)
    print("unique tax after no", len(unique), sum((i.tax for i, _ in unique), Decimal("0.00")))
    print(Counter("结算" if "结算采购入库单" in l.summary else "进项税" if "进项税" in l.summary else "other" for _, l in unique))
    remaining_inv2 = [i for i in remaining_inv if i.uid not in used_inv]
    remaining_led2 = [l for l in remaining_led if l.uid not in used_led]
    print("remaining after unique", len(remaining_inv2), sum((i.tax for i in remaining_inv2), Decimal("0.00")), len(remaining_led2), sum((l.tax for l in remaining_led2), Decimal("0.00")))
    print("remaining ledger summaries")
    for line in remaining_led2:
        print(line.row, line.tax, line.summary, line.invoice_no)


if __name__ == "__main__":
    main()

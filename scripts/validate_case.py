"""Reconcile the published CSV case against the recorded QA baseline.

No names/contact details are printed. This is a data-level check, not a
Power BI runtime check or a certification of data provenance.
"""
import csv
import json
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BASE = json.loads((ROOT / "06_Validation/QA_results.json").read_text())
tables = {}
for name, expected in BASE["row_counts"].items():
    with (ROOT / "01_Data_CSV" / (name + ".csv")).open(
        encoding="utf-8-sig", newline=""
    ) as f:
        rows = list(csv.DictReader(f))
    assert len(rows) == expected, f"{name}: row count"
    tables[name] = rows

def number(row, field):
    return Decimal(row[field])

def total(table, field):
    return sum((number(r, field) for r in tables[table]), Decimal(0))

def close(a, b):
    return abs(a - b) <= Decimal("0.02")

checks = {}
for name in BASE["checks"]:
    if name.endswith(" missing") and " -> " in name:
        left, right = name.removesuffix(" missing").split(" -> ")
        lt, lk = left.split(".")
        rt, rk = right.split(".")
        allowed = {r[rk] for r in tables[rt]}
        checks[name] = sum(r[lk] not in allowed for r in tables[lt])
    elif " unique " in name:
        table, field = name.split(" unique ")
        values = [r[field] for r in tables[table]]
        checks[name] = all(values) and len(values) == len(set(values))

checks["Revenue minus COGS equals GP"] = all(
    close(number(r,"RevenueRUB") - number(r,"COGSRUB"), number(r,"GrossProfitRUB"))
    for r in tables["FactSales"]
)
checks["Invoice balance identity"] = all(
    close(number(r,"RevenueRUB") - number(r,"PaymentsRUB"), number(r,"OpenBalanceRUB"))
    for r in tables["FactInvoiceBalance"]
)
checks["Sales revenue equals invoice revenue"] = close(
    total("FactSales","RevenueRUB"), total("FactInvoiceBalance","RevenueRUB"))
checks["Payments equal invoice payments"] = close(
    total("FactPayments","PaymentAmountRUB"), total("FactInvoiceBalance","PaymentsRUB"))
assert checks == BASE["checks"], "Recorded key or reconciliation checks differ"
for name, expected in BASE["totals_RUB"].items():
    table, field = name.split(".")
    assert close(total(table, field), Decimal(expected)), f"Total differs: {name}"

# Reconcile per invoice as well as overall, without disclosing record details.
payments = {}
for r in tables["FactPayments"]:
    key = r["InvoiceID"]
    payments[key] = payments.get(key, Decimal(0)) + number(r,"PaymentAmountRUB")
sales = {r["InvoiceID"]: r for r in tables["FactSales"]}
for r in tables["FactInvoiceBalance"]:
    key = r["InvoiceID"]
    assert key in sales, "Invoice missing from sales"
    assert close(number(r,"RevenueRUB"), number(sales[key],"RevenueRUB")), "Invoice revenue mismatch"
    assert close(number(r,"PaymentsRUB"), payments.get(key,Decimal(0))), "Invoice payment mismatch"

print(f"PASS: {len(tables)} tables, {sum(map(len,tables.values())):,} rows, "
      f"{len(checks)} recorded checks and {len(BASE['totals_RUB'])} totals; "
      "per-invoice revenue and payments reconciled.")

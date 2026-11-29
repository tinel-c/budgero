#!/usr/bin/env python3
"""Convert ING Home'Bank (RO) multi-line CSV exports to Budgero import CSV."""

from __future__ import annotations

import csv
import re
import sys
from pathlib import Path

RO_MONTHS = {
    "ianuarie": 1,
    "februarie": 2,
    "martie": 3,
    "aprilie": 4,
    "mai": 5,
    "iunie": 6,
    "iulie": 7,
    "august": 8,
    "septembrie": 9,
    "octombrie": 10,
    "noiembrie": 11,
    "decembrie": 12,
}

DATE_RE = re.compile(
    r"^(\d{1,2})\s+(" + "|".join(RO_MONTHS.keys()) + r")\s+(\d{4})$",
    re.IGNORECASE,
)

SKIP_PREFIXES = (
    "titular cont",
    "cnp:",
    "str.",
    "eliberat pentru",
    "sold initial",
    "sold final",
    "roxana petria",
    "alexandra ilie",
    "şef serviciu",
    "sef serviciu",
    "ing bank",
    "sucursala",
    "data,,,detalii",
)

HEADER_MARKERS = ("detalii tranzactie", "debit", "credit")


def parse_ro_date(text: str) -> str | None:
    m = DATE_RE.match(text.strip())
    if not m:
        return None
    day = int(m.group(1))
    month = RO_MONTHS[m.group(2).lower()]
    year = int(m.group(3))
    return f"{year:04d}-{month:02d}-{day:02d}"


def parse_ro_amount(text: str) -> float | None:
    raw = (text or "").strip().strip('"').replace(" ", "")
    if not raw:
        return None
    # European: 1.234,56 or 36,00
    if "," in raw:
        raw = raw.replace(".", "").replace(",", ".")
    try:
        return float(raw)
    except ValueError:
        return None


def cell(row: list[str], idx: int) -> str:
    if idx >= len(row):
        return ""
    return (row[idx] or "").strip()


def is_junk_row(row: list[str]) -> bool:
    joined = ",".join(row).lower()
    first = cell(row, 0).lower()
    if any(joined.startswith(p) or first.startswith(p) for p in SKIP_PREFIXES):
        return True
    if "detalii tranzactie" in joined and "debit" in joined:
        return True
    if not any(c.strip() for c in row):
        return True
    # Signature / footer name rows with empty date and no txn verb
    if not cell(row, 0) and not cell(row, 3) and cell(row, 1):
        return True
    return False


def extract_payee(details: list[str], first_line: str) -> str:
    for line in details:
        for prefix in (
            "Tranzactie la:",
            "Platita la:",
            "Ordonator:",
            "Beneficiar:",
            "Terminal:",
        ):
            if line.startswith(prefix):
                return line[len(prefix) :].strip() or first_line
        if line.startswith("Detalii:") and ":" in line[8:]:
            # keep searching for merchant
            continue
    # Round-up / generic types
    return first_line.strip() or "ING transaction"


def convert_file(src: Path, account_name: str, dest: Path) -> int:
    # utf-8-sig handles BOM; Home'Bank sometimes uses cp1250
    text = src.read_bytes()
    for enc in ("utf-8-sig", "utf-8", "cp1250", "latin-1"):
        try:
            content = text.decode(enc)
            break
        except UnicodeDecodeError:
            continue
    else:
        content = text.decode("latin-1", errors="replace")

    reader = csv.reader(content.splitlines())
    rows = list(reader)

    out_rows: list[dict[str, str]] = []
    current: dict | None = None

    def flush():
        nonlocal current
        if not current:
            return
        details: list[str] = current["details"]
        first = current["first"]
        debit = current.get("debit")
        credit = current.get("credit")
        if debit is None and credit is None:
            current = None
            return
        if debit is not None and credit is not None:
            # Prefer the non-zero side if both present
            if debit and not credit:
                amount = -abs(debit)
            elif credit and not debit:
                amount = abs(credit)
            else:
                amount = abs(credit) - abs(debit)
        elif debit is not None:
            amount = -abs(debit)
        else:
            amount = abs(credit or 0.0)

        payee = extract_payee(details, first)
        memo = " | ".join(details)
        out_rows.append(
            {
                "Date": current["date"],
                "Payee": payee,
                "Amount": f"{amount:.2f}",
                "Memo": memo,
                "Category": "",
                "Account": account_name,
            }
        )
        current = None

    for row in rows:
        if is_junk_row(row):
            # page break / header — keep current txn open only if continuation expected
            continue

        date = parse_ro_date(cell(row, 0))
        detail = cell(row, 3)
        debit = parse_ro_amount(cell(row, 4))
        # columns: Data,,,Detalii,Debit,,Credit,Balanta  → credit often idx 6
        credit = parse_ro_amount(cell(row, 6))
        if credit is None:
            credit = parse_ro_amount(cell(row, 5))

        if date:
            flush()
            current = {
                "date": date,
                "first": detail,
                "details": [detail] if detail else [],
                "debit": debit,
                "credit": credit,
            }
            continue

        # Continuation row
        if current is None:
            continue
        if detail:
            current["details"].append(detail)
        if debit is not None and current.get("debit") is None:
            current["debit"] = debit
        if credit is not None and current.get("credit") is None:
            current["credit"] = credit

    flush()

    dest.parent.mkdir(parents=True, exist_ok=True)
    with dest.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(
            f, fieldnames=["Date", "Payee", "Amount", "Memo", "Category", "Account"]
        )
        writer.writeheader()
        writer.writerows(out_rows)
    return len(out_rows)


def main(argv: list[str] | None = None) -> int:
    import argparse

    root = Path(__file__).resolve().parent
    p = argparse.ArgumentParser(
        description="Convert ING Home'Bank (RO) multi-line CSV exports to Budgero CSV"
    )
    p.add_argument(
        "--tinel",
        type=Path,
        help="Raw ING CSV for Cont Tinel (Constantin)",
    )
    p.add_argument(
        "--monica",
        type=Path,
        help="Raw ING CSV for Cont Monica",
    )
    p.add_argument(
        "--out-dir",
        type=Path,
        default=root / "out",
        help="Output directory for Budgero CSVs (default: bankImport/out)",
    )
    args = p.parse_args(argv)

    mapping: list[tuple[Path, str, Path]] = []
    if args.tinel:
        mapping.append(
            (
                args.tinel,
                "Cont Tinel",
                args.out_dir / "budgero_mapped_constantin_bogza.csv",
            )
        )
    if args.monica:
        mapping.append(
            (
                args.monica,
                "Cont Monica",
                args.out_dir / "budgero_mapped_monica_vlad.csv",
            )
        )

    if not mapping:
        # Auto: newest Tranzactii_*.csv pair in bankImport/ (larger → Cont Tinel).
        candidates = sorted(
            root.glob("Tranzactii_*.csv"),
            key=lambda path: path.stat().st_mtime,
            reverse=True,
        )
        if len(candidates) < 2:
            print(
                "Provide --tinel and/or --monica, or drop two Tranzactii_*.csv files "
                "in bankImport/",
                file=sys.stderr,
            )
            return 1
        a, b = candidates[0], candidates[1]
        # Heuristic: larger export is usually Cont Tinel (Constantin).
        tinel_src, monica_src = (a, b) if a.stat().st_size >= b.stat().st_size else (b, a)
        mapping = [
            (
                tinel_src,
                "Cont Tinel",
                args.out_dir / "budgero_mapped_constantin_bogza.csv",
            ),
            (
                monica_src,
                "Cont Monica",
                args.out_dir / "budgero_mapped_monica_vlad.csv",
            ),
        ]
        print(f"auto Cont Tinel  <- {tinel_src.name}")
        print(f"auto Cont Monica <- {monica_src.name}")

    for src, account, dest in mapping:
        if not src.exists():
            print(f"MISSING {src}", file=sys.stderr)
            return 1
        n = convert_file(src, account, dest)
        print(f"{src.name} -> {dest.name}: {n} transactions ({account})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

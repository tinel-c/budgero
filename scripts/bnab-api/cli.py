#!/usr/bin/env python3
"""BNAB / Budgero API CLI — auth, push, sort, cluster, apply, workspace rules.

Usage:
  python cli.py auth
  python cli.py push-add --account-id 1 --category-id 5 --date 2026-03-01 --amount -12500 --payee "Coffee"
  python cli.py cluster --input data/export.csv --out data/cluster-review.json
  python cli.py apply-clusters --review data/cluster-review.json
  python cli.py apply-clusters --review data/cluster-review.json --apply
  python cli.py rule-ensure --account "Cont Tinel" --memo-contains LIDL --category Groceries --label Groceries
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from apply import apply_plan, build_apply_plan, load_review
from client import DATA_DIR, BnabClient, load_dotenv
from cluster import (
    attach_message_ids,
    build_cluster_review,
    export_uncategorized,
    filter_txs,
    load_transactions,
    write_csv,
    write_json,
)
from workspace import apply_all_continuous_rules, ensure_memo_account_rule


def _client() -> BnabClient:
    load_dotenv()
    return BnabClient()


def cmd_auth(_: argparse.Namespace) -> int:
    c = _client()
    health = c.health()
    print("health:", json.dumps(health, indent=2))
    c.login()
    print("login: ok")
    spaces = c.list_budget_spaces()
    print("spaces:", json.dumps(spaces, indent=2))
    try:
        status = c.push_token_status()
        print("push token status:", json.dumps(status, indent=2))
    except Exception as exc:  # noqa: BLE001
        print("push token status: error:", exc)
    if c.push_token:
        try:
            info = c.push_info()
            print("push info:", json.dumps(info, indent=2))
        except Exception as exc:  # noqa: BLE001
            print("push info: error:", exc)
    else:
        print("push info: skipped (set BNAB_PUSH_TOKEN or run push-token)")
    return 0


def cmd_push_token(args: argparse.Namespace) -> int:
    c = _client()
    c.login()
    if args.status:
        print(json.dumps(c.push_token_status(), indent=2))
        return 0
    token = c.ensure_push_token(regenerate=args.regenerate)
    print("push token ready (stored in .env or data/push_token.txt)")
    print("token prefix:", token[:8] + "…")
    return 0


def cmd_push_add(args: argparse.Namespace) -> int:
    c = _client()
    import os

    budget_id = args.budget_id or int(os.environ.get("BNAB_DEFAULT_BUDGET_ID", "1"))
    account_id = args.account_id or int(os.environ.get("BNAB_DEFAULT_ACCOUNT_ID", "0"))
    category_id = args.category_id
    if category_id is None:
        category_id = int(os.environ.get("BNAB_DEFAULT_CATEGORY_ID", "0"))
    if not account_id:
        raise SystemExit("--account-id (or BNAB_DEFAULT_ACCOUNT_ID) is required")
    result = c.push_add_transaction(
        budget_id=budget_id,
        account_id=account_id,
        category_id=category_id,
        date=args.date,
        amount=args.amount,
        payee=args.payee or "",
        memo=args.memo or "",
        cleared=args.cleared,
        message_id=args.message_id,
    )
    print(json.dumps(result, indent=2))
    return 0


def cmd_push_update(args: argparse.Namespace) -> int:
    c = _client()
    fields: dict = {}
    if args.category_id is not None:
        fields["categoryId"] = args.category_id
    if args.payee is not None:
        fields["payee"] = args.payee
    if args.memo is not None:
        fields["memo"] = args.memo
    if args.amount is not None:
        fields["amount"] = args.amount
    if args.date is not None:
        fields["date"] = args.date
    if not fields:
        raise SystemExit("provide at least one field to update")
    print(json.dumps(c.push_update_by_ref(args.message_id, fields), indent=2))
    return 0


def cmd_push_delete(args: argparse.Namespace) -> int:
    c = _client()
    print(json.dumps(c.push_delete_by_ref(args.message_id), indent=2))
    return 0


def cmd_queue(args: argparse.Namespace) -> int:
    c = _client()
    c.login()
    if args.stats:
        print(json.dumps(c.queue_stats(), indent=2))
        return 0
    if args.ack:
        print(json.dumps(c.ack_queue_item(args.ack), indent=2))
        return 0
    print(json.dumps(c.get_queue(space_id=args.space_id), indent=2))
    return 0


def cmd_blob(args: argparse.Namespace) -> int:
    c = _client()
    c.login()
    dest = Path(args.out) if args.out else DATA_DIR / f"blob-{args.space_id}.bin"
    path = c.download_blob(args.space_id, dest)
    print(f"wrote encrypted blob ({path.stat().st_size} bytes) → {path}")
    print(
        "Note: this file is still E2E-encrypted. Decrypt with the Budgero app / "
        "@budgero/core workspace crypto, or use a CSV export for cluster/sort."
    )
    return 0


def _load_rows(args: argparse.Namespace):
    path = Path(args.input)
    rows = load_transactions(path)
    attach_message_ids(rows, BnabClient.load_message_log())
    return filter_txs(
        rows,
        account=args.account,
        month=args.month,
        payee=args.payee,
        amount_min=args.amount_min,
        amount_max=args.amount_max,
        uncategorized_only=getattr(args, "uncategorized", False),
    )


def cmd_sort(args: argparse.Namespace) -> int:
    rows = _load_rows(args)
    # Default sort: date desc, amount asc
    rows.sort(key=lambda t: (t.date or "", t.amount, t.payee), reverse=bool(args.desc))
    payload = [
        {
            "date": t.date,
            "payee": t.payee,
            "memo": t.memo,
            "amount": t.amount,
            "amount_currency": round(t.amount / 1000, 3),
            "account": t.account_name or t.account_id,
            "category": t.category_name,
            "id": t.id,
            "message_id": t.message_id,
        }
        for t in rows
    ]
    if args.out:
        out = Path(args.out)
        if out.suffix.lower() == ".json":
            write_json(out, payload)
        else:
            write_csv(out, payload)
        print(f"wrote {len(payload)} rows → {out}")
    else:
        # Compact table
        print(f"{'date':10} {'amount':>12} {'category':20} {'payee'}")
        for r in payload[: args.limit]:
            print(
                f"{r['date'][:10]:10} {r['amount_currency']:>12.2f} "
                f"{(r['category'] or '')[:20]:20} {r['payee'][:40]}"
            )
        if len(payload) > args.limit:
            print(f"… {len(payload) - args.limit} more (use --out or --limit)")
    return 0


def cmd_export_uncategorized(args: argparse.Namespace) -> int:
    args.uncategorized = True
    rows = _load_rows(args)
    data = export_uncategorized(rows)
    out = Path(args.out) if args.out else DATA_DIR / "uncategorized.json"
    if out.suffix.lower() == ".csv":
        write_csv(out, data)
    else:
        write_json(out, data)
    print(f"wrote {len(data)} uncategorized → {out}")
    return 0


def cmd_cluster(args: argparse.Namespace) -> int:
    path = Path(args.input)
    rows = load_transactions(path)
    attach_message_ids(rows, BnabClient.load_message_log())
    rows = filter_txs(
        rows,
        account=args.account,
        month=args.month,
        payee=args.payee,
        amount_min=args.amount_min,
        amount_max=args.amount_max,
    )
    review = build_cluster_review(rows)
    out = Path(args.out) if args.out else DATA_DIR / "cluster-review.json"
    write_json(out, review)
    totals = review["totals"]
    print(
        f"clusters={totals['clusters']} uncategorized={totals['uncategorized']} "
        f"with_suggestion={totals['with_suggestion']} → {out}"
    )
    return 0


def cmd_apply_clusters(args: argparse.Namespace) -> int:
    review = load_review(Path(args.review))
    plan = build_apply_plan(review)
    dry_run = not args.apply
    if dry_run:
        print("dry-run (pass --apply to send Push updates)")
        result = apply_plan(plan, dry_run=True)
    else:
        result = apply_plan(plan, client=_client(), dry_run=False)
    out = Path(args.out) if args.out else DATA_DIR / "apply-result.json"
    write_json(out, result)
    counts = plan.to_dict()["counts"]
    print(
        f"push_updates={counts['push_updates']} blob_only={counts['blob_only']} "
        f"skipped={counts['skipped_clusters']} errors={counts['errors']} → {out}"
    )
    if plan.errors:
        for e in plan.errors:
            print("error:", e)
    return 1 if plan.errors and args.apply else 0


def cmd_rule_ensure(args: argparse.Namespace) -> int:
    result = ensure_memo_account_rule(
        _client(),
        account_name=args.account,
        memo_contains=args.memo_contains,
        category_name=args.category,
        label_name=args.label,
        label_color=args.label_color,
        category_group=args.category_group,
        rule_name=args.name,
        description=args.description,
        space_id=args.space_id,
        budget_id=args.budget_id,
        apply_existing=not args.no_apply_existing,
        dry_run=args.dry_run,
    )
    print(json.dumps(result.__dict__, indent=2, default=str))
    return 0


def cmd_rules_apply(args: argparse.Namespace) -> int:
    result = apply_all_continuous_rules(
        _client(),
        space_id=args.space_id,
        budget_id=args.budget_id,
        dry_run=args.dry_run,
    )
    print(json.dumps(result.__dict__, indent=2, default=str))
    return 0


def _add_filter_args(p: argparse.ArgumentParser) -> None:
    p.add_argument("--account", help="Filter by account name or id substring")
    p.add_argument("--month", help="YYYY-MM prefix filter on date")
    p.add_argument("--payee", help="Substring match on payee/memo")
    p.add_argument("--amount-min", type=int, help="Min amount in milliunits")
    p.add_argument("--amount-max", type=int, help="Max amount in milliunits")


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="BNAB / Budgero Push + cluster CLI")
    sub = p.add_subparsers(dest="cmd", required=True)

    s = sub.add_parser("auth", help="Verify login + list spaces")
    s.set_defaults(func=cmd_auth)

    s = sub.add_parser("push-token", help="Show or create Push API token")
    s.add_argument("--status", action="store_true")
    s.add_argument("--regenerate", action="store_true")
    s.set_defaults(func=cmd_push_token)

    s = sub.add_parser("push-add", help="Queue transactions.add")
    s.add_argument("--budget-id", type=int)
    s.add_argument("--account-id", type=int)
    s.add_argument("--category-id", type=int)
    s.add_argument("--date", required=True, help="YYYY-MM-DD")
    s.add_argument(
        "--amount",
        type=int,
        required=True,
        help="Signed milliunits (e.g. -12500 = -12.50); mapped to inflow/outflow",
    )
    s.add_argument("--payee", default="")
    s.add_argument("--memo", default="")
    s.add_argument("--cleared", action="store_true")
    s.add_argument("--message-id", help="Optional fixed message_id (UUID)")
    s.set_defaults(func=cmd_push_add)

    s = sub.add_parser("push-update", help="transactions.updateByRef")
    s.add_argument("--message-id", required=True)
    s.add_argument("--category-id", type=int)
    s.add_argument("--payee")
    s.add_argument("--memo")
    s.add_argument("--amount", type=int)
    s.add_argument("--date")
    s.set_defaults(func=cmd_push_update)

    s = sub.add_parser("push-delete", help="transactions.deleteByRef")
    s.add_argument("--message-id", required=True)
    s.set_defaults(func=cmd_push_delete)

    s = sub.add_parser("queue", help="Inspect / ack push queue")
    s.add_argument("--space-id")
    s.add_argument("--stats", action="store_true")
    s.add_argument("--ack", metavar="ITEM_ID")
    s.set_defaults(func=cmd_queue)

    s = sub.add_parser("blob", help="Download encrypted workspace blob")
    s.add_argument("--space-id", required=True)
    s.add_argument("--out")
    s.set_defaults(func=cmd_blob)

    s = sub.add_parser("sort", help="Filter/sort local CSV or decrypted .db")
    s.add_argument("--input", "-i", required=True)
    s.add_argument("--out", "-o")
    s.add_argument("--limit", type=int, default=50)
    s.add_argument("--desc", action="store_true")
    s.add_argument("--uncategorized", action="store_true")
    _add_filter_args(s)
    s.set_defaults(func=cmd_sort)

    s = sub.add_parser("export-uncategorized", help="Dump uncategorized txs")
    s.add_argument("--input", "-i", required=True)
    s.add_argument("--out", "-o")
    _add_filter_args(s)
    s.set_defaults(func=cmd_export_uncategorized)

    s = sub.add_parser("cluster", help="Build payee cluster review JSON")
    s.add_argument("--input", "-i", required=True)
    s.add_argument("--out", "-o")
    _add_filter_args(s)
    s.set_defaults(func=cmd_cluster)

    s = sub.add_parser("apply-clusters", help="Apply review via Push (dry-run default)")
    s.add_argument("--review", "-r", required=True)
    s.add_argument(
        "--apply",
        action="store_true",
        help="Actually send Push updates (default is dry-run)",
    )
    s.add_argument("--out", "-o")
    s.set_defaults(func=cmd_apply_clusters)

    s = sub.add_parser(
        "rule-ensure",
        help="Ensure label+automation rule in encrypted workspace (download/mutate/upload)",
    )
    s.add_argument(
        "--account",
        help='Optional account name filter, e.g. "Cont Tinel" (omit = any account)',
    )
    s.add_argument("--memo-contains", required=True, help="Memo substring, e.g. LIDL")
    s.add_argument("--category", help="Optional category name, e.g. Groceries")
    s.add_argument(
        "--category-group",
        default="WANTS",
        help="Group used when creating a missing category (default: WANTS)",
    )
    s.add_argument("--label", help="Optional label name, e.g. Groceries")
    s.add_argument("--label-color", default="#22AA44", help="Label color #RRGGBB")
    s.add_argument("--name", help="Rule name (default derived from account/memo/category)")
    s.add_argument("--description", help="Rule description")
    s.add_argument("--space-id", help="Budget space UUID (default: first space)")
    s.add_argument("--budget-id", type=int, help="Local budget id (default: first budget)")
    s.add_argument(
        "--no-apply-existing",
        action="store_true",
        help="Only create rule/label; do not update matching transactions",
    )
    s.add_argument(
        "--dry-run",
        action="store_true",
        help="Mutate a temp copy and report; do not upload",
    )
    s.set_defaults(func=cmd_rule_ensure)

    s = sub.add_parser(
        "rules-apply",
        help="Re-apply all enabled continuous rules to matching transactions",
    )
    s.add_argument("--space-id", help="Budget space UUID (default: first space)")
    s.add_argument("--budget-id", type=int, help="Local budget id (default: first budget)")
    s.add_argument(
        "--dry-run",
        action="store_true",
        help="Apply in a temp copy and report; do not upload",
    )
    s.set_defaults(func=cmd_rules_apply)

    return p


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return int(args.func(args))
    except BrokenPipeError:
        return 0
    except Exception as exc:  # noqa: BLE001
        print(f"error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())

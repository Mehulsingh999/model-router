"""Run all 40 invoices through 4 strategies and print the table for the post.

Each invoice is read ONCE by each model; the routers reuse those results, so the comparison is fair
and you don't pay twice.

  python compare.py          # shows the estimated cost and asks first
  python compare.py --yes
"""
from __future__ import annotations

import argparse
import json
import sys

import router


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--yes", action="store_true")
    ap.add_argument("--limit", type=int, default=0, help="only the first N invoices (for a quick test)")
    a = ap.parse_args()
    inv = router.invoices()[: a.limit or None]
    est = len(inv) * (900 * 1.0 + 600 * 5.0 + 900 * 3.0 + 600 * 15.0) / 1_000_000
    print(f"{len(inv)} invoices, read once by {router.CHEAP} and once by {router.STRONG}. Estimated cost: ${est:.2f}")
    if not a.yes and input("Run it? [y/N] ").strip().lower() != "y":
        sys.exit("Cancelled. Nothing was spent.")

    client = router.get_client()
    rows = []
    for v in inv:
        try:
            c = router.extract(client, router.CHEAP, v["text"])
            s = router.extract(client, router.STRONG, v["text"])
        except Exception as e:
            hint = ("\nThat model name isn't available on your account. Set CHEAP_MODEL or STRONG_MODEL in .env "
                    "to a model you can use.") if "not_found" in str(e) or "NotFound" in type(e).__name__ else ""
            sys.exit(f"Stopped on {v['id']}: {type(e).__name__}: {e}{hint}\nRun python diagnose.py")
        cp, sp = router.checks(c["data"]), router.checks(s["data"])
        row = {"id": v["id"], "traps": v["traps"], "cheap": c, "strong": s, "cheap_problems": cp,
               "cheap_ok": router.is_correct(c["data"], v["truth"]), "strong_ok": router.is_correct(s["data"], v["truth"])}
        rows.append(row)
        print(f"  {v['id']} cheap={'ok   ' if row['cheap_ok'] else 'WRONG'} conf={c['data'].get('confidence', '?'):<6} "
              f"checks={'pass' if not cp else 'FAIL'}  strong={'ok' if row['strong_ok'] else 'WRONG'}  "
              f"traps={','.join(v['traps']) or '-'}")

    def summarize(name):
        ok = cost = secs = esc = 0
        for r in rows:
            if name == "cheap_only":
                good, c, t, e = r["cheap_ok"], r["cheap"]["cost"], r["cheap"]["seconds"], False
            elif name == "strong_only":
                good, c, t, e = r["strong_ok"], r["strong"]["cost"], r["strong"]["seconds"], False
            else:
                e = (r["cheap"]["data"].get("confidence") != "high") if name == "router_confidence" else bool(r["cheap_problems"])
                good = r["strong_ok"] if e else r["cheap_ok"]
                c = r["cheap"]["cost"] + (r["strong"]["cost"] if e else 0)
                t = r["cheap"]["seconds"] + (r["strong"]["seconds"] if e else 0)
            ok, cost, secs, esc = ok + good, cost + c, secs + t, esc + e
        n = len(rows)
        return ok, n, cost / n * 1000, secs / n, esc

    wrong_cheap = [r for r in rows if not r["cheap_ok"]]
    print("\n| Strategy | Correct | Cost per 1,000 invoices | Avg seconds | Sent to strong model |")
    print("| --- | --- | --- | --- | --- |")
    for name in router.STRATEGIES:
        ok, n, c, t, e = summarize(name)
        print(f"| {name} | {ok}/{n} | ${c:,.2f} | {t:.1f} | {e}/{n} |")
    print(f"\nCheap model wrong on {len(wrong_cheap)} invoices.")
    print(f"  ...it said 'high' confidence on {sum(r['cheap']['data'].get('confidence') == 'high' for r in wrong_cheap)} of them.")
    print(f"  ...code checks caught {sum(bool(r['cheap_problems']) for r in wrong_cheap)} of them.")
    false_alarm = sum(bool(r["cheap_problems"]) and r["cheap_ok"] for r in rows)
    print(f"Checks failed on {false_alarm} invoices the cheap model actually got right (false alarms).")
    import pathlib
    pathlib.Path("results").mkdir(exist_ok=True)
    pathlib.Path("results/run.json").write_text(json.dumps(rows, indent=2, default=str), encoding="utf-8")


if __name__ == "__main__":
    main()

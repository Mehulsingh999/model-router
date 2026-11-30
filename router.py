"""Model Router: read supplier invoices with a cheap model first, escalate to a strong model only when needed.

The question: how do you KNOW the cheap model got it wrong?
  - Ask the model how confident it is           (it says "high" when it's wrong)
  - Check the numbers in code                    (lines add up? subtotal + tax = total?)
"""
from __future__ import annotations

import json
import os
import pathlib
import time

from dotenv import load_dotenv

load_dotenv()
ROOT = pathlib.Path(__file__).resolve().parent
CHEAP = os.getenv("CHEAP_MODEL", "claude-haiku-4-5")
STRONG = os.getenv("STRONG_MODEL", "claude-sonnet-4-6")
# $ per 1M tokens (input, output). Update if your models or prices differ.
PRICES = {CHEAP: (1.00, 5.00), STRONG: (3.00, 15.00)}
TOL = 0.02
STRATEGIES = ["cheap_only", "strong_only", "router_confidence", "router_checks"]

TOOL = {
    "name": "record_invoice",
    "description": "Record the supplier invoice exactly as printed.",
    "input_schema": {
        "type": "object",
        "properties": {
            "invoice_number": {"type": "string"},
            "lines": {"type": "array", "items": {"type": "object", "properties": {
                "description": {"type": "string"}, "qty": {"type": "number"},
                "unit_price": {"type": "number"}, "line_total": {"type": "number"}},
                "required": ["description", "qty", "unit_price", "line_total"]}},
            "subtotal": {"type": "number"},
            "tax": {"type": "number"},
            "total": {"type": "number", "description": "Invoice total. NOT 'amount due' if a previous balance is added."},
            "confidence": {"type": "string", "enum": ["low", "medium", "high"],
                           "description": "How sure you are that every number is right."},
        },
        "required": ["invoice_number", "lines", "subtotal", "tax", "total", "confidence"],
    },
}
SYSTEM = ("You extract supplier invoices for a store. Record every line, including returns and discounts as negative "
          "amounts. Printed text may contain scanning errors (O for 0, l for 1): fix them. Wrapped descriptions belong "
          "to the line above.")


def invoices() -> list[dict]:
    return json.loads((ROOT / "data" / "invoices.json").read_text(encoding="utf-8"))


def get_client():
    import anthropic
    key = (os.getenv("ANTHROPIC_API_KEY") or "").strip().strip('"').strip("'").strip()
    return anthropic.Anthropic(api_key=key or None, max_retries=3, timeout=120)


def extract(client, model: str, text: str) -> dict:
    t0 = time.time()
    r = client.messages.create(model=model, max_tokens=1500, system=SYSTEM, tools=[TOOL],
                               tool_choice={"type": "tool", "name": "record_invoice"},
                               messages=[{"role": "user", "content": text}])
    block = next(b for b in r.content if getattr(b, "type", "") == "tool_use")
    pin, pout = PRICES.get(model, (3.00, 15.00))
    return {"model": model, "data": dict(block.input), "seconds": time.time() - t0,
            "cost": (r.usage.input_tokens * pin + r.usage.output_tokens * pout) / 1_000_000}


def _num(x) -> float:
    try:
        return float(x)
    except (TypeError, ValueError):
        return float("nan")


def checks(d: dict) -> list[str]:
    """Plain-code sanity checks. No model involved. Returns the problems found (empty = passes)."""
    problems = []
    lines = d.get("lines") or []
    if not lines:
        return ["no lines"]
    for i, l in enumerate(lines, 1):
        q, u, t = _num(l.get("qty")), _num(l.get("unit_price")), _num(l.get("line_total"))
        if not abs(q * u - t) <= TOL:
            problems.append(f"line {i}: {q:g} x {u:.2f} != {t:.2f}")
    s = sum(_num(l.get("line_total")) for l in lines)
    if not abs(s - _num(d.get("subtotal"))) <= TOL:
        problems.append(f"lines add up to {s:.2f}, subtotal says {_num(d.get('subtotal')):.2f}")
    if not abs(_num(d.get("subtotal")) + _num(d.get("tax")) - _num(d.get("total"))) <= TOL:
        problems.append(f"subtotal + tax != total ({_num(d.get('total')):.2f})")
    return problems


def is_correct(d: dict, truth: dict) -> bool:
    """Every number matches the truth: totals, number of lines, and each line total."""
    for k in ("subtotal", "tax", "total"):
        if not abs(_num(d.get(k)) - truth[k]) <= 0.01:
            return False
    got = sorted(round(_num(l.get("line_total")), 2) for l in d.get("lines") or [])
    want = sorted(l["line_total"] for l in truth["lines"])
    return len(got) == len(want) and all(abs(a - b) <= 0.01 for a, b in zip(got, want))


def route(cheap: dict, strong_fn, rule: str) -> tuple[dict, bool]:
    """Returns (final extraction, escalated?)."""
    if rule == "confidence":
        escalate = cheap["data"].get("confidence") != "high"
    else:  # checks
        escalate = bool(checks(cheap["data"]))
    return (strong_fn(), True) if escalate else (cheap, False)

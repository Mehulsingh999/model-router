"""streamlit run app.py  — pick an invoice, read it with the cheap model, let code decide whether to escalate."""
import html
import json
import pathlib

import streamlit as st

import router

st.set_page_config(page_title="Model Router", page_icon="🧭", layout="centered")
INK, PAPER, CARD, LINE = "#1C1B19", "#F5F1E8", "#FBF8F2", "#D9D2C3"
GREEN, RED, GREY, GOLD = "#1F5C4A", "#B4442A", "#6B665C", "#B8912F"

st.html(f"""<style>
@import url('https://fonts.googleapis.com/css2?family=Instrument+Serif:ital@0;1&family=Inter:wght@400;500;600;700&family=JetBrains+Mono:wght@400;500;600&display=swap');
header[data-testid="stHeader"], footer, #MainMenu {{display:none!important}}
.stApp {{background:{PAPER}}}
.block-container {{max-width:1120px!important;padding-top:2.2rem!important}}
html, body, [class*="st-"] {{font-family:Inter,sans-serif}}
.kicker {{font:500 11px 'JetBrains Mono',monospace;letter-spacing:.22em;color:{GREY};text-transform:uppercase}}
.title {{font:400 66px/1 'Instrument Serif',serif;color:{INK};margin:10px 0 6px}}
.lede {{font:italic 400 21px/1.35 'Instrument Serif',serif;color:#4a463f;max-width:780px}}
.rule {{height:1px;background:{LINE};margin:26px 0}}
.paper {{background:#fff;border:1px solid {LINE};border-radius:14px;padding:20px 24px;font:500 13px/1.55 'JetBrains Mono',monospace;
        color:{INK};white-space:pre;overflow-x:auto}}
.tag {{display:inline-block;font:600 10.5px 'JetBrains Mono',monospace;letter-spacing:.12em;text-transform:uppercase;
       padding:5px 10px;border-radius:999px;margin:0 6px 10px 0;background:#ECE6D9;color:{GREY}}}
.step {{background:{CARD};border:1px solid {LINE};border-radius:14px;padding:18px 20px;height:100%}}
.step.good {{border:1.5px solid {GREEN}}} .step.bad {{border:1.5px solid {RED}}}
.sname {{font:600 11px 'JetBrains Mono',monospace;letter-spacing:.16em;text-transform:uppercase;color:{GREY}}}
.verdict {{font:400 32px/1.05 'Instrument Serif',serif;margin:10px 0 12px}}
.row {{font:500 12.5px/1.7 'JetBrains Mono',monospace;color:{INK};border-top:1px solid {LINE};padding:8px 0}}
.row .k {{color:{GREY}}}
.prob {{font:500 12px/1.5 'JetBrains Mono',monospace;color:{RED};padding:3px 0}}
.okline {{font:500 12px 'JetBrains Mono',monospace;color:{GREEN};padding:3px 0}}
.board {{width:100%;border-collapse:collapse;font:500 13px 'JetBrains Mono',monospace;background:{CARD};border:1px solid {LINE}}}
.board th {{text-align:left;font-size:10.5px;letter-spacing:.14em;text-transform:uppercase;color:{GREY};padding:12px 14px;
            border-bottom:1px solid {LINE};font-weight:600}}
.board td {{padding:13px 14px;border-bottom:1px solid {LINE};color:{INK}}}
.big {{font:400 28px 'Instrument Serif',serif}}
.foot {{font:500 11px 'JetBrains Mono',monospace;letter-spacing:.14em;color:{GREY};text-align:center;margin:40px 0 10px;text-transform:uppercase}}
div.stButton > button {{background:{INK};color:{PAPER};border:none;border-radius:999px;padding:.55rem 1.6rem;
        font:600 12px 'JetBrains Mono',monospace;letter-spacing:.16em;text-transform:uppercase}}
div.stButton > button:hover {{background:#000;color:#fff}}
</style>""")

st.html(f"""<div class="kicker">Build 09 · Model routing</div><div class="title">Model Router</div>
<div class="lede">Read every supplier invoice with a cheap model. Let plain code decide when it got something wrong,
and only then pay for the strong one.</div><div class="rule"></div>""")

inv = router.invoices()
i = st.selectbox("Supplier invoice", range(len(inv)), key="inv",
                 format_func=lambda k: f"{inv[k]['id']} · {inv[k]['supplier']} · {', '.join(inv[k]['traps']) or 'clean'}")
v = inv[i]
tags = "".join(f'<span class="tag">{html.escape(t.replace("_", " "))}</span>' for t in v["traps"]) or '<span class="tag">no traps</span>'
st.html(f'{tags}<div class="paper">{html.escape(v["text"])}</div>')

if st.button("Read this invoice"):
    with st.spinner("Cheap model reading..."):
        try:
            c = router.get_client()
            cheap = router.extract(c, router.CHEAP, v["text"])
            probs = router.checks(cheap["data"])
            strong = router.extract(c, router.STRONG, v["text"]) if probs else None
            st.session_state["res"] = (v["id"], cheap, probs, strong)
        except Exception as e:
            st.error(f"{type(e).__name__}: {e}")
            st.info("Run  python diagnose.py  in the terminal. If it's a model name, set CHEAP_MODEL in .env.")
            st.stop()


def card(title, ex, ok, extra=""):
    d = ex["data"]
    word, color, cls = ("Correct.", GREEN, "good") if ok else ("Wrong.", RED, "bad")
    def fmt(x):
        return f"{x:,.2f}" if isinstance(x, (int, float)) else html.escape(str(x))
    rows = "".join(f'<div class="row"><span class="k">{k}</span> {fmt(d.get(k))}</div>'
                   for k in ("subtotal", "tax", "total", "confidence"))
    return (f'<div class="step {cls}"><div class="sname">{title}</div><div class="verdict" style="color:{color}">{word}</div>'
            f'{rows}<div class="row"><span class="k">lines</span> {len(d.get("lines") or [])} · '
            f'<span class="k">cost/1k</span> ${ex["cost"] * 1000:,.2f}</div>{extra}</div>')


saved = st.session_state.get("res")
if saved and saved[0] == v["id"]:
    _, cheap, probs, strong = saved
    st.html('<div class="rule"></div>')
    c1, c2, c3 = st.columns(3, gap="medium")
    c1.html(card(f"01 · {router.CHEAP}", cheap, router.is_correct(cheap["data"], v["truth"])))
    checks_html = "".join(f'<div class="prob">✕ {html.escape(p)}</div>' for p in probs) or \
        '<div class="okline">✓ every line = qty × price</div><div class="okline">✓ lines add up to subtotal</div>' \
        '<div class="okline">✓ subtotal + tax = total</div>'
    word, color, cls = ("Escalate.", RED, "bad") if probs else ("Accept.", GREEN, "good")
    c2.html(f'<div class="step {cls}"><div class="sname">02 · Code checks</div><div class="verdict" style="color:{color}">{word}</div>'
            f'{checks_html}<div class="row"><span class="k">cost</span> $0.00 · no model</div></div>')
    if strong:
        c3.html(card(f"03 · {router.STRONG}", strong, router.is_correct(strong["data"], v["truth"])))
    else:
        c3.html(f'<div class="step"><div class="sname">03 · Strong model</div><div class="verdict" style="color:{GREY}">Not needed.</div>'
                f'<div class="row">Checks passed, so the cheap answer is used. Saved the strong model call.</div></div>')

run = pathlib.Path("results/run.json")
if run.exists():
    rows = json.loads(run.read_text(encoding="utf-8"))
    n = len(rows)

    def stat(name):
        ok = cost = esc = 0
        for r in rows:
            if name == "cheap_only":
                g, c, e = r["cheap_ok"], r["cheap"]["cost"], 0
            elif name == "strong_only":
                g, c, e = r["strong_ok"], r["strong"]["cost"], 0
            else:
                e = (r["cheap"]["data"].get("confidence") != "high") if name == "router_confidence" else bool(r["cheap_problems"])
                g, c = (r["strong_ok"] if e else r["cheap_ok"]), r["cheap"]["cost"] + (r["strong"]["cost"] if e else 0)
            ok, cost, esc = ok + g, cost + c, esc + e
        return ok, cost / n * 1000, esc
    labels = {"cheap_only": "Cheap model only", "strong_only": "Strong model only",
              "router_confidence": "Router · model's confidence", "router_checks": "Router · code checks"}
    body = ""
    for name in router.STRATEGIES:
        ok, c, e = stat(name)
        body += (f'<tr><td>{labels[name]}</td><td><span class="big">{ok}/{n}</span></td><td>${c:,.2f}</td>'
                 f'<td>{e}/{n}</td></tr>')
    st.html(f'<div class="rule"></div><div class="kicker" style="margin-bottom:12px">Full run · {n} invoices</div>'
            f'<table class="board"><tr><th>Strategy</th><th>Correct</th><th>Cost per 1,000 invoices</th>'
            f'<th>Sent to strong model</th></tr>{body}</table>')

st.html('<div class="foot">Python · Claude Haiku + Sonnet · structured outputs · Streamlit</div>')

# Model Router · Build #9

Read 40 messy supplier invoices with a cheap model (Claude Haiku). Escalate to a strong model (Claude Sonnet)
only when needed. The question is how you KNOW the cheap model got it wrong:

| Strategy | How it decides |
| --- | --- |
| `cheap_only` | always Haiku |
| `strong_only` | always Sonnet |
| `router_confidence` | escalate when Haiku says its confidence isn't "high" |
| `router_checks` | escalate when plain-code checks fail: line = qty x price, lines add to subtotal, subtotal + tax = total |

Invoices include real traps: case packs, discounts, returns, a "previous balance" that isn't the invoice total,
tax-exempt items, wrapped descriptions, and OCR noise (O for 0).

## Run (PowerShell, one line at a time)
```
python -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
copy C:\Users\Mehul\Downloads\store-mcp\store-mcp\.env .env
python diagnose.py
python compare.py --yes
streamlit run app.py
```
Full run costs about $0.75. If a model name isn't available on your account, set CHEAP_MODEL / STRONG_MODEL in .env.

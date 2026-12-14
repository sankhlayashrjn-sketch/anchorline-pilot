# SUBMISSION

| Item | Value |
|---|---|
| Live system + dashboard | https://anchorline-pilot-kappa.vercel.app (`/` Karthik, `/family` client families (`/family/demo` opens the first), `/summary` Mr Anand, `/health`) |
| GitHub repository | https://github.com/sankhlayashrjn-sketch/anchorline-pilot |
| System email (sends and reads) | _to be set_ |
| Reports sent to | squad_1@pg27.mesaschool.co |

## Sharing the Alpaca paper key pair

Keys are never in this repository or in any email the system sends.

1. In the Alpaca dashboard, make sure the **Paper** account is selected (account number starts with `PA`).
2. Generate (or regenerate) the paper API key pair. Copy the Key ID and Secret once.
3. Paste them **only** into the assessors' submission form (the form they send). Do not email or commit them.
4. Put the same pair in the host's environment variables `ALPACA_API_KEY_ID` / `ALPACA_API_SECRET_KEY`.
5. The assessors use the keys read-only (orders, positions, fills). The system refuses any non-paper endpoint or account.

## Pre-flight checklist (run once deployed)

```bash
python -m app.cli check        # paper account, calendar, mail, LLM key present
python -m app.cli test-order   # places and cancels a 1-share limit order far from market
python -m app.cli report --send  # sends a real report to the report address
```

Then open `/health` and the dashboard from a phone on mobile data to confirm the link opens from outside.

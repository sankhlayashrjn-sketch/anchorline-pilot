# Draft: daily pre-open report email

*Mock data for review. Sent each US trading day at 08:45 ET (19:15 IST), to the approved recipients only.*

---

**From:** Anchorline Pilot
**To:** squad_1@pg27.mesaschool.co
**Subject:** Anchorline Pilot | Wed 16 Dec | $100,412 (+0.41%) | 2 bought, 1 sold, 3 open

---

Good morning,

Here is the position going into today's US open.

**At a glance**

| | |
|---|---|
| Portfolio value | **$100,412.37** (+$412.37, +0.41% since start) |
| Last session | +$268.10 (+0.27%) |
| Completed trades | **6 of 20** target (4 won, 2 lost) |
| Open positions | 3, holding $16,840 (16.8%) |
| Cash | $83,572 (83.2%), above the 15% floor |
| Guardrails | All within limits. No breaches, no halts. |

**1. Trades since the last report**

*Bought*
- **ACME: 120 sh at $41.20 ($4,944, 4.9%).** Q3 earnings beat: EPS $0.62 vs $0.48 expected, and full-year guidance raised 8%. Confidence 0.78 (SEC 8-K, trust 0.92).
  Source: sec.gov/Archives/edgar/data/0000000/acme-8k-2026-12-15
  Stop $39.14 (-5%) · Sell by close Fri 18 Dec.
- **NOVA: 85 sh at $57.60 ($4,896, 4.9%).** FDA approval for its lead therapy, two months ahead of the guided date. Confidence 0.74 (press wire, trust 0.85).
  Source: prnewswire.com/news-releases/nova-fda-approval-302000000
  Stop $54.72 (-5%) · Sell by close Fri 18 Dec.

*Sold*
- **BRKT: 200 sh at $24.85, +3.1% (+$149.60).** Take-profit hit on day 2 of 3. The original news (a $210M defence contract award) played out as expected.

**2. Open positions**

| Stock | Entered | Size | P/L | Stop | Must sell by |
|---|---|---|---|---|---|
| ACME | 15 Dec, $41.20 | 4.9% | +$86 (+1.7%) | $39.14 | Fri 18 Dec |
| NOVA | 15 Dec, $57.60 | 4.9% | +$41 (+0.8%) | $54.72 | Fri 18 Dec |
| HLTX | 14 Dec, $88.10 | 7.0% | -$63 (-0.9%) | $83.70 | **Thu 17 Dec** |

**3. Today's plan** *(subject to live checks at the open)*
- **ORBT:** a $1.2B buyback (12% of its market value), announced 06:30 ET. Confidence 0.71. It will be bought at about 4.5% only if the price hasn't already risen more than 3% by the open.
- 41 news items were screened overnight and **39 were rejected**: 22 opinion or market wraps, 9 already priced in, 5 below the confidence threshold, 3 failed the liquidity check.

**4. Instructions received**
- **"Change of conditions" (squad_1, 15 Dec 14:02 ET): applied.** The maximum per stock is now 7% (was 10%), effective from rules v2. Existing positions already comply.
- No other emails acted on.

**5. Learning**
- SEC 8-K trust rose from 0.90 to 0.92 after the profitable BRKT trade.
- General market news stays at 0.40 and remains watch-only (never a sole trade reason).

**6. Cost and exceptions**
- AI cost yesterday: $0.41 (63 calls). Pilot total: $1.12, or $0.19 per completed trade.
- Exceptions: none.

**Next exits due:** HLTX by Thu 17 Dec close · ACME, NOVA by Fri 18 Dec close.

Anchorline Pilot (automated)
*Paper-trading pilot on an Alpaca paper account: no real money is involved. Not investment advice.*
*Live dashboard: anchorline-pilot-kappa.vercel.app*

---

### Quiet-day version (when nothing traded)

**Subject:** Anchorline Pilot | Thu 17 Dec | $100,388 (+0.39%) | Quiet day, 0 trades, 2 open

> **No trades since the last report.** 37 news items were screened and none cleared every check. The closest was ZETA (contract win, confidence 0.58, below the 0.65 threshold). Standing aside is the correct outcome when no news qualifies.

*(All other sections follow as above.)*

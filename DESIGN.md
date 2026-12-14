# Anchorline Capital — Pilot Dashboard Design

## Direction: "Quiet ledger", refined (Dec 2026 redesign)
Calm, money-first, Mercury/Stripe/Linear-level polish. Each view answers "where do we stand?" in five
seconds: page title + pilot-phase chip ("Starts Mon 14 Dec", "Day 2 of 5") + freshness, then one hero
number, then detail on demand. Depth comes from hairlines and a soft ambient shadow (`--shadow-card`,
`--shadow-raised`, `--shadow-pop`; dark mode uses an inset top highlight), never gradients.
Motion is short (150–260 ms, ease-out), only for entry, tabs, sheets, dialogs and toasts, and is off
under `prefers-reduced-motion`.

### Journey
- Navigation: Overview · Family · Summary in the top bar, Settings as a gear on the right. On phones a
  fixed bottom tab bar (44px+ targets, safe-area padding) replaces the top nav.
- Overview (Karthik): hero card (value, deltas, equity chart, KPI strip incl. a Guardrails tile that
  jumps to Risk) → Trades (table on desktop, tappable list on phone, CSV export) → one tabbed details
  area (Risk · Activity · Rules & inbox · Source trust · Costs, deep-linked with `?tab=`).
- Family: family picker, value + chart + 3 facts, plain-language week, contributions.
- Summary: one card, four tiles, short narrative, prints on one A4 page.
- Settings (`/settings`): email only. Read-only mailbox status, sending switch (off by default; copy
  says nothing is emailed while off), recipient list. Editing is locked until the admin key is entered
  (sessionStorage only, Lock button). Turning sending on or adding a recipient opens a confirmation
  that lists exactly who will receive email. Toasts for success/error.
- Empty states: every list explains what will appear and when (pilot starts Mon 14 Dec); the chart
  shows a dashed baseline with one sentence instead of a blank box.

## Original direction notes
A calm, premium, money-first interface. The portfolio is the hero; everything else is progressive
disclosure (drawers, dialogs, hover cards). Neutral slate surfaces, one indigo accent for interaction,
semantic green/red reserved for money direction and always paired with a sign and ▲/▼ icon.
Typography carries hierarchy (not boxes or gradients): one hero number per view, hairline dividers,
open lists and tables instead of card mosaics.

References (patterns only — no layouts, assets or branding copied):
- Mercury — "financial state first, controls second"; dense tables kept scannable through typography.
- Stripe Dashboard — hero metric + chart pairing, restrained chart chrome, drawers for detail.
- Linear — quiet chrome, dense but calm tables.
- Vercel — "last updated" / live status indicators, minimal monochrome surfaces.
- Robinhood / Alpaca — equity curve vs a baseline, buy/sell markers on the line.
- shadcn/ui + Tremor — component vocabulary (card, badge, sheet, dialog, tracker/meter, sparkline).

## Palette

| Token | Light | Dark | Use |
|---|---|---|---|
| page | `#F6F7F9` | `#0B0D12` | app background |
| surface | `#FFFFFF` | `#12151C` | cards, chart surface |
| sunken | `#F1F3F6` | `#181C25` | table header, wells, skeletons |
| line | `#E3E6EB` | `#262B36` | hairlines, borders |
| ink | `#101828` | `#ECEEF2` | primary text |
| muted | `#4B5565` | `#A9B0BD` | secondary text |
| subtle | `#667085` | `#8B93A3` | tertiary text, axis ticks (≥4.5:1) |
| accent | `#2F54C8` | `#8EA6FF` | links, focus ring, primary buttons |
| pos | `#067647` | `#53C556` | gain text/icon |
| neg | `#B42318` | `#F97066` | loss text/icon |
| warn | `#8A5A00` | `#F5B83D` | warning text/icon |

Status (guardrails, risk): ok = pos, warn = warn, breach = neg — always icon + word (OK / Watch / Breach).

Chart series (dataviz reference palette, validated with `validate_palette.js --pairs all`, both modes PASS):
- slot 1 blue `#257DE0` / `#338CED` — equity line, LLM cost, trust sparklines
- slot 2 orange `#F47230` / `#E76624` — sell markers, data cost
- slot 3 aqua `#00B894` / `#00A888` — buy markers, hosting cost
Light orange/aqua are < 3:1 on white → relief: shapes (▲ buy / ▼ sell), legends, tooltips and table views.

## Type scale (Inter Variable, tabular-nums on every money column)
11 / 12 / 13 / 14 (body) / 16 / 18 / 22 / 28 / 36 / 52 (hero; 40 on phones). Hero numbers use -0.025em tracking. Weights 400, 500, 600. Labels are sentence case.

## Spacing & radii
8-pt grid (4px half-step for tight inline gaps). Card padding 16 (mobile) / 24 (desktop); section gap 24.
Radii: controls 8px, cards 12px, pills full. Shadows: hairline border + 1px soft shadow only; popovers get `pop`.

## Chart rules (from the dataviz skill)
- Lines 2px, round caps; area wash ~10%; markers ≥8px with 2px surface ring.
- Bars ≤24px, 4px rounded data end, 2px surface gap between stacked segments.
- Gridlines hairline solid, recessive; reference line ($100,000 baseline, daily cost cap) 1.5px dashed in secondary ink with name + value.
- Legends for ≥2 series; text never uses series colours; crosshair tooltip on lines, per-mark tooltip on bars.
- Single y-axis only; tooltips + tables give the accessible view.

## Component inventory
AppShell (header: brand, nav, timezone IST/ET, market countdown, theme toggle, settings gear;
phone bottom tab bar) · PageHeader (title, pilot chip, last-updated, refresh) · Tabs · Switch ·
Toast · ProgressBar · StatusDot · EmptyChart · AlertBanner · Card / Section header · Button / IconButton · Badge (status, tier) ·
Delta (sign + ▲/▼ + colour) · Money · ProgressRing · Meter (guardrail gauge) · Sparkline · Skeleton ·
EmptyState / ErrorState (retry) · Sheet (trade drawer) · Dialog (explain day) ·
DataTable (sort, filter, search, CSV) · Timeline.
(ProgressRing was replaced by ProgressBar.)

## Views
- `/` Karthik — full operator picture.
- `/family` (and `/family/<id>`, `/family/demo` = first family) — each client family's own share, plain language, no guardrail jargon. Families are managed in Settings.
- `/summary` — Mr Anand one-screen brief, prints on one A4 page.
- `/settings` — email settings (key-locked editing).


## Glass layer (14 Dec 2026)
- **Style:** frosted glass over a deep-teal "aurora" backdrop with flowing silk contour lines, borrowed from the
  owner's reference. Only the glass style was taken; the layout and content are ours.
- **Panels** (`.glass`): a translucent teal tint, a diagonal sheen, a hairline edge, a top highlight and a 24px backdrop blur.
- **Theme:** dark glass is the default. Light mode is frosted white over a soft mint/sky wash.
- **Accent:** teal (`#2DD4BF` dark / `#0D8076` light). The primary buttons, active tab and big numbers get a soft glow,
  and the equity line has a glowing stroke with a deeper area fill.
- **Print:** every glass layer is made opaque and the backdrop is hidden, so `/summary` still prints clean.

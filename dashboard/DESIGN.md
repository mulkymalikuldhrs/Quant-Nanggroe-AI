> **⚠️ TIER 5 — read hearsay: a claim, not a measurement. Verify with `python scripts/verify_truth.py --check`; policy lives in `CANONICAL.md`.**

# QNA Dashboard — Design System

**SSOT for dashboard visual decisions.** `src/app/globals.css` is the CSS mirror of this
file. Change this file first, then mirror it. A value that appears in a component and is
not written down here is a defect, not a decision.

Scope: `dashboard/src/**` only. The Python side owns nothing here.

---

## What this product is

An **operator console** for an automated trading system, not a marketing site. One user:
the operator deciding whether to intervene, flatten, or stand back. Everything below
follows from that single fact.

The interface has one job on every screen: **let a human read system state correctly under
time pressure.** A screen that looks good but makes a halted fund look healthy is worse
than an ugly screen, because it is trusted.

## Identity — Bloomberg terminal

The identity is inherited from `components/terminal/*`, which is the most coherent code in
the dashboard and predates the rest. Amber on black. Monospace for data. Nothing to invent.

| Token | Value | Rule |
|---|---|---|
| `--color-bg` | `#050505` | Page. Near-black, not pure black. |
| `--color-bg-soft` | `#0A0A0A` | Surface. The only other plane. |
| `--color-fg` | `#FEFEFE` | Primary text. |
| `--color-fg-muted` | `#9A9A9A` | Labels, never data. |
| `--color-accent` | `#FFA500` | **One** accent. Primary action, active nav item. Nowhere else. |
| `--color-accent-2` | `#10B981` | Semantic: positive / enabled / profit. |
| `--color-profit` | `#10B981` | Alias used by the 52 `text-profit` call sites. |
| `--color-loss` | `#EF4444` | Semantic: negative / halted / loss. |
| `--color-warning` | `#FFB020` | Caution, degraded, needs review. Never "halted". |
| `--color-info` | `#60A5FA` | Neutral informational state. Never "safe". |
| `--color-neutral` | `#9A9A9A` | Flat / no change / not measured. |
| `--color-chart-primary` | `#FFB45C` | Equity / primary series. |
| `--color-chart-muted` | `#8A8A8A` | Benchmark, secondary series, grid labels. |
| `--color-chart-down` | `#EF4444` | Drawdown / down series. |
| `--color-chart-dist` | `#7DB7D6` | Monte Carlo distribution. |
| `--color-line-ui` | `#6B6B6B` | Interactive/input boundary. |
| `--color-border` | `rgba(255,255,255,0.08)` | Hairline. Carries the hierarchy. |
| `--radius-md` | `6px` | Surfaces. |
| `--radius-sm` | `4px` | Cells, inputs. Terminal chrome reference. |

Green and red are **data colors**, not decoration. A green border that means nothing
measurable is a false signal.

The approved brief in `docs/uiux_redesign_2026-12-12/DESIGN_TOKENS.md` names the
same roles `--good`, `--bad`, `--warn`, `--info`, `--chart-*`, and `--line-ui`.
The implementations are `--color-profit`, `--color-loss`, `--color-warning`,
`--color-info`, `--color-chart-*`, and `--color-line-ui`; the hex values and
contrast ratios are identical. Tailwind derives utilities from the implemented
suffix (`text-warning`, `text-profit`), so do not add a second `--warn`/`--good`
palette — map the brief name to the existing token.

## Non-negotiables

**1. A failure never renders as good news.** An empty result, a zero, and a `200 OK` are
three different claims. Unmeasured renders as `—` in amber, never `0`, never `""`, never
green. `components/shared/status-card.tsx` owns four states — loading, measured, empty,
unmeasured — and all four must look different.

**2. Green means profit or safe. Red means loss or halted. No other use.** No red badges
for "new", no green for "online" when online means nothing.

**3. No infinite motion.** A looping animation on a trading screen reads as *live*, and the
one thing this console must never do is claim live when it is not. Motion is triggered by a
user action or a real state change. `animate-pulse` and `animate-shimmer` are legal **only
on a loading state that is actually loading**.

**4. Depth comes from surface + hairline.** Not from blur, not from shadow.

**5. Every number is real or explicitly absent.** No invented deltas, no fabricated feeds,
no placeholder rows that read as real. Use `—`.

**6. Empty state names the cause and the next action.** "No positions. Orders route here
once a strategy clears the evidence gate." Never "No data available."

**7. Every control has real behavior.** If it cannot act, it does not render. "Coming soon"
is allowed when labelled.

**8. Keyboard-reachable, every breakpoint, both themes.**

## Banned

Purple/blue/neon gradients · blurred radial orbs behind content · `backdrop-filter` on more
than the floating nav · full-page noise texture · glass on card surfaces · shadow on
non-floating elements · radius above 8px on cards · glow on more than the primary action ·
emoji in UI text · decorative status dots · uppercase wide-tracked eyebrows above a
headline that already says it · three-column pricing layouts · invented metrics.

## Component contracts

- `Card` — flat surface, hairline, `radius-md`. `double-bezel` frames a `StatusCard`; two
  tests select on that class, so restyle it, never rename it.
- `.glass` — solid `#0A0A0A`, no blur. `.glass-strong` is the only elevated surface
  (dialogs, dropdowns) and the only one with a shadow.
- `.fluid-island` / `.island-panel` — floating chrome. The single legal use of blur.
- `Button variant="glow"` — the primary action. Recolored to the amber accent. If two glow
  buttons share a screen, the second one is wrong.
- Icons: any set, chosen for relevance. A uniform library across the whole app is the
  tell, not the fix.

## Adding a surface

1. Ask what decision the screen supports. If you cannot name it, the screen is a template
   — cut it.
2. Reuse an existing token. A new hex value needs a row in the table above and a reason.
3. If it floats (above content), it may be elevated. If it sits on the page, it is flat.
<!-- Updated 2026-10-30 02:11:54 -->

<!-- Updated 2026-10-30 02:18:18 -->

<!-- Updated 2026-10-30 02:36:48 -->

<!-- Updated 2026-10-30 03:02:30 -->

<!-- Updated 2026-10-30 03:14:58 -->

<!-- Updated 2026-10-30 03:29:03 -->

# UI System & Interaction Specification

## Design system direction

Use the existing design tokens and shared components as the single source of truth. The active OMP work is modifying the dashboard shell and design-token usage; do not introduce a parallel token system. After that work settles, document the canonical token names and component inventory from source.

## Layout

- Desktop: persistent workspace navigation, compact context bar, responsive content grid.
- Tablet: collapsible navigation, two-column cards, keep critical status visible.
- Mobile: single-column cards, sticky critical context (account/readiness), full-width primary actions, no horizontally clipped tables.
- Use consistent max-width and spacing rhythm; do not let dense diagnostics dominate the primary task.

## Component patterns

- **Status panel:** state, source, timestamp, reason, action.
- **Metric card:** value, unit, delta, source, as-of, freshness.
- **Table:** stable row identity, sorting, filters, pagination, empty/error states, keyboard navigation.
- **Chart:** explicit range, timezone, source, missing-data treatment, tooltip values.
- **Action panel:** preconditions, target account/environment, irreversible-action warning, confirmation, result.
- **Evidence panel:** metric, sample size, period, engine/data version, limitations, verification link.

## Interaction requirements

- Show loading, empty, stale, partial, unavailable, unauthorized, and failed states explicitly.
- Keep form values on validation errors; show field-level and summary-level errors.
- Disable actions when prerequisites are not met and explain exactly which gate is blocking.
- Confirm destructive or irreversible actions; never rely on color alone.
- Use optimistic updates only for reversible UI state, never for broker orders or risk permissions.
- Prevent duplicate submissions with idempotency and clear pending state.
- Provide keyboard focus visibility, correct labels, accessible names, and semantic headings.

## Accessibility acceptance

- WCAG 2.2 AA target.
- All actions keyboard reachable and operable.
- Focus order follows visual order; dialogs trap and restore focus.
- Charts have a textual summary/table alternative.
- Status uses text/icon plus color, never color alone.
- Respect reduced-motion preference.
- Contrast is tested for all semantic states and disabled controls.

## Visual QA

Capture desktop, tablet, and mobile screenshots for every primary route. Review spacing, density, typography, focus, empty/error states, overflow, and consistency. Do not use a passing unit test as a substitute for visual QA.

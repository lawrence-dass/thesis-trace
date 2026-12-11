# Ops 45: the valuation card says its cash flow is a simplified proxy

Status: review
Date: 2026-12-11
Issue: closes #250 (M3: v1.0 released, due 2027-01-15). Release blocker for #194.

## Intent

The reverse DCF discounts `cash_from_operations - capex` (`reverse_dcf_v2.yaml:67-69`) and
equates it with enterprise value, `market_cap + total_debt - cash` (`:59-61`). Enterprise
value is the claim of lenders AND shareholders, so it pairs with free cash flow to the
firm, the cash available before lenders are paid. Under US GAAP interest paid sits inside
operating cash flow, so this stream has already paid lenders: the price looks as if it
needs more growth than it does, and more so the more a company borrows. Accuracy audit
finding 5 (`docs/v1-release-accuracy-audit.md:46-48`).

Nothing a reader sees says this. Worse, the hover definition of the headline figure
(`termDefinitions.ts:75`, "implied-growth-rate") calls it "a standard discounted cash flow
model", which is the claim the audit asks us to remove. The existing
`interest_classification` caveat covers only the cross-regime comparability side (Cameco
reports interest in financing), not the basis mismatch itself.

**This story labels the proxy. It does not change the solver.** Every stored run, and every
figure on every page, is unchanged.

## Boundaries

- **No spec change and no new spec version.** The copy lives in the frontend, as in Ops
  39b. A `reverse_dcf_v3` with identical maths is this project's split trigger, and the
  stored `attribution` already says the figure rests on ThesisTrace's assumptions.
- **No FCFF calculation.** Adding back after-tax interest needs an interest-paid concept
  and a tax assumption: a new mapping concept and a new spec. Deferred to a backlog issue
  (T6).
- **No new caveat in the API.** The limitation applies to every filer (stated
  conditionally), so it is static copy, not per-run data.

## Acceptance criteria

1. **Beside the result.** Wherever the card shows an implied growth figure, one line
   directly under it says the estimate uses operating cash flow less capital spending, and
   that if interest payments have already reduced operating cash flow, the growth needed to
   support the year-end price can look higher. It names the direction of the bias.
2. **Only with a figure.** An insufficient-data card shows the note nowhere, neither under
   the result nor in the analyst section (which renders without a figure): it would
   describe a distortion in a number that is not there (the rule `showsCaveats` already
   applies, `ReverseDcf.tsx:186-204`). The analyst half was found rendering Suncor (T5).
3. **Same definition everywhere it is explained.** The analyst section ("How sensitive is
   this?") and the methodology page's "Inputs and arithmetic" state the same definition.
   The text comes from ONE exported constant, so the three places cannot drift.
4. **The "standard" claim is gone.** The `implied-growth-rate` and `free-cash-flow` hover
   definitions no longer present the model or the cash flow as standard; they call it
   ThesisTrace's simplified estimate.
5. **No figure moves.** No change under `backend/`, apart from records. The suite proves
   the card's existing numeric output is unchanged.
6. **Tests with literals** pin each of AC 1-4, and each is confirmed by a mutation.
7. **All five checks** after the last edit: `make test`, `make lint`, `make web-test`,
   `make web-lint`, `make web-types`.

## Tasks

- [x] T1 One constant for the proxy text (AC 3), in `reverseDcfCard.ts`.
- [x] T2 Card: the line under the result, gated on a figure (AC 1, AC 2). Analyst section
      sentence (AC 3). Tests.
- [x] T3 Methodology: the definition under `free_cash_flow = …` (AC 3). Test.
- [x] T4 Hover definitions (AC 4), `TERM_DEFINITIONS_VERSION` v5. Test.
- [x] T5 Live-data DoD: render QSR (leveraged, US GAAP, interest inside operating cash flow)
      and Cameco (IFRS, interest in financing, so the classification caveat also shows) in
      a browser, light and dark. Confirm the proxy line, the price date and the direction
      are visible where the figure is, and that both implied figures match `main`. Record
      in `engineering-findings.yaml` (`reverse_dcf_cash_flow_proxy_disclosed`).
- [x] T6 Backlog issue (`enhancement`, no milestone): a free-cash-flow-to-the-firm basis
      with after-tax interest and the filer's classification. Filed as #266.
- [x] T7 `sprint-status.yaml`: `ops-45-reverse-dcf-proxy: review` when the PR opens.
- [ ] T8 Checks after the last edit (AC 7); PR closing #250 with suite counts and the
      mutation table.

## Review focus

- The direction claim in AC 1: correct for a filer whose operating cash flow is after
  interest (all US GAAP filers, and BCE), and phrased conditionally so it stays true for
  Cameco.
- AC 2's gate: the line must not appear on Suncor's insufficient-data card.
- Not verified: how large the bias is for any filer. That needs interest paid, which the
  canonical model does not carry; it belongs to the T6 issue.

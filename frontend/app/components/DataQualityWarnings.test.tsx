// @vitest-environment jsdom
import { cleanup, render, screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";
import { DataQualityWarnings } from "./DataQualityWarnings";

afterEach(cleanup);

const meta = { status: "needs_review", raised_by: "canonicalization" };

describe("DataQualityWarnings", () => {
  it("renders the exact conflicting figures in their year order, with readable text boundaries", () => {
    render(<DataQualityWarnings items={[
      { ...meta, issue_type: "ambiguous_selection", detail: {
        fiscal_year: 2007, canonical_concept: "stockholders_equity",
        values: ["14531000000.000000", "14532000000.000000"],
      } },
      { ...meta, raised_by: "ingestion", issue_type: "source_conflict", detail: {
        taxonomy: "dei", concept: "EntityListingParValuePerShare", period_end: "2023-06-30",
        company_facts_value: 0.000006, inline_xbrl_value: 0.00000625,
        resolution: "Company Facts wins (AD-4); the Inline XBRL value was not written.",
      } },
    ]} />);
    const rows = within(screen.getByRole("list", { name: "Data-quality warnings" })).getAllByRole("listitem");
    expect(rows[0].textContent).toContain("period ending 2023-06-30 dei:EntityListingParValuePerShare Conflicting sources ");
    expect(rows[0].textContent).toContain("Company Facts 0.000006  vs  Inline XBRL 0.00000625");
    expect(rows[0].textContent).toContain("Company Facts wins (AD-4)");
    expect(rows[1].textContent).toContain("FY2007 stockholders_equity Ambiguous source selection ");
    expect(rows[1].textContent).toContain("14,531,000,000  vs  14,532,000,000");
  });

  it("renders separate Company Facts candidates and never rounds a small numeric conflict to zero", () => {
    render(<DataQualityWarnings items={[{
      ...meta, raised_by: "ingestion", issue_type: "source_conflict", detail: {
        company_facts_value: [1e-21, 2e-21], inline_xbrl_value: 0,
      },
    }]} />);
    expect(screen.getByRole("listitem").textContent).toContain("Company Facts 1e-21  vs  Company Facts 2e-21  vs  Inline XBRL 0");
  });

  it("renders a validation check's operands and retains unfamiliar issues", () => {
    render(<DataQualityWarnings items={[
      { ...meta, raised_by: "validation", issue_type: "identity_violation:current_assets_gt_total_assets", detail: {
        fiscal_year: 2025, current_assets: "200.000000", total_assets: "100.000000",
      } },
      { ...meta, issue_type: "new_check", detail: { unfamiliar: true } },
    ]} />);
    const rows = screen.getAllByRole("listitem");
    expect(rows[0].textContent).toContain("current_assets 200  vs  total_assets 100");
    expect(rows[1].textContent).toBe("new_check (needs_review, raised by canonicalization)");
  });

  it("renders nothing for an empty list", () => {
    const { container } = render(<DataQualityWarnings items={[]} />);
    expect(container.textContent).toBe("");
  });
});

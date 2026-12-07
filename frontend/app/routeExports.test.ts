import { expect, it } from "vitest";
import * as company from "./company/[ticker]/page";
import * as comparison from "./compare/page";

// Next's generated route validator rejects these ordinary helper exports.
// Exercise the real route entry points even in a clean checkout with no .next.
it("keeps testable report helpers out of Next route exports", () => {
  expect(typeof company.default).toBe("function");
  expect(typeof comparison.default).toBe("function");
  const helpers = ["SIGNAL_LABEL", "sectionFreshness", "showsCaveatReason", "CompactVerdictCard", "LensCard",
    "cellKey", "VerdictCell"];
  expect([...Object.keys(company), ...Object.keys(comparison)].filter(key => helpers.includes(key))).toEqual([]);
});

// @vitest-environment jsdom
//
// The one component in this app whose behaviour is worth mounting (see
// vitest.config.ts's rationale for defaulting every other test to `node`):
// Term's whole value is real DOM interaction — a native <button> toggling
// aria-expanded — which a pure-function test cannot verify.
import { afterEach, describe, expect, it } from "vitest";
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { Term } from "./Term";
import { Badge } from "./Badge";

afterEach(cleanup);

describe("Term", () => {
  it("renders the trigger as a real <button>, not a span — this is what makes Enter/Space work for free", () => {
    render(<Term id="dsri">DSRI</Term>);
    expect(screen.getByRole("button", { name: "DSRI" }).tagName).toBe("BUTTON");
  });

  it("starts collapsed: aria-expanded false and the definition is aria-hidden", () => {
    render(<Term id="dsri">DSRI</Term>);
    const button = screen.getByRole("button", { name: "DSRI" });
    expect(button.getAttribute("aria-expanded")).toBe("false");
    const definitionId = button.getAttribute("aria-controls");
    expect(document.getElementById(definitionId!)?.getAttribute("aria-hidden")).toBe("true");
  });

  it("clicking toggles aria-expanded and the definition's aria-hidden state, and renders the real definition text", () => {
    render(<Term id="dsri">DSRI</Term>);
    const button = screen.getByRole("button", { name: "DSRI" });
    const definitionId = button.getAttribute("aria-controls")!;

    fireEvent.click(button);
    expect(button.getAttribute("aria-expanded")).toBe("true");
    expect(document.getElementById(definitionId)?.getAttribute("aria-hidden")).toBe("false");
    expect(document.getElementById(definitionId)?.textContent).toMatch(/Days Sales in Receivables/);

    fireEvent.click(button);
    expect(button.getAttribute("aria-expanded")).toBe("false");
    expect(document.getElementById(definitionId)?.getAttribute("aria-hidden")).toBe("true");
  });

  it("the trigger's aria-controls points at an id that actually exists in the DOM", () => {
    render(<Term id="x1_working_capital">X1</Term>);
    const button = screen.getByRole("button", { name: "X1" });
    const definitionId = button.getAttribute("aria-controls");
    expect(definitionId).toBeTruthy();
    expect(document.getElementById(definitionId!)).not.toBeNull();
  });

  it.each(["flex", "badge", "prose"])("applies the width constraint only while collapsed inside %s (Ops 8)", (context) => {
    // jsdom does no layout. The expected classes are independent of production
    // constants: replacing w-0 with w-full must fail this contract check.
    const term = <Term id="discount-rate">Discount rate</Term>;
    render(context === "flex" ? <div className="flex">{term}</div>
      : context === "badge" ? <Badge>{term}</Badge>
      : <p>The assumption is the {term}</p>);
    const button = screen.getByRole("button", { name: "Discount rate" });
    const definition = document.getElementById(button.getAttribute("aria-controls")!)!;
    for (const cls of ["w-0", "min-w-full", "grid-rows-[0fr]"]) {
      expect(definition.classList.contains(cls)).toBe(true);
    }
    fireEvent.click(button);
    for (const cls of ["w-0", "min-w-full", "grid-rows-[0fr]"]) {
      expect(definition.classList.contains(cls)).toBe(false);
    }
    expect(definition.classList.contains("grid-rows-[1fr]")).toBe(true);
    expect(button.getAttribute("aria-expanded")).toBe("true");
    expect(definition.getAttribute("aria-hidden")).toBe("false");
  });

  it("the expand transition is gated behind motion-safe:, never applied unconditionally", () => {
    render(<Term id="dsri">DSRI</Term>);
    const button = screen.getByRole("button", { name: "DSRI" });
    const definition = document.getElementById(button.getAttribute("aria-controls")!);
    expect(definition?.className).toMatch(/motion-safe:transition-/);
  });
});

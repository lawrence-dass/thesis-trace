/** @vitest-environment jsdom */

// Ops 31: mermaid 12 re-lays out, re-wraps and restyles flowcharts unless told not to.
// Each of these four options was removed in the browser on its own, and each one moved
// nodes on /architecture (the story's verification). jsdom has no layout, so this pins
// the options; the story's before/after measurement is the check that they suffice.

import { cleanup, render, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { MermaidDiagram } from "./MermaidDiagram";

const { initialize, renderSvg } = vi.hoisted(() => ({
  initialize: vi.fn(),
  renderSvg: vi.fn(async () => ({ svg: '<svg id="diagram-x"></svg>' })),
}));
vi.mock("mermaid", () => ({ default: { initialize, render: renderSvg } }));

afterEach(() => {
  cleanup();
  initialize.mockClear();
  renderSvg.mockClear();
});

describe("MermaidDiagram keeps mermaid 11's layout on mermaid 12 (Ops 31)", () => {
  it("pins dagre, the classic look, and mermaid 11's wrap and node width", async () => {
    render(<MermaidDiagram id="diagram-x" chart="flowchart TB\n  A --> B" />);
    await waitFor(() => expect(renderSvg).toHaveBeenCalled());
    expect(initialize).toHaveBeenCalledTimes(1);
    const config = initialize.mock.calls[0][0];
    expect(config.layout).toBe("dagre");
    expect(config.look).toBe("classic");
    expect(config.flowchart).toEqual({ useMaxWidth: false, htmlLabels: true, wrappingWidth: 200, minNodeWidth: 0 });
  });
});

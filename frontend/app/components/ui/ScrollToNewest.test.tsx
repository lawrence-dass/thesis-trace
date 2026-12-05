/** @vitest-environment jsdom */

import { cleanup, fireEvent, render } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import { ScrollToNewest } from "./ScrollToNewest";

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
});

it("opens and reopens the analyst table at its newest year", () => {
  vi.spyOn(HTMLElement.prototype, "scrollWidth", "get").mockReturnValue(900);
  const { container } = render(<details><summary>For analysts</summary><ScrollToNewest>Year cells</ScrollToNewest></details>);
  const scroller = container.querySelector<HTMLDivElement>(".overflow-x-auto")!;
  const details = container.querySelector("details")!;
  expect(scroller).not.toBeNull();
  expect(details).not.toBeNull();
  expect(scroller.scrollLeft).toBe(900);
  scroller.scrollLeft = 0;
  details.open = true;
  fireEvent(details, new Event("toggle"));
  expect(scroller.scrollLeft).toBe(900);
  details.open = false;
  scroller.scrollLeft = 30;
  fireEvent(details, new Event("toggle"));
  details.open = true;
  fireEvent(details, new Event("toggle"));
  expect(scroller.scrollLeft).toBe(900);
});

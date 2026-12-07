import { expect, it } from "vitest";
import { citationPosition } from "./citationPosition";

it("keeps a phone card inside the right and bottom edges", () => {
  expect(citationPosition({ left: 300, top: 620, bottom: 646 },
    { width: 351, height: 400 }, { width: 375, height: 667 })).toEqual({ left: 12, top: 212 });
});

it("keeps a tall card at the viewport margin and permits scrolling its content", () => {
  expect(citationPosition({ left: 20, top: 20, bottom: 46 },
    { width: 351, height: 643 }, { width: 375, height: 667 })).toEqual({ left: 12, top: 12 });
});

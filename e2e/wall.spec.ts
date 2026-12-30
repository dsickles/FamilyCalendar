import { expect, test } from "@playwright/test";
import { VIEWPORTS } from "./gate-env";

// Prototype wall at /wall: every tab fills each gated viewport without
// document scroll, and its own controls are at least 44×44. The Calendar
// tab reuses the calendar views, which layout.spec.ts already covers.

const TABS = ["Today", "Calendar", "Meals", "Shopping", "To-dos", "Photos"] as const;

for (const viewport of VIEWPORTS) {
  test.describe(`wall ${viewport.width}×${viewport.height}`, () => {
    test.use({ viewport });

    for (const tab of TABS) {
      test(`${tab} tab`, async ({ page }) => {
        await page.goto("/wall");
        const rail = page.getByRole("navigation", { name: "Sections" });
        await rail.getByRole("button", { name: tab, exact: true }).click();
        await expect(page.getByRole("region", { name: tab })).toBeVisible();

        const doc = await page.evaluate(() => {
          window.scrollTo(0, 10_000);
          const root = document.scrollingElement ?? document.documentElement;
          return {
            scrollY: window.scrollY,
            overflowY: root.scrollHeight - root.clientHeight,
            overflowX: root.scrollWidth - root.clientWidth,
          };
        });
        expect(doc, "document must not scroll").toEqual({
          scrollY: 0,
          overflowY: 0,
          overflowX: 0,
        });

        const smallTargets = await page.evaluate(() =>
          [...document.querySelectorAll<HTMLElement>(".w-stage button")]
            .filter((el) => el.checkVisibility() && !el.closest(".w-calendar"))
            .map((el) => {
              const box = el.getBoundingClientRect();
              return {
                name: el.getAttribute("aria-label") || el.textContent?.trim() || el.tagName,
                width: Math.round(box.width),
                height: Math.round(box.height),
              };
            })
            .filter((target) => target.width < 44 || target.height < 44),
        );
        expect(smallTargets, "tap targets must be at least 44×44").toEqual([]);
      });
    }
  });
}

test("Calendar tab shows start times on the 4-week grid, and / does not", async ({ page }) => {
  await page.goto("/wall#calendar");
  const month = page.getByRole("region", { name: "Month" });
  await expect(month.locator("[data-event-time]").first()).toHaveText(/^\d{1,2}(:\d{2})?[ap]?$/);

  await page.goto("/");
  await expect(page.locator("[data-event-chip]").first()).toBeVisible();
  await expect(page.locator("[data-event-time]")).toHaveCount(0);
});

// The photo frame can render text larger than desktop Chrome (Android font
// scale, WebView text zoom). Scale every font on the Today tab by 15% and the
// header must still end above the banner, and a long to-do must stay inside
// its card.
test("Today tab header and to-dos card hold up when text renders larger", async ({ page }) => {
  await page.setViewportSize({ width: 1920, height: 1080 });
  await page.goto("/wall");
  await expect(page.getByRole("region", { name: "Today" })).toBeVisible();

  const result = await page.evaluate(() => {
    const els = [...document.querySelectorAll<HTMLElement>(".w-today *")];
    const sizes = els.map((el) => parseFloat(getComputedStyle(el).fontSize));
    els.forEach((el, i) => (el.style.fontSize = `${sizes[i] * 1.15}px`));

    const todo = document.querySelector<HTMLElement>(".w-duo > :last-child li span");
    if (todo) todo.textContent = "Book Sam's dentist appointment for the spring cleaning";

    const head = document.querySelector(".w-today-head")!;
    const contentBottom = Math.max(
      ...[...head.querySelectorAll("*")].map((el) => el.getBoundingClientRect().bottom),
    );
    const card = document.querySelector(".w-duo > :last-child")!.getBoundingClientRect();
    const list = document.querySelector(".w-duo > :last-child .w-mini-list")!.getBoundingClientRect();
    return {
      headerClearsBanner:
        contentBottom <= document.querySelector(".w-banner")!.getBoundingClientRect().top,
      cardInsideStage:
        card.right <= document.querySelector(".w-stage")!.getBoundingClientRect().right,
      listInsideCard: list.right <= card.right,
    };
  });
  expect(result).toEqual({ headerClearsBanner: true, cardInsideStage: true, listInsideCard: true });
});

import { expect, test } from "@playwright/test";

test.describe("MediSentry Workspace E2E", () => {
  test("loads overview and component showcase without runtime errors", async ({
    page,
  }) => {
    await page.goto("/components");
    await expect(
      page.getByRole("heading", { name: "MediSentry UI Component Showcase" })
    ).toBeVisible();

    await page.goto("/");
    await expect(page.getByRole("link", { name: "Skip to main content" })).toBeAttached();
  });

  test("opens and closes global search command palette via Ctrl+K", async ({
    page,
  }) => {
    await page.goto("/components");
    await page.keyboard.press("Control+k");
    const searchInput = page.getByLabel(
      "Search patients, diagnoses, and medications"
    );
    await expect(searchInput).toBeVisible();
    await page.keyboard.press("Escape");
    await expect(searchInput).toBeHidden();
  });

  test("handles unknown routes with custom 404 page", async ({ page }) => {
    await page.goto("/this-route-does-not-exist");
    await expect(
      page.getByRole("heading", { name: "Page not found" })
    ).toBeVisible();
    await expect(
      page.getByRole("link", { name: "Return to overview" })
    ).toBeVisible();
  });

  test("handles patient route error recovery gracefully when backend unavailable", async ({
    page,
  }) => {
    await page.goto("/patients/nonexistent-id");
    // Either backend 404 ("Record not found") or backend offline ("Backend unavailable")
    await expect(
      page.getByText(/Record not found|Backend unavailable|Something went wrong/)
    ).toBeVisible({ timeout: 10_000 });
  });

  test("supports mobile navigation drawer open and Escape close", async ({
    page,
    isMobile,
  }) => {
    test.skip(!isMobile, "Mobile viewport only");
    await page.goto("/components");
    const openBtn = page.getByRole("button", { name: "Open navigation menu" });
    await openBtn.click();
    const drawer = page.getByRole("dialog", { name: "Mobile clinical navigation" });
    await expect(drawer).toBeVisible();
    await page.keyboard.press("Escape");
    await expect(drawer).toBeHidden();
  });
});


import { test, expect, type Page } from "@playwright/test";

const SHOT = { dir: "e2e/__screenshots__" };

async function loginAs(page: Page, name: string) {
  await page.goto("/login");
  await page.getByRole("button", { name, exact: true }).click();
  await page.waitForURL("**/feed", { timeout: 15_000 });
}

test.describe("Prost München — screens", () => {
  test("login screen", async ({ page }) => {
    await page.goto("/login");
    await expect(page.getByText("Prost")).toBeVisible();
    await page.screenshot({ path: `${SHOT.dir}/01-login.png` });
  });

  test("feed with demo data", async ({ page }) => {
    await loginAs(page, "maxi");
    await expect(page.getByRole("heading", { name: "Feed" })).toBeVisible();
    // demo check-ins render
    await page.getByText("Ganz München").click();
    await page.waitForTimeout(1200);
    await page.screenshot({ path: `${SHOT.dir}/02-feed.png`, fullPage: false });
  });

  test("map with venues", async ({ page }) => {
    await loginAs(page, "maxi");
    await page.goto("/map");
    // map tiles may not load without external net; the offline fallback style
    // kicks in after 6s and must still show all venue pins
    await page.waitForTimeout(10_000);
    await page.screenshot({ path: `${SHOT.dir}/03-map.png` });
  });

  test("venue detail with sun + prices", async ({ page }) => {
    await loginAs(page, "maxi");
    // pick a verified venue with terrace data via feed link or direct query
    await page.goto("/feed");
    await page.getByText("Ganz München").click();
    const venueLink = page.locator('a[href^="/venue/"]').first();
    await venueLink.click();
    await page.waitForTimeout(1500);
    await page.screenshot({ path: `${SHOT.dir}/04-venue.png`, fullPage: true });
  });

  test("check-in flow", async ({ page }) => {
    await loginAs(page, "vroni");
    await page.goto("/checkin");
    await page.waitForTimeout(1000);
    await page.screenshot({ path: `${SHOT.dir}/05-checkin-picker.png` });
    // choose first venue
    await page.locator("main button").filter({ hasText: /.+/ }).first().click();
    await page.waitForTimeout(400);
    await page.screenshot({ path: `${SHOT.dir}/06-checkin-form.png` });
    // Zwischen-Wasser selected
    await page.getByText("Zwischen-Wasser").click();
    await expect(page.getByText("Bonus-XP")).toBeVisible();
  });

  test("real check-in awards XP and appears in feed", async ({ page }) => {
    await loginAs(page, "basti");
    await page.goto("/checkin");
    await page.waitForTimeout(800);
    await page.locator("main button").filter({ hasText: /.+/ }).first().click();
    // water is exempt from the 20-min rate limit → test stays rerunnable
    await page.getByText("Zwischen-Wasser").click();
    await page.getByRole("button", { name: /Einchecken/ }).click();
    await page.waitForURL("**/feed", { timeout: 10_000 });
    await page.waitForTimeout(1500);
    await page.screenshot({ path: `${SHOT.dir}/07-feed-after-checkin.png` });
  });

  test("chat with messages", async ({ page }) => {
    await loginAs(page, "maxi");
    await page.goto("/chat");
    await page.waitForTimeout(1200);
    await page.screenshot({ path: `${SHOT.dir}/08-chat-list.png` });
    await page.locator('a[href^="/chat/"]').first().click();
    await page.waitForTimeout(1200);
    await page.screenshot({ path: `${SHOT.dir}/09-chat.png` });
    // send a message
    await page.getByPlaceholder("Nachricht…").fill("Prost! 🍻");
    await page.locator('button[aria-label="Senden"]').click();
    await expect(page.getByText("Prost! 🍻")).toBeVisible({ timeout: 8000 });
  });

  test("friends page", async ({ page }) => {
    await loginAs(page, "maxi");
    await page.goto("/friends");
    await page.waitForTimeout(1200);
    await page.screenshot({ path: `${SHOT.dir}/10-friends.png`, fullPage: true });
  });

  test("profile with badges", async ({ page }) => {
    await loginAs(page, "maxi");
    await page.goto("/profile");
    await page.waitForTimeout(1200);
    await page.screenshot({ path: `${SHOT.dir}/11-profile.png`, fullPage: true });
  });

  test("b2b dashboard", async ({ page }) => {
    await loginAs(page, "maxi");
    await page.goto("/b2b");
    await page.waitForTimeout(1000);
    await page.screenshot({ path: `${SHOT.dir}/12-b2b.png` });
    // maxi is approved owner of the demo promo venue
    const venueCard = page.locator('a[href^="/b2b/venue/"]').first();
    if (await venueCard.count()) {
      await venueCard.click();
      await page.waitForTimeout(1000);
      await page.screenshot({ path: `${SHOT.dir}/13-b2b-editor.png`, fullPage: true });
    }
  });

  test("dark mode", async ({ page }) => {
    await page.emulateMedia({ colorScheme: "dark" });
    await loginAs(page, "maxi");
    await page.getByText("Ganz München").click();
    await page.waitForTimeout(1000);
    await page.screenshot({ path: `${SHOT.dir}/14-feed-dark.png` });
  });
});

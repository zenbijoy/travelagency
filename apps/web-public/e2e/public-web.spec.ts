import { test, expect } from "@playwright/test";

test("homepage renders travel discovery", async ({ page }) => {
  await page.goto("/");
  await expect(page).toHaveTitle(/ShopnoJatra/);
  await expect(
    page.getByRole("heading", { name: /Journey Beyond Dreams/i }),
  ).toBeVisible();
});

test("search route renders honest empty states", async ({ page }) => {
  await page.goto("/search?city=Coxs%20Bazar");
  await expect(page.getByRole("heading", { name: "Search travel discovery" })).toBeVisible();
  await expect(page.getByText(/hotel/i).first()).toBeVisible();
});

test("destination detail route renders", async ({ page }) => {
  await page.goto("/destinations/coxs-bazar");
  await expect(page.getByRole("heading", { name: /Cox's Bazar/i })).toBeVisible();
});

test("booking history requires authentication", async ({ page }) => {
  await page.goto("/account/bookings");
  await expect(page).toHaveURL(/\/auth\/login/);
});

test("destination search updates the shareable URL", async ({ page }) => {
  await page.goto("/destinations");
  await page.getByPlaceholder("Name, region, or division").fill("Sajek");
  await expect(page).toHaveURL(/q=Sajek/);
  await expect(page.getByRole("heading", { name: "Sajek Valley" })).toBeVisible();
});

test("guest wishlist and compare routes are honest", async ({ page }) => {
  await page.goto("/wishlist");
  await expect(page.getByRole("heading", { name: "Your guest wishlist" })).toBeVisible();
  await expect(page.getByText(/not synchronized across devices/i)).toBeVisible();
  await page.goto("/compare");
  await expect(page.getByRole("heading", { name: "Compare selection" })).toBeVisible();
});

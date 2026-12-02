import { test, expect } from "@playwright/test";
import AxeBuilder from "@axe-core/playwright";

const token = "synthetic-browser-tests-only-000000000000000";
test("explains a missing catalog and keeps profile navigation available", async ({
  page,
}) => {
  await page.route("**/api/v1/opportunities?*", (route) =>
    route.fulfill({
      status: 503,
      contentType: "application/json",
      body: JSON.stringify({ code: "catalog_missing" }),
    }),
  );
  await page.goto("/opportunities");
  await expect(
    page.getByRole("heading", { name: "Aucun catalogue dans cet espace" }),
  ).toBeVisible();
  await expect(
    page.getByText(
      "Les données de cet espace ne sont pas accessibles pour le moment.",
      { exact: false },
    ),
  ).toHaveCount(0);
  await expect(
    page.getByRole("button", { name: "Réessayer", exact: true }),
  ).toHaveCount(0);
  await page
    .getByRole("link", { name: "Consulter le profil", exact: true })
    .click();
  await expect(page.getByRole("heading", { level: 1 })).toHaveText(
    "Vos préférences, lisiblement.",
  );
});
test.beforeEach(async ({ page }) => {
  await page.goto(`/#session=${token}`);
  await expect(page.getByRole("heading", { level: 1 })).toHaveText(
    "Une vue claire pour avancer.",
  );
});

test("reads genuine fixture counts, navigates seven routes and retains session on reload", async ({
  page,
}) => {
  const responses: string[] = [];
  page.on("request", (request) => {
    if (!request.url().startsWith("http://127.0.0.1:8876/"))
      responses.push(request.url());
  });
  await expect(page.locator(".metric-card").first()).toContainText("35");
  expect(await page.evaluate(() => location.hash)).toBe("");
  const destinations = [
    ["/copilot", "Un espace pour faire le point."],
    ["/applications", "Vos démarches, étape par étape."],
    ["/roadmap", "Préparer la suite avec méthode."],
    ["/profile", "Vos préférences, lisiblement."],
    ["/settings", "Savoir d’où viennent vos pistes."],
    ["/opportunities", "Les pistes qui méritent votre attention."],
  ];
  for (const [route, heading] of destinations) {
    await page.goto(route);
    await expect(page.getByRole("heading", { level: 1 })).toHaveText(heading);
    await expect(page.locator("main")).not.toContainText("PRIVATE_RAW");
    expect(
      await page.evaluate(
        () => document.documentElement.scrollWidth <= innerWidth,
      ),
    ).toBe(true);
  }
  await page.reload();
  await expect(page.locator(".job-card").first()).toBeVisible();
  expect(responses).toEqual([]);
});

test("searches, filters, paginates and opens a literal safe source detail", async ({
  page,
}, testInfo) => {
  await page.goto("/opportunities");
  await expect(page.locator(".job-card").first()).toBeVisible();
  await page.getByRole("button", { name: /^Toutes/ }).click();
  await expect(page.locator(".results-heading")).toContainText("35 résultat");
  await page.getByRole("button", { name: "Suivante", exact: true }).click();
  await expect(page.locator(".pagination")).toContainText("Page 2 sur 2");
  await page.getByRole("button", { name: "Précédente", exact: true }).click();
  await expect(page.locator(".pagination")).toContainText("Page 1 sur 2");
  await page.getByLabel("Rechercher dans les offres").fill("untrusted img");
  await page.getByRole("button", { name: "Rechercher", exact: true }).click();
  await expect(page.locator(".job-card")).toHaveCount(1);
  await expect(page.locator(".job-title")).toHaveText(
    "Untrusted <img src=x onerror=alert(1)>",
  );
  expect(await page.locator("img").count()).toBe(0);
  await page.getByRole("button", { name: "Effacer", exact: true }).click();
  await expect(page.locator(".job-card")).toHaveCount(20);
  await page.locator(".job-card").first().click();
  await expect(
    page.getByRole("heading", { name: "Description de l’offre", exact: true }),
  ).toBeVisible();
  await expect(page.locator(".description strong").first()).toHaveText(
    "Python",
  );
  await expect(
    page.getByRole("link", { name: "Voir sur le site source" }),
  ).toHaveAttribute("href", /\?gh_jid=/);
  if (testInfo.project.name === "mobile") {
    await page.getByRole("button", { name: "Fermer le détail" }).click();
    await expect(page.locator(".job-card").first()).toBeFocused();
  }
});

test("supports dark/light themes, keyboard navigation and serious/critical axe checks", async ({
  page,
}, testInfo) => {
  const mobile = testInfo.project.name === "mobile";
  if (mobile) {
    const trigger = page.getByRole("button", { name: "Ouvrir la navigation" });
    await trigger.focus();
    await page.keyboard.press("Enter");
    await expect(page.getByRole("dialog")).toBeVisible();
    await page.keyboard.press("Escape");
    await expect(trigger).toBeFocused();
  }
  for (const [label, expected] of [
    ["Sombre", "dark"],
    ["Clair", "light"],
  ]) {
    await page.getByRole("button", { name: "Choisir le thème" }).click();
    await page.getByRole("menuitemradio", { name: label, exact: true }).click();
    await expect(page.locator("html")).toHaveAttribute("data-theme", expected);
    await page.goto("/opportunities");
    await expect(page.locator(".job-card").first()).toBeVisible();
    const audit = await new AxeBuilder({ page }).analyze();
    expect(
      audit.violations.filter((item) =>
        ["serious", "critical"].includes(item.impact ?? ""),
      ),
    ).toEqual([]);
    await page.screenshot({
      path: testInfo.outputPath(`${expected}.png`),
      fullPage: true,
    });
    expect(
      await page.evaluate(
        () => document.documentElement.scrollWidth <= innerWidth,
      ),
    ).toBe(true);
  }
  await page.reload();
  await expect(page.locator("html")).toHaveAttribute("data-theme", "light");
});

import { test, expect } from "@playwright/test";
import AxeBuilder from "@axe-core/playwright";
import type { SearchDraft, SearchValues } from "../src/contracts";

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
    ["/copilot", "Parlons de votre prochaine étape."],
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

test("confirms corrected search criteria before a separate refresh of real fixture offers", async ({
  page,
}, testInfo) => {
  const context = (await (await page.request.get("/api/v1/session")).json())
    .context_id;
  const headers = {
    Origin: "http://127.0.0.1:8876",
    "X-Career-Context": context,
  };
  const preferences = (
    await (await page.request.get("/api/v1/capabilities", { headers })).json()
  ).preferences;
  const original: SearchValues = {
    roles: preferences.target_roles,
    locations: preferences.locations,
    levels: preferences.desired_levels,
  };
  const city =
    { desktop: "Berlin", tablet: "Madrid", mobile: "Tokyo" }[
      testInfo.project.name
    ] ?? "Berlin";
  const root = "/api/v1/search/drafts";
  const post = async (path: string, data: unknown): Promise<SearchDraft> => {
    const response = await page.request.post(path, { headers, data });
    expect(response.ok()).toBe(true);
    return response.json();
  };
  const effects: string[] = [];
  let draftId: string | null = null;
  page.on("request", (request) => {
    if (/\/(confirm|refilter)$/.test(request.url()))
      effects.push(request.url());
  });
  try {
    await page.goto("/copilot");
    await expect(
      page.getByLabel("Me proposer des questions pour préciser"),
    ).not.toBeChecked();
    await page
      .getByLabel("Décrire ma recherche")
      .fill(`Machine Learning Engineer in ${city}`);
    const started = page.waitForResponse(
      (response) =>
        response.url().endsWith(root) && response.request().method() === "POST",
    );
    await page
      .getByRole("button", { name: "Proposer des critères", exact: true })
      .click();
    draftId = (await (await started).json()).draft_id;
    await expect(page.locator(".criteria-chips")).toContainText([
      "Machine Learning Engineer",
      city,
      "",
    ]);
    await page
      .getByLabel("Postes recherchés", { exact: true })
      .fill("Research Engineer");
    await page
      .getByRole("button", { name: "Ajouter — Postes recherchés" })
      .click();
    await page
      .getByRole("button", {
        name: "Retirer Machine Learning Engineer",
        exact: true,
      })
      .click();
    await page
      .getByRole("button", { name: "Prévisualiser ces critères" })
      .click();
    const save = page.getByRole("button", {
      name: "Enregistrer les critères confirmés",
    });
    await expect(save).toBeDisabled();
    await expect(page.locator(".preview-panel")).toContainText(
      "Research Engineer",
    );
    expect(effects).toEqual([]);
    expect(
      (
        await (
          await page.request.get("/api/v1/capabilities", { headers })
        ).json()
      ).preferences,
    ).toEqual(preferences);
    await page.getByLabel("Je confirme ces critères de recherche").check();
    await page.getByLabel("Lieux préférés", { exact: true }).fill("Paris");
    await expect(save).toHaveCount(0); // Pending input cannot confirm the old preview.
    await page.getByLabel("Lieux préférés", { exact: true }).fill("");
    await page.getByLabel("Je confirme ces critères de recherche").check();
    await save.click();
    await expect(
      page.getByRole("heading", { name: "Critères enregistrés", exact: true }),
    ).toBeVisible();
    expect(effects).toHaveLength(1);
    expect(
      (
        await (
          await page.request.get("/api/v1/opportunities", { headers })
        ).json()
      ).scope_decisions,
    ).toEqual({ not_current: 35 });
    for (const [label, theme] of [
      ["Clair", "light"],
      ["Sombre", "dark"],
    ]) {
      await page.getByRole("button", { name: "Choisir le thème" }).click();
      await page
        .getByRole("menuitemradio", { name: label, exact: true })
        .click();
      await page.screenshot({
        path: testInfo.outputPath(`copilot-${theme}.png`),
        fullPage: true,
        animations: "disabled",
      });
      const audit = await new AxeBuilder({ page }).analyze();
      expect(
        audit.violations.filter((item) =>
          ["serious", "critical"].includes(item.impact ?? ""),
        ),
      ).toEqual([]);
    }
    expect(
      await page.evaluate(
        () => document.documentElement.scrollWidth <= innerWidth,
      ),
    ).toBe(true);
    await page
      .getByRole("button", { name: "Actualiser et voir les offres" })
      .click();
    await expect(page).toHaveURL(/\/opportunities$/);
    await expect(page.locator(".job-card").first()).toBeVisible();
    expect(effects).toHaveLength(2);
    await page.goto("/profile");
    await expect(page.locator("main")).toContainText("Research Engineer");
    await expect(page.locator("main")).toContainText(city);
    await page.reload();
    await expect(page.locator("main")).toContainText(city);
  } finally {
    // Explicit confirmed commands restore only this disposable synthetic fixture.
    let restored = await post(root, { replace_id: draftId });
    const path = `${root}/${restored.draft_id}`;
    restored = await post(`${path}/preview`, {
      revision: restored.revision,
      values: original,
    });
    restored = await post(`${path}/confirm`, {
      revision: restored.revision,
      preview_id: restored.preview_id,
      confirmed: true,
    });
    await post(`${path}/refilter`, { revision: restored.revision });
  }
});

test("keeps unsupported conversation literal and handles conflicts without repeating commands", async ({
  page,
}) => {
  await page.goto("/copilot");
  await page
    .getByLabel("Décrire ma recherche")
    .fill(
      "Je ne veux pas Research Engineer in Berlin <img src=x onerror=alert(1)>",
    );
  await page
    .getByRole("button", { name: "Proposer des critères", exact: true })
    .click();
  await expect(page.getByRole("log")).toContainText(
    "Les critères restent inchangés.",
  );
  await expect(page.getByRole("log")).toContainText(
    "<img src=x onerror=alert(1)>",
  );
  expect(await page.locator("img").count()).toBe(0);
  let attempts = 0;
  await page.route("**/api/v1/search/drafts/*/preview", (route) => {
    attempts += 1;
    return route.fulfill({
      status: 409,
      contentType: "application/json",
      body: JSON.stringify({
        code: "profile_conflict",
        detail: "PRIVATE_PATH",
      }),
    });
  });
  await page
    .getByRole("button", { name: "Prévisualiser ces critères" })
    .click();
  await expect(page.getByRole("alert")).toContainText(
    "Recommencez depuis le profil courant",
  );
  await expect(page.getByRole("alert")).not.toContainText("PRIVATE_PATH");
  await expect(
    page.getByRole("button", { name: "Prévisualiser ces critères" }),
  ).toBeDisabled();
  expect(attempts).toBe(1);
});

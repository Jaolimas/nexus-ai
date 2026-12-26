// Fotografa cada área da demonstração (deixe `npm run demo` aberto) e confere se alguma transborda.
import { mkdirSync, writeFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import { withBrowser } from "./browser.mjs";

const site = "http://localhost:3000";
const out = join(dirname(fileURLToPath(import.meta.url)), "images");
mkdirSync(out, { recursive: true });

const areas = [
  "dashboard",
  "employees",
  "departments",
  "organization-chart",
  "missions",
  "workflows",
  "tasks",
  "approvals",
  "reports",
  "skills",
  "knowledge",
  "memory",
  "integrations",
  "performance",
  "ai-costs",
  "audit",
  "system",
  "account",
];

await withBrowser(async ({ send, run, until, open, problems }) => {
  const size = (width, height, theme = "light", scale = 1.5) =>
    Promise.all([
      send("Emulation.setDeviceMetricsOverride", {
        width,
        height,
        deviceScaleFactor: scale,
        mobile: width < 700,
      }),
      send("Emulation.setEmulatedMedia", {
        features: [{ name: "prefers-color-scheme", value: theme }],
      }),
    ]);
  const ready = async () => {
    await until(
      `document.querySelector("h1") && !document.querySelector(".motion-safe\\\\:animate-pulse")`,
    );
    await run(
      `document.fonts.ready.then(() => new Promise(r => setTimeout(r, 500)))`,
    );
    // O botão do modo de desenvolvimento não faz parte do produto.
    await run(
      `document.querySelectorAll("nextjs-portal").forEach(e => e.remove())`,
    );
  };
  const shoot = async (name) => {
    const { data } = await send("Page.captureScreenshot", {
      format: "jpeg",
      quality: 88,
    });
    writeFileSync(join(out, `${name}.jpg`), Buffer.from(data, "base64"));
  };
  const visit = async (path) => {
    await open(site + path);
    await ready();
    const wide = await run(`document.documentElement.scrollWidth - innerWidth`);
    if (wide > 0) console.log(`TRANSBORDA ${wide}px: ${path}`);
  };
  const first = (prefix, text = "") =>
    run(
      `[...document.querySelectorAll('main a[href^="${prefix}/"]')].find(a => a.closest("li, tr, section").innerText.includes(${JSON.stringify(text)})).getAttribute("href")`,
    );

  await size(1360, 850);
  await visit("/login");
  if (!(await run(`document.body.innerText.includes("Abrir demonstração")`)))
    throw new Error("O site aberto não é a demonstração. Rode npm run demo.");
  await shoot("login");
  await run(
    `[...document.querySelectorAll("button")].find(b => b.innerText === "Abrir demonstração").click()`,
  );
  await until(`location.pathname === "/dashboard"`);
  for (const area of areas) {
    await visit(`/${area}`);
    await shoot(area);
  }
  await visit("/missions");
  const mission = await first("/missions", "Recrutamento");
  await visit("/reports");
  const report = await first("/reports");
  await visit("/tasks");
  const details = {
    "mission-detail": mission,
    "report-detail": report,
    "task-detail": await first("/tasks"),
    "employee-detail": "/employees/EXEC-003",
    "department-detail": "/departments/HR",
    "workflow-detail": "/workflows/recruitment",
  };
  await visit("/skills");
  details["skill-detail"] = await first("/skills");
  await visit("/knowledge");
  details["knowledge-detail"] = await first("/knowledge").catch(() => null);
  for (const [name, path] of Object.entries(details)) {
    if (!path) continue;
    await visit(path);
    await shoot(name);
  }
  await visit(mission);
  await run(
    `[...document.querySelectorAll("h2")].find(h => h.innerText.includes("tarefas no plano")).scrollIntoView(); scrollBy(0, -90)`,
  );
  await run(`new Promise(r => setTimeout(r, 300))`);
  await shoot("mission-tasks");

  await size(1360, 850, "dark");
  await visit("/dashboard");
  await shoot("dashboard-dark");
  await visit(report);
  await shoot("report-dark");

  await size(375, 780, "light", 2);
  const all = [...areas.map((area) => `/${area}`), ...Object.values(details)];
  for (const path of all.filter(Boolean)) await visit(path);
  for (const area of ["dashboard", "approvals", "reports"]) {
    await visit(`/${area}`);
    await shoot(`mobile-${area}`);
  }
  console.log(
    `${all.length} páginas em 1360 e 375 px. Erros: ${problems.length}`,
  );
  for (const text of new Set(problems)) console.log(`- ${text}`);
});

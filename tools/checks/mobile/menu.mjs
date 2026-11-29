// Opens the menu of a page as a reader does, then measures it (tools/checks/check_mobile.mjs,
// docs/mobile.md). The page holds geometry.js, page.js and measure.js.
import { actionError } from "./report.mjs";

const BUTTON = ".navbar-toggler";
const MENU_MAX = 3000; // ms in the page: for the button to be free, then for the panel to open

function seconds(ms) {
  return `${(ms / 1000).toFixed(1).replace(".", ",")} s`;
}

// Taps the menu button and waits for the panel to finish opening. Returns whether it opened
// and what went wrong.
async function openMenu(page, toggler, panel, { timeout, menuMax }) {
  try {
    // Same patience as a page load: twelve pages load at once on a CI runner. A covered
    // button or a slow menu is timed in the page instead (CheckMobile.menuButton).
    await toggler.tap({ timeout });
  } catch (e) {
    return { opened: false, error: `bouton du menu impossible à toucher (${actionError(e.message)})` };
  }
  const opened = await page.waitForFunction((sel) => {
    const el = document.querySelector(sel);
    return el && el.classList.contains("show") && !el.classList.contains("collapsing");
  }, panel, { timeout }).then(() => true, () => false);
  if (!opened) return { opened, error: "le menu ne s'ouvre pas" };
  const { tapped, opened: at } = await page.evaluate(() => window.__checkMobileMenu);
  const took = tapped == null || at == null ? 0 : at - tapped;
  const late = took > menuMax ? `le menu met ${seconds(took)} à s'ouvrir (${seconds(menuMax)} au plus)` : null;
  return { opened, error: late };
}

/**
 * Findings of the opened menu; none on a page without a menu button.
 * @param {import("playwright").Page} page
 * @param {object} options of CheckMobile.menu
 * @param {{timeout: number, menuMax?: number}} limits in ms: timeout, what a page load may
 *   take; menuMax, what the button may stay covered and the menu take to open, in the page
 * @returns {Promise<{findings: object[], used: number[]}>}
 */
export async function checkMenu(page, options, { timeout, menuMax = MENU_MAX }) {
  await page.evaluate(() => window.scrollTo(0, 0));
  const toggler = page.locator(BUTTON).first();
  if (!(await toggler.count()) || !(await toggler.isVisible())) return { findings: [], used: [] };
  const panel = (await toggler.getAttribute("data-bs-target")) || `#${await toggler.getAttribute("aria-controls")}`;
  const button = await page.evaluate((o) => window.CheckMobile.menuButton(window, o), { ...options, button: BUTTON, panel, menuMax });
  if (button.blocked) return { findings: button.findings, used: button.used };
  const { opened, error } = await openMenu(page, toggler, panel, { timeout, menuMax });
  const results = [];
  if (error) results.push(await page.evaluate((o) => window.CheckMobile.menuError(window, o), { ...options, button: BUTTON, detail: error }));
  if (opened) results.push(await page.evaluate((o) => window.CheckMobile.menu(window, o), { ...options, panel }));
  return { findings: results.flatMap((r) => r.findings), used: results.flatMap((r) => r.used) };
}

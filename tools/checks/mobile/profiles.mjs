// The phones of the phone-layout check (tools/checks/check_mobile.mjs, docs/mobile.md):
// three devices, each in light and dark.

// Figure text is measured from 375 px (docs/regles-redaction.md §5); the header rule
// applies to the 390×844 first screen.
export const DEVICES = [
  { id: "iphone-se", device: "iPhone SE", engine: "webkit", viewport: { width: 320, height: 568 }, header: false, svgText: false },
  { id: "iphone-13", device: "iPhone 13", engine: "webkit", viewport: { width: 390, height: 844 }, header: true, svgText: true },
  { id: "pixel-7", device: "Pixel 7", engine: "chromium", viewport: { width: 412, height: 839 }, header: false, svgText: true },
];
export const THEMES = [{ id: "clair", colorScheme: "light" }, { id: "sombre", colorScheme: "dark" }];
export const PROFILES = DEVICES.flatMap((d) => THEMES.map((t) => ({ ...d, id: `${d.id}-${t.id}`, theme: t })));

/**
 * Whether profile `id` is the one named: by its id or by its device.
 * @param {string} id such as "iphone-se-clair"
 * @param {string} name such as "iphone-se-clair" or "iphone-se"
 * @returns {boolean}
 */
export function matchesProfile(id, name) {
  return id === name || id.startsWith(`${name}-`);
}

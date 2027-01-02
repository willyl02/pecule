// L'Apparence (lot 9) : un style pour le thème clair, un pour le sombre. Un style donne quatre couleurs (fond de la
// page, cartes, texte, accent) ; les autres jetons d'app.css en sont tirés par mélange. Ce calcul est le même que
// celui de pecule/apparence.py (tests/test_apparence.py et tests/e2e/test_pages_lot9.py le vérifient). Le style
// « pecule » est celui d'app.css : rien n'est posé en ligne. Les jetons calculés sont gardés dans le navigateur pour
// que le script d'index.html les pose avant le premier dessin.

export const CHAMPS = ["page", "surface", "ink", "accent"];
export const CLE_CACHE = "pecule-apparence-jetons";
const ENCRES_ACCENT = ["#ffffff", "#13120f"];
const THEMES_MENU = {
  clair: { quotidien: "#2767c0", comptes: "#1d7a58", budget: "#a94e08", credits: "#ad356c", comprendre: "#6a50c0", maison: "#0c7585" },
  sombre: { quotidien: "#7aaef0", comptes: "#5cc39b", budget: "#ef9a5c", credits: "#ee86b0", comprendre: "#ab97f2", maison: "#57c2d1" },
};
const NOMS = ["--page", "--surface", "--surface-2", "--ink", "--ink-2", "--muted", "--hair", "--base", "--btn-ink",
  "--btn-text", "--accent", "--accent-ink", ...Object.keys(THEMES_MENU.clair).map((nom) => `--th-${nom}`)];
let calcules = { clair: null, sombre: null };

const rvb = (x) => [1, 3, 5].map((i) => parseInt(x.slice(i, i + 2), 16));

/** De a vers b (t = 0 : a ; 1 : b), arrondi au plus proche. */
export function melanger(a, b, t) {
  const [x, y] = [rvb(a), rvb(b)];
  return `#${x.map((v, i) => Math.max(0, Math.min(255, Math.round(v + (y[i] - v) * t))).toString(16).padStart(2, "0")).join("")}`;
}

function luminance(x) {
  const [r, g, b] = rvb(x).map((c) => c / 255).map((c) => (c <= 0.04045 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4));
  return 0.2126 * r + 0.7152 * g + 0.0722 * b;
}

/** Rapport de contraste WCAG 2 entre deux couleurs. */
export function contraste(a, b) {
  const [claire, foncee] = [luminance(a), luminance(b)].sort((p, q) => q - p);
  return (claire + 0.05) / (foncee + 0.05);
}

const encreAccent = (accent) => (contraste(ENCRES_ACCENT[0], accent) >= contraste(ENCRES_ACCENT[1], accent)
  ? ENCRES_ACCENT[0] : ENCRES_ACCENT[1]);

/** La couleur, rapprochée du texte par dixièmes tant qu'elle se lit mal sur le fond de la page. */
function lisible(couleur, page, ink) {
  for (let i = 0; i < 10; i += 1) {
    const essai = melanger(couleur, ink, i / 10);
    if (contraste(essai, page) >= 4.5) return essai;
  }
  return ink;
}

/** Les jetons de la feuille de style tirés des quatre couleurs d'un style. */
export function jetons(base, sombre) {
  const { page, surface, ink, accent } = base;
  return {
    "--page": page, "--surface": surface,
    "--surface-2": sombre ? melanger(surface, ink, 0.05) : melanger(surface, page, 0.6),
    "--ink": ink,
    "--ink-2": melanger(ink, surface, sombre ? 0.27 : 0.3),
    "--muted": melanger(ink, surface, sombre ? 0.45 : 0.48),
    "--hair": melanger(ink, surface, sombre ? 0.86 : 0.87),
    "--base": melanger(ink, surface, sombre ? 0.78 : 0.76),
    "--btn-ink": ink, "--btn-text": sombre ? page : surface,
    "--accent": accent, "--accent-ink": encreAccent(accent),
    ...Object.fromEntries(Object.entries(THEMES_MENU[sombre ? "sombre" : "clair"]).map(([nom, c]) => [`--th-${nom}`, lisible(c, page, ink)])),
  };
}

/** Les quatre couleurs du style choisi pour un thème ; null : le style Rubaro (celui d'app.css). */
export function baseDe(valeur, mode, styles) {
  if (!valeur || typeof valeur !== "object") return null;
  const choix = valeur[mode] || "pecule";
  if (choix === "perso") {
    const perso = valeur[`perso_${mode}`];
    return perso && CHAMPS.every((c) => /^#[0-9a-f]{6}$/.test(perso[c] || "")) ? { ...perso } : null;
  }
  if (choix === "pecule") return null;
  const style = (styles?.[mode] || []).find((s) => s.id === choix);
  return style ? { ...style.base } : null;
}

/** Le thème affiché est-il le sombre (choisi, ou celui du système en automatique) ? */
export function estSombre() {
  const t = document.documentElement.dataset.theme;
  return t ? t === "dark" : matchMedia("(prefers-color-scheme: dark)").matches;
}

/** Pose les jetons du thème affiché (ou les retire, pour le style Rubaro) ; à rappeler quand le thème change. */
export function peindreApparence() {
  const racine = document.documentElement;
  const voulus = calcules[estSombre() ? "sombre" : "clair"] || {};
  for (const nom of NOMS) if (!(nom in voulus)) racine.style.removeProperty(nom);
  for (const [nom, valeur] of Object.entries(voulus)) racine.style.setProperty(nom, valeur);
  const meta = document.querySelector("meta[name=theme-color]");
  if (meta) {
    if (!meta.dataset.origine) meta.dataset.origine = meta.content;
    meta.content = voulus["--page"] || meta.dataset.origine;
  }
}

/** Applique la préférence `apparence` (objet, ou rien) avec le catalogue des styles de /api/moi. */
export function appliquerApparence(valeur, styles) {
  const clair = baseDe(valeur, "clair", styles);
  const sombre = baseDe(valeur, "sombre", styles);
  calcules = { clair: clair && jetons(clair, false), sombre: sombre && jetons(sombre, true) };
  try {
    if (calcules.clair || calcules.sombre) localStorage.setItem(CLE_CACHE, JSON.stringify(calcules));
    else localStorage.removeItem(CLE_CACHE);
  } catch (e) { /* stockage indisponible : les jetons arrivent avec /api/moi */ }
  peindreApparence();
}

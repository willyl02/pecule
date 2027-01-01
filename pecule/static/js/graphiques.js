// Habillage commun des graphiques ECharts (adapté de Foulée, sans le zoom) : couleurs lues dans le CSS, clair ou
// sombre ; traits fins, grille discrète, montants en euros dans les axes et les bulles.
import { echapper, euros } from "./format.js";

const reduit = matchMedia("(prefers-reduced-motion: reduce)").matches;
const montes = new Set();

function css(nom) {
  return getComputedStyle(document.documentElement).getPropertyValue(nom).trim();
}

/** Les couleurs du thème en cours (relues à chaque montage : clair, sombre ou celui du système). */
export function palette() {
  return {
    ink: css("--ink"), ink2: css("--ink-2"), muted: css("--muted"), hair: css("--hair"), base: css("--base"),
    surface: css("--surface"), accent: css("--accent"), good: css("--good"), bad: css("--bad"), warn: css("--warn"),
    revenu: css("--revenu"), depense: css("--depense"), police: css("--font") || "Barlow, system-ui, sans-serif",
    // séries : bleu pour ce qui entre (revenus, excédent), orange pour ce qui sort (dépenses, déficit) ; jamais le
    // vert et le rouge côte à côte, que les daltoniens confondent
    series: ["--serie-1", "--serie-2", "--serie-3", "--serie-4", "--serie-5"].map(css),
    entree: css("--serie-1"), sortie: css("--serie-2"),
  };
}

/** Option de départ : police, info-bulle, grille. */
export function base(p = palette()) {
  return {
    animation: !reduit,
    animationDuration: 300,
    textStyle: { fontFamily: p.police, color: p.ink2, fontSize: 12 },
    tooltip: bulleEuros(p),
    grid: { left: 6, right: 14, top: 30, bottom: 4, containLabel: true },
    legend: { type: "scroll", top: 0, left: 0, icon: "roundRect", itemWidth: 12, itemHeight: 8, textStyle: { color: p.ink2, fontSize: 12.5 },
      pageTextStyle: { color: p.ink2 }, pageIconColor: p.ink2, pageIconInactiveColor: p.base },
  };
}

/** Axe des montants : centimes en entrée, « 1 200 € » en graduation. */
export function axeEuros(p = palette(), { min, max } = {}) {
  return {
    type: "value", scale: false, min, max, splitNumber: 4,
    axisLine: { show: false }, axisTick: { show: false },
    splitLine: { lineStyle: { color: p.hair, width: 1 } },
    axisLabel: { color: p.muted, fontSize: 12, formatter: (v) => euros(v, { centimes: false }) },
  };
}

/** Axe des catégories (mois, jours). */
export function axeCategories(p, donnees, { libelles = (v) => v } = {}) {
  return {
    type: "category", data: donnees, boundaryGap: true,
    axisLine: { lineStyle: { color: p.base } }, axisTick: { show: false },
    axisLabel: { color: p.muted, fontSize: 12, hideOverlap: true, formatter: libelles },
  };
}

/** Info-bulle au survol : le titre (mois, jour) puis une ligne par série, en euros. */
export function bulleEuros(p = palette(), { titre = (t) => t } = {}) {
  return {
    trigger: "axis", confine: true,
    backgroundColor: p.surface, borderColor: p.hair, borderWidth: 1, padding: [8, 10],
    textStyle: { color: p.ink, fontFamily: p.police, fontSize: 13 },
    extraCssText: "border-radius:8px;box-shadow:0 8px 24px rgba(0,0,0,.14);",
    axisPointer: { type: "line", lineStyle: { color: p.base, width: 1 }, label: { show: false } },
    formatter: (points) => {
      const liste = [].concat(points).filter((x) => x && x.value !== null && x.value !== undefined && x.value !== "-");
      if (!liste.length) return "";
      const lignes = liste.map((x) => {
        const valeur = Array.isArray(x.value) ? x.value[1] : x.value;
        return `<div style="display:flex;align-items:center;gap:10px;justify-content:space-between;min-width:180px">
          <span style="display:inline-flex;align-items:center;gap:7px"><span style="width:10px;height:10px;border-radius:3px;background:${
  x.color};display:inline-block"></span>${echapper(x.seriesName)}</span><b style="font-weight:600">${echapper(euros(valeur))}</b></div>`;
      }).join("");
      return `<div style="font-size:12.5px;opacity:.75;margin-bottom:4px">${echapper(titre(liste[0].axisValue))}</div>${lignes}`;
    },
  };
}

/** Barres arrondies en haut. */
export function barres(couleur, donnees, { nom, pile } = {}) {
  return { type: "bar", name: nom, data: donnees, stack: pile, barMaxWidth: 22, itemStyle: { color: couleur, borderRadius: [4, 4, 0, 0] },
    emphasis: { disabled: true } };
}

/** Courbe de 2 px, sans repères. */
export function courbe(couleur, donnees, { nom, pointille = false, aire = false, marches = false } = {}) {
  return {
    type: "line", name: nom, data: donnees, symbol: "none", step: marches ? "end" : false, connectNulls: false,
    lineStyle: { width: 2, color: couleur, type: pointille ? [5, 4] : "solid", cap: "round", join: "round" },
    itemStyle: { color: couleur }, areaStyle: aire ? { color: couleur, opacity: 0.08 } : undefined, emphasis: { disabled: true },
  };
}

/** Les revenus encore attendus (dashboard, graphiques) : une couleur à part, empilés sur les revenus reçus ; la
 *  barre des revenus perd son arrondi là où la pile continue. Rend les deux séries, à mettre sous la même pile. */
export function revenusEtAVenir(p, mois, { aVenir = true } = {}) {
  const attendus = mois.map((m) => (aVenir && m.revenus_a_venir > 0 ? m.revenus_a_venir : null));
  const recus = barres(p.entree, mois.map((m, i) => (attendus[i] ? { value: m.revenus, itemStyle: { borderRadius: 0 } } : m.revenus)),
    { nom: "Revenus", pile: "revenus" });
  if (!attendus.some((x) => x)) return [recus];
  return [recus, barres(p.series[2], attendus, { nom: "Revenus à venir", pile: "revenus" })];
}

/** Le solde projeté en fin du mois en cours, en pointillé depuis le solde réel du mois d'avant ; null s'il n'y en a pas. */
export function soldeProjete(p, mois, couleur, { aVenir = true } = {}) {
  const i = mois.findIndex((m) => m.solde_compte_projete !== null && m.solde_compte_projete !== undefined);
  if (!aVenir || i < 0) return null;
  const donnees = mois.map((m, j) => (j === i ? m.solde_compte_projete : j === i - 1 ? m.solde_compte : null));
  return { ...courbe(couleur, donnees, { nom: "Solde projeté (fin du mois)", pointille: true }), symbol: "circle", symbolSize: 6,
    showSymbol: true, tooltip: { show: true } };
}

/** Monte un graphique : suit la taille de son élément, et disparaît quand on change de page (ou quand la page est
 * redessinée : année, thème). */
export function monter(el, option) {
  demonter((x) => !x.el.isConnected);
  const graphique = echarts.init(el, null, { renderer: "canvas" });
  graphique.setOption(option);
  const observateur = new ResizeObserver(() => graphique.resize());
  observateur.observe(el);
  const entree = { el, graphique, observateur };
  montes.add(entree);
  return graphique;
}

/** Un graphique dans le temps qui suit sa légende : masquer une série resserre l'axe des mois jusqu'au dernier mois où
 * une série encore visible a une valeur (plus un, pour voir la dernière marche descendre à zéro). */
export function suivreLaLegende(graphique, option) {
  const mois = option.xAxis.data;
  const donnees = option.series.map((s) => s.data);
  const noms = option.series.map((s) => s.name);
  const valeur = (v) => (v !== null && typeof v === "object" ? v.value : v);
  const ajuster = (p) => {
    const visibles = noms.map((n) => p.selected?.[n] !== false);
    let dernier = -1;
    donnees.forEach((d, i) => {
      if (!visibles[i]) return;
      for (let j = d.length - 1; j > dernier; j -= 1) if (valeur(d[j]) > 0) { dernier = j; break; }
    });
    const n = dernier < 0 ? mois.length : Math.min(mois.length, Math.max(dernier + 2, 2));
    graphique.setOption({ xAxis: { data: mois.slice(0, n) }, series: donnees.map((d) => ({ data: d.slice(0, n) })) });
  };
  for (const evenement of ["legendselectchanged", "legendselected", "legendunselected"]) graphique.on(evenement, ajuster);
}

function demonter(lesquels = () => true) {
  for (const x of [...montes]) {
    if (!lesquels(x)) continue;
    x.observateur.disconnect();
    x.graphique.dispose();
    montes.delete(x);
  }
}

addEventListener("hashchange", () => demonter());

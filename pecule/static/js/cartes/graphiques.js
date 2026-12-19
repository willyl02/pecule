// Les cartes de Graphiques : les six vues du classeur (docs/reference/analyse.md § 4). Vision budget, année choisie.
// Un seul axe des valeurs par graphique : le solde du compte a son propre panneau sous le rythme des revenus et des
// dépenses. Quatre d'entre elles peuvent être copiées sur le Tableau de bord (spec lot 7 § 6.1).
import { MOIS, echapper, euros } from "../format.js";
import { enregistrer } from "./index.js";
import * as G from "../graphiques.js";
import { icone } from "../icones.js";

const MOIS_COURTS = ["janv.", "févr.", "mars", "avr.", "mai", "juin", "juil.", "août", "sept.", "oct.", "nov.", "déc."];
const titreMois = (t) => MOIS[MOIS_COURTS.indexOf(t)] || t;

function lire(texte) {
  return `<details class="tb-lire"><summary>${icone("info")}Comment lire</summary><p>${texte}</p></details>`;
}

function legende(elements) {
  return `<ul class="lg-legende">${elements.map(([couleur, nom, forme]) => `<li><span class="lg-pastille${forme ? ` lg-${forme}` : ""}"
    style="${forme === "pointille" ? `border-color:${couleur}` : `background:${couleur}`}"></span>${echapper(nom)}</li>`).join("")}</ul>`;
}

const grille = { left: 6, right: 14, top: 12, bottom: 4, containLabel: true };
const enTete = (t) => `<div style="font-size:12.5px;opacity:.75;margin-bottom:4px">${echapper(t)}</div>`;

/** Barres horizontales : les libellés à gauche, la plus lourde en haut. */
function horizontales(el, p, libelles, valeurs, couleur, nom, bulle) {
  el.style.height = `${Math.max(libelles.length, 3) * 30 + 40}px`;
  G.monter(el, { baseOption: {
    ...G.base(p), legend: { show: false }, grid: { ...grille, right: 22 },
    tooltip: { ...G.bulleEuros(p), axisPointer: { type: "shadow", shadowStyle: { color: p.hair, opacity: 0.4 } },
      formatter: (liste) => { const x = [].concat(liste)[0]; return bulle(x.dataIndex); } },
    xAxis: { ...G.axeEuros(p), axisLabel: { ...G.axeEuros(p).axisLabel, hideOverlap: true } },
    yAxis: { ...G.axeCategories(p, libelles), inverse: true, axisLine: { show: false },
      axisLabel: { color: p.ink2, fontSize: 12, width: 130, overflow: "truncate" } },
    series: [{ type: "bar", name: nom, data: valeurs, barMaxWidth: 16, emphasis: { disabled: true },
      itemStyle: { color: couleur, borderRadius: [0, 4, 4, 0] } }],
  // graphique étroit (téléphone) : moins de graduations, libellés plus courts ; suit aussi le redimensionnement
  }, media: [{ query: { maxWidth: 480 }, option: { xAxis: { splitNumber: 2 }, yAxis: { axisLabel: { width: 110 } } } }] });
}

function rythme(el, solde, v, p, { aVenir = true } = {}) {
  const mois = v.rythme;
  G.monter(el, {
    ...G.base(p), legend: { show: false }, grid: grille,
    tooltip: G.bulleEuros(p, { titre: titreMois }),
    xAxis: G.axeCategories(p, MOIS_COURTS), yAxis: G.axeEuros(p),
    series: [...G.revenusEtAVenir(p, mois, { aVenir }), G.barres(p.sortie, mois.map((m) => m.depenses), { nom: "Dépenses" })],
  });
  const valeurs = mois.map((m) => m.solde_compte);
  if (valeurs.every((x) => x === null)) {
    solde.outerHTML = '<p class="tb-vide">Choisis le compte suivi dans les réglages pour voir son solde ici.</p>';
    return;
  }
  G.monter(solde, {
    ...G.base(p), legend: { show: false }, grid: { ...grille, top: 8 },
    tooltip: G.bulleEuros(p, { titre: titreMois }),
    xAxis: G.axeCategories(p, MOIS_COURTS), yAxis: { ...G.axeEuros(p), scale: true },
    series: [{ ...G.courbe(p.ink, valeurs, { nom: "Solde du compte en fin de mois" }), symbol: "circle", symbolSize: 5 },
      ...[G.soldeProjete(p, mois, p.accent, { aVenir })].filter(Boolean)],
  });
}

// Le solde réel jour par jour : un point par journée, en fin de journée, jusqu'à la dernière date du journal. L'axe
// ne nomme que les 1ers du mois ; le point bas de l'année est marqué.
function soldeJour(el, v, p, { negatif = true, decouvert = true } = {}) {
  const jours = v.solde_jour || [];
  if (!jours.length) {
    el.outerHTML = '<p class="tb-vide">Pas encore de journal pour cette année sur le compte suivi.</p>';
    return;
  }
  // Toute l'année sur l'axe (365 ou 366 jours) : les jours pas encore relevés restent vides.
  const annee = Number(jours[0].date.slice(0, 4));
  const dates = [];
  for (let d = new Date(Date.UTC(annee, 0, 1)); d.getUTCFullYear() === annee; d.setUTCDate(d.getUTCDate() + 1)) {
    dates.push(d.toISOString().slice(0, 10));
  }
  const parDate = new Map(jours.map((j) => [j.date, j.solde]));
  const valeurs = dates.map((d) => (parDate.has(d) ? parDate.get(d) : null));
  const remplies = jours.map((j) => j.solde);
  const haut = Math.max(...remplies);
  const bas = Math.min(...remplies);
  let teinte = p.series[0];
  if (negatif && bas < 0) {
    const zero = haut <= 0 ? 0 : haut / (haut - bas);   // la part de la hauteur au-dessus de zéro
    teinte = new echarts.graphic.LinearGradient(0, 0, 0, 1, [{ offset: 0, color: haut > 0 ? p.series[0] : p.sortie },
      { offset: zero, color: haut > 0 ? p.series[0] : p.sortie }, { offset: zero, color: p.sortie }, { offset: 1, color: p.sortie }]);
  }
  const titre = (d) => `${Number(d.slice(8, 10))} ${MOIS[Number(d.slice(5, 7)) - 1]} ${d.slice(0, 4)}`;
  const axe = G.axeCategories(p, dates);
  axe.axisLabel = { ...axe.axisLabel, hideOverlap: false, interval: (i, d) => d.endsWith("-01"),
    formatter: (d) => MOIS_COURTS[Number(d.slice(5, 7)) - 1] };
  axe.boundaryGap = false;
  G.monter(el, {
    ...G.base(p), legend: { show: false }, grid: { ...grille, top: 22 },
    tooltip: G.bulleEuros(p, { titre }),
    xAxis: axe, yAxis: { ...G.axeEuros(p), scale: true,
      min: decouvert && v.decouvert > 0 ? (e) => Math.min(e.min, -v.decouvert) : undefined },
    // En dessous de zéro, une autre couleur (réglage « Solde négatif ») : un dégradé net calé sur le zéro, de haut
    // en bas de la courbe ; la limite du découvert autorisé du compte en pointillé (réglage « Découvert autorisé »).
    series: [{ ...G.courbe(p.series[0], valeurs, { nom: "Solde en fin de journée", aire: true }),
      lineStyle: { width: 2, cap: "round", join: "round", color: teinte },
      itemStyle: { color: teinte },
      areaStyle: { color: teinte, opacity: 0.08 },
      markLine: decouvert && v.decouvert > 0 ? { silent: true, symbol: "none",
        lineStyle: { color: p.bad, type: [5, 4], width: 1.5 },
        label: { position: "insideEndTop", color: p.bad, fontSize: 11.5, formatter: () => `découvert autorisé −${euros(v.decouvert, { centimes: false })}` },
        data: [{ yAxis: -v.decouvert }] } : undefined,
      markPoint: { symbol: "circle", symbolSize: 7, itemStyle: { color: p.sortie },
        label: { position: "right", color: p.ink2, fontSize: 11.5, formatter: (x) => `point bas ${euros(x.value, { centimes: false })}` },
        data: [{ type: "min", name: "Point bas" }] } }],
  });
}

function cascade(el, v, p) {
  const marches = v.cascade;
  const couleur = (m, i) => {
    if (i === 0) return p.entree;
    if (i === marches.length - 1) return m.montant >= 0 ? p.entree : p.sortie;
    return m.nom === "Autres dépenses" ? p.muted : p.sortie;
  };
  G.monter(el, { baseOption: {
    ...G.base(p), legend: { show: false }, grid: { ...grille, bottom: 8 },
    tooltip: { ...G.bulleEuros(p), trigger: "item", axisPointer: undefined, formatter: (x) => {
      const m = marches[x.dataIndex];
      const montant = x.dataIndex === 0 || x.dataIndex === marches.length - 1 ? m.montant : -m.montant;
      return `${enTete(m.nom)}<b style="font-weight:600">${echapper(euros(montant, { signe: x.dataIndex > 0 }))}</b>`;
    } },
    xAxis: { ...G.axeCategories(p, marches.map((m) => m.nom)),
      axisLabel: { color: p.muted, fontSize: 11.5, rotate: 35, width: 90, overflow: "truncate", interval: 0 } },
    yAxis: G.axeEuros(p),
    series: [{
      type: "custom", name: "Cascade", encode: { x: 0, y: [1, 2] },
      data: marches.map((m, i) => [i, m.debut, m.fin, m.montant]),
      renderItem: (params, a) => {
        const i = a.value(0);
        const haut = a.coord([i, Math.max(a.value(1), a.value(2))]);
        const bas = a.coord([i, Math.min(a.value(1), a.value(2))]);
        const largeur = a.size([1, 0])[0] * 0.62;
        return { type: "rect", shape: { x: haut[0] - largeur / 2, y: haut[1], width: largeur, height: Math.max(bas[1] - haut[1], 1), r: 3 },
          style: { fill: couleur(marches[i], i) } };
      },
    }],
  // graphique étroit : une marche sur deux nommée (toutes le sont dans la bulle)
  }, media: [{ query: { maxWidth: 559 }, option: { xAxis: { axisLabel: { interval: "auto", rotate: 45 } } } }] });
}


// ------------------------------------------------------------------ les cartes
const donnees = (ctx) => ctx.charger(`/api/graphiques?${new URLSearchParams({ annee: ctx.annee })}`);

enregistrer({
  id: "rythme", titre: "Le rythme de l'année", page: "graphiques",
  async afficher(corps, ctx) {
    const v = await donnees(ctx);
    const p = G.palette();
    const aVenir = ctx.reglages?.a_venir !== "masquer";
    const attendus = aVenir && v.rythme.some((m) => m.revenus_a_venir > 0);
    corps.innerHTML = `${lire(`Les revenus et les dépenses de chaque mois, côte à côte ; en dessous, le solde du compte suivi à la fin de chaque mois, sur sa propre échelle.
      Les revenus à venir (revenus récurrents encore attendus, jusqu'au mois en cours) s'empilent sur les revenus d'une couleur à part ; le solde projeté du mois en cours est en pointillé.
      Tout en bas, le solde réel du compte en fin de chaque journée, jusqu'à la dernière date du journal : on y voit les creux entre deux salaires, et le point bas de l'année.`)}
      ${legende([[p.entree, "Revenus"], ...(attendus ? [[p.series[2], "Revenus à venir"]] : []), [p.sortie, "Dépenses"]])}
      <div class="tb-graphique" id="gr-rythme"></div>
      <h3 class="tb-h3">Solde du compte en fin de mois</h3>
      <div class="gr-panneau" id="gr-solde"></div>
      <h3 class="tb-h3">Solde du compte jour par jour</h3>
      <div class="gr-panneau gr-jour" id="gr-jour" role="img" aria-label="Solde réel du compte en fin de chaque journée"></div>`;
    rythme(corps.querySelector("#gr-rythme"), corps.querySelector("#gr-solde"), v, p, { aVenir });
    soldeJour(corps.querySelector("#gr-jour"), v, p, { negatif: ctx.reglages?.negatif !== "meme",
      decouvert: ctx.reglages?.decouvert !== "masquer" });
  },
});

enregistrer({
  id: "revenus-au-solde", titre: "Des revenus au solde", page: "graphiques",
  async afficher(corps, ctx) {
    const v = await donnees(ctx);
    const p = G.palette();
    corps.innerHTML = `${lire("La cascade part des revenus de l'année, retire les huit catégories de dépense les plus lourdes puis le reste (en gris), et retombe sur le solde : bleu s'il est positif, orange s'il est négatif.")}
      ${legende([[p.entree, "Revenus, solde positif"], [p.sortie, "Dépenses, solde négatif"], [p.muted, "Autres dépenses"]])}
      <div class="gr-cascade" id="gr-cascade"></div>`;
    cascade(corps.querySelector("#gr-cascade"), v, p);
  },
});

enregistrer({
  id: "postes-lourds", titre: "Les 12 postes les plus lourds", page: "graphiques", largeur: "moitie",
  async afficher(corps, ctx) {
    const v = await donnees(ctx);
    const p = G.palette();
    corps.innerHTML = `${lire("Les sous-catégories de dépense qui pèsent le plus sur l'année.")}<div id="gr-postes"></div>`;
    if (!v.postes.length) { corps.querySelector("#gr-postes").outerHTML = `<p class="tb-vide">Aucune dépense en ${ctx.annee}.</p>`; return; }
    // une sous-catégorie qui revient dans plusieurs catégories est suivie de sa catégorie
    const compte = {};
    v.postes.forEach((x) => { compte[x.sous_categorie] = (compte[x.sous_categorie] || 0) + 1; });
    const libelles = v.postes.map((x) => (compte[x.sous_categorie] > 1 ? `${x.sous_categorie} (${x.categorie})` : x.sous_categorie));
    horizontales(corps.querySelector("#gr-postes"), p, libelles, v.postes.map((x) => x.montant), p.sortie, "Montant",
      (i) => `${enTete(`${v.postes[i].sous_categorie} · ${v.postes[i].categorie}`)}<b style="font-weight:600">${echapper(euros(v.postes[i].montant))}</b>`);
  },
});

enregistrer({
  id: "socle-categorie", titre: "Le socle par catégorie", page: "graphiques", largeur: "moitie",
  async afficher(corps, ctx) {
    const v = await donnees(ctx);
    const p = G.palette();
    corps.innerHTML = `${lire("Ce que coûtent sur un an les charges récurrentes, pour les huit catégories les plus chargées.")}<div id="gr-socle"></div>`;
    if (!v.socle.length) { corps.querySelector("#gr-socle").outerHTML = '<p class="tb-vide">Aucune charge récurrente.</p>'; return; }
    horizontales(corps.querySelector("#gr-socle"), p, v.socle.map((x) => x.categorie), v.socle.map((x) => x.annuel), p.sortie, "Par an",
      (i) => `${enTete(v.socle[i].categorie)}<b style="font-weight:600">${echapper(euros(v.socle[i].annuel))}</b> par an`);
  },
});

enregistrer({
  id: "fixe-variable", titre: "Fixe et variable", page: "graphiques", largeur: "moitie",
  async afficher(corps, ctx) {
    const v = await donnees(ctx);
    const p = G.palette();
    corps.innerHTML = `${lire("Les dépenses de chaque mois face au socle fixe : la moyenne mensuelle des charges récurrentes. Ce qui dépasse le pointillé est la part variable.")}
      ${legende([[p.sortie, "Dépenses du mois"], [p.ink, "Socle fixe (par mois)", "pointille"]])}
      <div class="tb-graphique" id="gr-fixe"></div>`;
    G.monter(corps.querySelector("#gr-fixe"), {
      ...G.base(p), legend: { show: false }, grid: grille,
      tooltip: G.bulleEuros(p, { titre: titreMois }),
      xAxis: G.axeCategories(p, MOIS_COURTS), yAxis: G.axeEuros(p),
      series: [G.barres(p.sortie, v.fixe_variable.map((m) => m.depenses), { nom: "Dépenses du mois" }),
        G.courbe(p.ink, v.fixe_variable.map((m) => m.socle), { nom: "Socle fixe", pointille: true })],
    });
  },
});

enregistrer({
  id: "depenses-identifiees", titre: "Dépenses identifiées", page: "graphiques", largeur: "moitie",
  async afficher(corps, ctx) {
    const v = await donnees(ctx);
    const p = G.palette();
    corps.innerHTML = `${lire("Chaque mois, les dépenses dont la catégorie a une nature (besoin, envie, épargne) et, en gris, celles qui n'en ont pas encore.")}
      ${legende([[p.sortie, "Identifiées"], [p.muted, "Non identifiées"]])}
      <div class="tb-graphique" id="gr-identifiees"></div>`;
    G.monter(corps.querySelector("#gr-identifiees"), {
      ...G.base(p), legend: { show: false }, grid: grille,
      tooltip: G.bulleEuros(p, { titre: titreMois }),
      xAxis: G.axeCategories(p, MOIS_COURTS), yAxis: G.axeEuros(p),
      series: [
        { ...G.barres(p.sortie, v.part_identifiee.map((m) => m.identifiees || null), { nom: "Identifiées", pile: "part" }), itemStyle: { color: p.sortie, borderColor: p.surface, borderWidth: 1 } },
        { ...G.barres(p.muted, v.part_identifiee.map((m) => m.non_identifiees || null), { nom: "Non identifiées", pile: "part" }),
          itemStyle: { color: p.muted, borderColor: p.surface, borderWidth: 1, borderRadius: [4, 4, 0, 0] } },
      ],
    });
  },
});

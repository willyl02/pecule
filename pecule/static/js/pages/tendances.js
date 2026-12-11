// Tendances : Pareto des sous-catégories, moyenne mobile sur trois mois et règle 50/30/20
// (docs/reference/analyse.md § 2). Vision budget, année choisie.
import * as api from "../api.js";
import { MOIS, echapper, euros } from "../format.js";
import * as G from "../graphiques.js";
import { icone } from "../icones.js";

const MOIS_COURTS = ["janv.", "févr.", "mars", "avr.", "mai", "juin", "juil.", "août", "sept.", "oct.", "nov.", "déc."];
const POURCENT = new Intl.NumberFormat("fr-FR", { style: "percent", minimumFractionDigits: 1, maximumFractionDigits: 1 });
const ECART = new Intl.NumberFormat("fr-FR", { maximumFractionDigits: 1, minimumFractionDigits: 1, signDisplay: "exceptZero" });

const pourcent = (x) => (x === null || x === undefined ? "–" : POURCENT.format(x).replace(/\s/g, " "));
const points = (x) => (x === null || x === undefined ? "–" : `${ECART.format(100 * x)} pts`);
const lettre = (zone) => zone.slice(0, 1);
const adresse = (page, params) => `#/${page}?${new URLSearchParams(params)}`;

function lire(texte) {
  return `<details class="tb-lire"><summary>${icone("info")}Comment lire</summary>${texte}</details>`;
}

function axePourcent(p) {
  return { ...G.axeEuros(p), min: 0, max: 1, interval: 0.25, axisLabel: { color: p.muted, fontSize: 12, formatter: (v) => `${Math.round(v * 100)} %` } };
}

function bulle(p, contenu) {
  return { ...G.bulleEuros(p), formatter: contenu };
}

const ligneBulle = (couleur, nom, valeur) => `<div style="display:flex;gap:10px;justify-content:space-between;min-width:190px">
  <span style="display:inline-flex;align-items:center;gap:7px">${couleur ? `<span style="width:10px;height:10px;border-radius:3px;background:${couleur};display:inline-block"></span>` : ""}${echapper(nom)}</span>
  <b style="font-weight:600">${echapper(valeur)}</b></div>`;
const titreBulle = (t) => `<div style="font-size:12.5px;opacity:.75;margin-bottom:4px">${echapper(t)}</div>`;

// ------------------------------------------------------------------ Pareto
function graphePareto(el, pareto, p) {
  const postes = pareto.postes;
  const n = postes.length;
  // axe des rangs continu (0 à n) : chaque poste occupe [rang - 1, rang], ce qui permet des bandes jointives
  const zones = [];
  for (const x of postes) {
    const z = zones[zones.length - 1];
    if (z && z.zone === x.zone) z.fin = x.rang;
    else zones.push({ zone: x.zone, debut: x.rang - 1, fin: x.rang });
  }
  const opacites = [0.14, 0.08, 0.03];
  G.monter(el, {
    ...G.base(p), legend: { show: false },
    grid: { left: 6, right: 14, top: 26, bottom: 4, containLabel: true },
    tooltip: bulle(p, (liste) => {
      const x = postes[Math.floor([].concat(liste)[0].value[0])];
      if (!x) return "";
      return `${titreBulle(`${x.rang}. ${x.sous_categorie} · ${x.categorie}`)}${ligneBulle(p.sortie, "Part", pourcent(x.part))}
        ${ligneBulle(p.ink, "Part cumulée", pourcent(x.cumul))}${ligneBulle(null, "Montant", euros(x.montant))}
        ${ligneBulle(null, "Zone", x.zone)}`;
    }),
    xAxis: { type: "value", min: 0, max: Math.max(n, 1), interval: 1, axisLine: { lineStyle: { color: p.base } }, axisTick: { show: false },
      splitLine: { show: false }, axisLabel: { show: false } },
    yAxis: axePourcent(p),
    series: [
      { type: "bar", name: "Part", data: postes.map((x) => [x.rang - 0.5, x.part]), barMaxWidth: 18, barCategoryGap: "30%",
        itemStyle: { color: p.sortie, borderRadius: [4, 4, 0, 0] }, emphasis: { disabled: true },
        markArea: { silent: true, data: zones.map((z) => [
          { xAxis: z.debut, name: lettre(z.zone), itemStyle: { color: p.muted, opacity: opacites[["A", "B", "C"].indexOf(lettre(z.zone))] } },
          { xAxis: z.fin }]),
        label: { show: true, position: "insideTop", color: p.muted, fontSize: 12, fontWeight: 600 } } },
      { ...G.courbe(p.ink, postes.map((x) => [x.rang - 0.5, x.cumul]), { nom: "Part cumulée" }), symbol: "circle", symbolSize: 5 },
    ],
  });
}

function tableauPareto(pareto) {
  const lignes = pareto.postes.map((x) => `<tr>
      <td class="num td-rang">${x.rang}</td>
      <td class="td-nom"><a href="${adresse("explorateur", { categorie: x.categorie, sous_categorie: x.sous_categorie, type: "Dépense" })}">${echapper(x.sous_categorie)}</a>
        <small>${echapper(x.categorie)}</small></td>
      <td class="num montant">${euros(x.montant)}</td>
      <td class="num td-part">${pourcent(x.part)}</td>
      <td class="num">${pourcent(x.cumul)}</td>
      <td><span class="td-zone td-zone-${lettre(x.zone)}" title="${echapper(x.zone)}">${lettre(x.zone)}</span></td></tr>`).join("");
  return `<div class="cp-defile"><table class="table td-table" id="td-pareto-table">
      <thead><tr><th scope="col" class="num">Rang</th><th scope="col">Sous-catégorie</th><th scope="col" class="num">Montant</th>
        <th scope="col" class="num td-part">Part</th><th scope="col" class="num">Cumul</th><th scope="col">Zone</th></tr></thead>
      <tbody>${lignes}</tbody></table></div>`;
}

// ------------------------------------------------------------------ moyenne mobile
function grapheMobile(el, mm, p) {
  const mois = mm.mois;
  G.monter(el, {
    ...G.base(p), legend: { show: false },
    grid: { left: 6, right: 14, top: 22, bottom: 4, containLabel: true },
    tooltip: bulle(p, (liste) => {
      const m = mois[[].concat(liste)[0].dataIndex];
      return `${titreBulle(MOIS[m.mois - 1])}${ligneBulle(p.sortie, "Dépenses", euros(m.depenses))}
        ${ligneBulle(p.ink, "Moyenne mobile (3 mois)", euros(m.moyenne_mobile))}
        ${m.alerte ? `<div style="margin-top:4px;color:${p.warn}">▲ au-dessus de la moyenne (${pourcent(m.ecart)})</div>` : ""}`;
    }),
    xAxis: G.axeCategories(p, MOIS_COURTS),
    yAxis: G.axeEuros(p),
    series: [
      { ...G.barres(p.sortie, mois.map((m) => (m.alerte ? { value: m.depenses, label: { show: true } } : m.depenses)), { nom: "Dépenses" }),
        label: { show: false, position: "top", formatter: "▲", color: p.warn, fontSize: 11, distance: 3 },
        markLine: { silent: true, symbol: "none", label: { show: false },
          lineStyle: { color: p.muted, type: [4, 4], width: 1 }, data: mm.moyenne_depenses ? [{ yAxis: mm.moyenne_depenses }] : [] } },
      G.courbe(p.ink, mois.map((m) => m.moyenne_mobile), { nom: "Moyenne mobile (3 mois)" }),
    ],
  });
}

function alertes(mm) {
  const enAlerte = mm.mois.filter((m) => m.alerte);
  if (!enAlerte.length) {
    return `<ul class="td-alertes" id="td-alertes"><li class="tb-vide">Aucun mois au-dessus de la moyenne de plus de 15 %.</li></ul>`;
  }
  return `<ul class="td-alertes" id="td-alertes">${enAlerte.map((m) => `<li class="td-alerte">${icone("warning")}
      <span><b>${MOIS[m.mois - 1]}</b> au-dessus : <span class="montant">${euros(m.depenses)}</span>,
      ${pourcent(m.ecart)} de plus que la moyenne</span></li>`).join("")}</ul>`;
}

// ------------------------------------------------------------------ 50/30/20
function couleursNatures(p) {
  return { Besoin: p.series[0], Envie: p.series[1], "Épargne": p.series[2], "Non classé": p.muted };
}

function grapheRegle(el, regle, p) {
  const couleurs = couleursNatures(p);
  const lignes = ["Cible", "Réel"];
  G.monter(el, {
    ...G.base(p), legend: { show: false },
    grid: { left: 6, right: 14, top: 4, bottom: 4, containLabel: true },
    tooltip: { ...bulle(p, (liste) => {
      const parts = [].concat(liste);
      return `${titreBulle(parts[0].axisValue)}${parts.map((x) => ligneBulle(x.color, x.seriesName, pourcent(x.value))).join("")}`;
    }), axisPointer: { type: "none" } },
    xAxis: { ...axePourcent(p), splitLine: { show: false } },
    yAxis: { type: "category", data: lignes, inverse: true, axisLine: { show: false }, axisTick: { show: false },
      axisLabel: { color: p.ink2, fontSize: 12.5 } },
    series: regle.parts.map((x) => ({
      type: "bar", name: x.nature, stack: "regle", barWidth: 22, emphasis: { disabled: true },
      itemStyle: { color: couleurs[x.nature], borderColor: p.surface, borderWidth: 1 },
      data: [x.cible ?? 0, x.part ?? 0],
    })),
  });
}

/** Les douze mois en barres empilées à 100 %, avec les repères cumulés de la règle (50 %, puis 80 %). */
function grapheRegleMois(el, regle, p) {
  const couleurs = couleursNatures(p);
  const mois = ["janv.", "févr.", "mars", "avr.", "mai", "juin", "juil.", "août", "sept.", "oct.", "nov.", "déc."];
  const series = regle.parts.map((x, i) => ({
    type: "bar", name: x.nature, stack: "mois", barMaxWidth: 26, emphasis: { disabled: true },
    itemStyle: { color: couleurs[x.nature], borderColor: p.surface, borderWidth: 1 },
    data: regle.par_mois.map((m) => (m.total ? m.parts[i].part : null)),
  }));
  series[0].markLine = {
    silent: true, symbol: "none", label: { show: false },
    lineStyle: { color: p.ink2, type: [4, 4], width: 1 }, data: [{ yAxis: 0.5 }, { yAxis: 0.8 }],
  };
  G.monter(el, {
    ...G.base(p), legend: { show: false },
    tooltip: { ...bulle(p, (liste) => {
      const parts = [].concat(liste);
      const m = regle.par_mois[parts[0].dataIndex];
      if (!m.total) return `${titreBulle(parts[0].axisValue)}Aucune dépense`;
      return `${titreBulle(parts[0].axisValue)}${m.parts.map((x) => ligneBulle(couleurs[x.nature], x.nature,
        `${pourcent(x.part)} · ${euros(x.montant)}`)).join("")}`;
    }), axisPointer: { type: "shadow" } },
    xAxis: G.axeCategories(p, mois),
    yAxis: axePourcent(p),
    series,
  });
}

function tableauRegle(regle) {
  const lignes = regle.parts.map((x) => `<tr><th scope="row">${echapper(x.nature)}</th>
      <td class="num montant">${euros(x.montant)}</td><td class="num">${pourcent(x.part)}</td>
      <td class="num">${x.cible === null ? "–" : pourcent(x.cible)}</td><td class="num">${points(x.ecart)}</td></tr>`).join("");
  return `<div class="cp-defile"><table class="table td-table" id="td-5030-table">
      <thead><tr><th scope="col">Nature</th><th scope="col" class="num">Montant</th><th scope="col" class="num">Part</th>
        <th scope="col" class="num">Cible</th><th scope="col" class="num">Écart</th></tr></thead>
      <tbody>${lignes}</tbody>
      <tfoot><tr><th scope="row">Total</th><td class="num montant">${euros(regle.total)}</td><td class="num">${regle.total ? pourcent(1) : "–"}</td>
        <td></td><td></td></tr></tfoot></table></div>`;
}

function legende(elements) {
  return `<ul class="lg-legende">${elements.map(([couleur, nom, forme]) => `<li><span class="lg-pastille${forme ? ` lg-${forme}` : ""}"
    style="${forme === "pointille" ? `border-color:${couleur}` : `background:${couleur}`}"></span>${echapper(nom)}</li>`).join("")}</ul>`;
}

// ------------------------------------------------------------------ page
export async function afficher(conteneur, parametres) {
  const annee = parametres.annee;
  const r = await api.get(`/api/tendances?${new URLSearchParams({ annee })}`);
  const p = G.palette();
  const { pareto, moyenne_mobile: mm, cinquante_trente_vingt: regle } = r;
  const nbAlertes = mm.mois.filter((m) => m.alerte).length;
  const couleurs = couleursNatures(p);
  conteneur.innerHTML = `
    <div class="head"><div><h1>Tendances</h1>
      <div class="head-sub">Ce qui pèse, ce qui dérape et comment se répartissent les dépenses de ${annee} (vision budget).</div></div></div>
    <div class="tb-tuiles td-tuiles">
      <div class="tb-tuile" id="td-tuile-pareto"><span class="tb-titre">Concentration</span>
        <b class="tb-valeur">${pareto.zone_a} poste${pareto.zone_a > 1 ? "s" : ""} font 80 % des dépenses</b>
        <small>sur ${pareto.postes_positifs} sous-catégorie${pareto.postes_positifs > 1 ? "s" : ""} chiffrée${pareto.postes_positifs > 1 ? "s" : ""}</small></div>
      <div class="tb-tuile"><span class="tb-titre">Dépenses moyennes / mois</span>
        <b class="tb-valeur montant">${euros(mm.moyenne_depenses)}</b><small>sur les mois qui ont des dépenses</small></div>
      <div class="tb-tuile"><span class="tb-titre">Mois au-dessus de la moyenne</span>
        <b class="tb-valeur">${nbAlertes}</b><small>de plus de 15 %</small></div>
    </div>
    <div class="an-pile">
      <section class="card tb-carte"><h2>Pareto : les postes qui pèsent</h2>
        ${lire(`<p>Les sous-catégories de dépense, de la plus lourde à la plus légère (30 au plus). Les barres donnent la part
          de chacune dans les dépenses de l'année, la courbe la part cumulée, sur la même échelle. Les bandes grises
          marquent les zones : A, l'essentiel (jusqu'à 80 % cumulés) ; B, le secondaire (jusqu'à 95 %) ; C, le marginal.</p>`)}
        ${legende([[p.sortie, "Part de la sous-catégorie"], [p.ink, "Part cumulée"]])}
        <div class="td-graphique" id="td-g-pareto"></div>
        <h3 class="tb-h3">Les ${pareto.postes.length} premiers rangs</h3>
        ${pareto.postes.length ? tableauPareto(pareto) : '<p class="tb-vide">Aucune dépense cette année.</p>'}
      </section>
      <section class="card tb-carte"><h2>Moyenne mobile sur trois mois</h2>
        ${lire(`<p>Les barres sont les dépenses de chaque mois ; la courbe lisse les trois derniers mois. Le pointillé est la
          moyenne des mois qui ont des dépenses. Un mois qui la dépasse de plus de 15 % est marqué ▲ et listé sous le
          graphique. La moyenne mobile ne commence qu'en mars et ne court pas sur les mois à venir.</p>`)}
        ${legende([[p.sortie, "Dépenses du mois"], [p.ink, "Moyenne mobile (3 mois)"], [p.muted, "Moyenne de l'année", "pointille"]])}
        <div class="td-graphique" id="td-g-mobile"></div>
        ${alertes(mm)}
      </section>
      <section class="card tb-carte"><h2>Règle 50/30/20</h2>
        ${lire(`<p>Les dépenses de l'année réparties selon la nature de leur catégorie : besoins, envies, épargne. La règle
          vise 50 % de besoins, 30 % d'envies et 20 % d'épargne. « Non classé » réunit les catégories sans nature : en leur
          en donnant une dans les réglages, la répartition devient plus juste. Les catégories de revenu n'y comptent pas.</p>`)}
        ${legende(regle.parts.map((x) => [couleurs[x.nature], x.nature]))}
        <div class="td-g-regle" id="td-g-5030"></div>
        <h3 class="tb-h3">Mois par mois</h3>
        ${lire(`<p>Chaque barre est un mois, réparti à 100 % entre besoins, envies, épargne et non classé. Les deux
          pointillés sont les repères cumulés de la règle : la part des besoins devrait rester sous 50 %, besoins et
          envies ensemble sous 80 %. Un mois sans dépense reste vide.</p>`)}
        <div id="td-5030-mois-legende">${legende(regle.parts.map((x) => [couleurs[x.nature], x.nature]))}</div>
        <div class="td-graphique" id="td-g-5030-mois" role="img" aria-label="Besoins, envies et épargne, mois par mois"></div>
        ${tableauRegle(regle)}
      </section>
    </div>`;
  if (pareto.postes.length) graphePareto(conteneur.querySelector("#td-g-pareto"), pareto, p);
  else conteneur.querySelector("#td-g-pareto").remove();
  grapheMobile(conteneur.querySelector("#td-g-mobile"), mm, p);
  grapheRegle(conteneur.querySelector("#td-g-5030"), regle, p);
  grapheRegleMois(conteneur.querySelector("#td-g-5030-mois"), regle, p);
}

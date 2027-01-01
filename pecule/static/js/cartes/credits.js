// Les cartes des Crédits, en tête de la synthèse et copiables sur le Tableau de bord : « Mes crédits » (0.11.0 : ce qui
// reste dû en tout, les mensualités, les intérêts encore à payer, le mois où le dernier crédit se termine et la
// projection de tous les crédits ensemble), « La répartition des crédits » (0.12.0 : restant dû et mensualités par
// type, en anneaux), « La frise des crédits » (0.12.0 : chaque crédit de son début à sa dernière échéance) et « Fins
// de crédit et argent libéré » (0.16.0 : chaque fin de crédit et la mensualité qu'elle libère).
import * as G from "../graphiques.js";
import { dateCourte, echapper, euros } from "../format.js";
import { icone } from "../icones.js";
import { enregistrer } from "./index.js";

/** Les types de crédit, dans l'ordre des légendes, et la couleur de chacun (les cinq premières séries, puis des gris :
 * travaux, études et autre sont rares). */
export const TYPES = {
  immobilier: "Immobilier", consommation: "Prêt personnel", auto: "Auto, moto", renouvelable: "Renouvelable",
  carte: "Carte de crédit", travaux: "Travaux", etudes: "Études", autre: "Autre",
};
export function couleurType(famille, p = G.palette()) {
  const i = ["immobilier", "consommation", "auto", "renouvelable", "carte"].indexOf(famille);
  if (i >= 0) return p.series[i];
  return { travaux: p.ink2, etudes: p.muted, autre: p.base }[famille] || p.base;
}

/** « 2027-01 » → « janv. 2027 » ; long : « janvier 2027 ». */
export function nomMois(m, { long = false } = {}) {
  if (!m) return "";
  const d = new Date(Number(m.slice(0, 4)), Number(m.slice(5, 7)) - 1, 1);
  return d.toLocaleDateString("fr-FR", { month: long ? "long" : "short", year: "numeric" });
}

/** Les séries du graphique d'ensemble : les quatre plus gros restants, le reste réuni en « Autres crédits ». */
function regrouper(series) {
  const triees = [...series].sort((a, b) => b.valeurs[0] - a.valeurs[0]);
  if (triees.length <= 5) return triees;
  const autres = triees.slice(4);
  return [...triees.slice(0, 4), { nom: `Autres crédits (${autres.length})`,
    valeurs: autres[0].valeurs.map((_, i) => autres.reduce((s, x) => s + x.valeurs[i], 0)) }];
}

/** Les séries réunies par type de crédit, dans l'ordre des types (les couleurs de la répartition). */
function parType(series) {
  return Object.keys(TYPES).map((f) => {
    const siens = series.filter((x) => x.famille === f);
    return siens.length ? { nom: TYPES[f], famille: f,
      valeurs: siens[0].valeurs.map((_, i) => siens.reduce((s, x) => s + x.valeurs[i], 0)) } : null;
  }).filter(Boolean);
}

/** Le restant dû empilé, mois par mois : par crédit (les quatre plus gros, le reste réuni), ou par type. */
export function graphiqueEnsemble(el, projection, { types = false } = {}) {
  const p = G.palette();
  const series = types ? parType(projection.series) : regrouper(projection.series);
  const couleur = (s, i) => (types ? couleurType(s.famille, p) : p.series[i % p.series.length]);
  const option = {
    ...G.base(p),
    tooltip: G.bulleEuros(p, { titre: (m) => `Restant dû fin ${nomMois(m, { long: true })}` }),
    xAxis: G.axeCategories(p, projection.mois, { libelles: (m) => nomMois(m) }),
    yAxis: G.axeEuros(p, { min: 0 }),
    series: series.map((s, i) => ({ ...G.courbe(couleur(s, i), s.valeurs, { nom: s.nom }),
      stack: "restant", areaStyle: { color: couleur(s, i), opacity: 0.22 } })),
  };
  G.suivreLaLegende(G.monter(el, option), option);
}

/** Les mensualités payées chaque mois, empilées par type en marches : la pile descend à chaque crédit qui se termine. */
export function graphiqueMensualites(el, projection) {
  const p = G.palette();
  const series = parType(projection.series.map((s) => ({ ...s, valeurs: s.mensualites || s.valeurs.map(() => 0) })));
  const option = {
    ...G.base(p),
    tooltip: G.bulleEuros(p, { titre: (m) => `Mensualités de ${nomMois(m, { long: true })}` }),
    grid: { ...G.base(p).grid, right: 30 },                   // la dernière date tient (axe sans marge aux bords)
    xAxis: { ...G.axeCategories(p, projection.mois, { libelles: (m) => nomMois(m) }), boundaryGap: false },
    yAxis: G.axeEuros(p, { min: 0 }),
    series: series.map((s) => {
      const c = couleurType(s.famille, p);
      // Un type sans échéance ce mois-là ne trace rien (sinon son trait courrait sur le haut de la pile).
      return { ...G.courbe(c, s.valeurs.map((v) => v || null), { nom: s.nom, marches: true }), stack: "mensualites", areaStyle: { color: c, opacity: 0.35 } };
    }),
  };
  G.suivreLaLegende(G.monter(el, option), option);
}

export function tuiles(t) {
  const tuile = (titre, valeur, note, id) => `<div class="tb-tuile" id="${id}"><span class="tb-titre">${titre}</span>
    <b class="tb-valeur">${valeur}</b>${note ? `<small>${note}</small>` : ""}</div>`;
  return `<div class="tb-tuiles" id="cr-tuiles">
    ${tuile("Restant dû", `<span class="montant">${euros(t.restant)}</span>`, `${t.en_cours} crédit${t.en_cours > 1 ? "s" : ""} en cours, estimé aujourd'hui`, "cr-t-restant")}
    ${tuile("Mensualités", `<span class="montant">${euros(t.mensualites)}</span>`, "par mois", "cr-t-mensualites")}
    ${tuile("Intérêts restants", `<span class="montant">${euros(t.interets_restants)}</span>`, "d'ici la dernière échéance", "cr-t-interets")}
    ${tuile("Libre de crédits", t.fin ? echapper(nomMois(t.fin, { long: true })) : "–", t.fin ? "à ce rythme, sans nouvel emprunt" : "", "cr-t-fin")}
    ${t.plafonds ? tuile("Disponible", `<span class="montant">${euros(t.disponible)}</span>`, `sur <span class="montant">${euros(t.plafonds)}</span> de crédits renouvelables`, "cr-t-disponible") : ""}
  </div>`;
}

export function syntheseCredits(d) {
  const lire = `<details class="tb-lire"><summary>${icone("info")}Comment lire</summary>
    <p>Le restant dû de chaque crédit est celui donné par la banque à une date, diminué des échéances passées depuis
    (calculées avec le taux et la mensualité). La courbe empile ce qui reste dû par type de crédit (les couleurs de la
    répartition), fin de mois par fin de mois, jusqu'à la dernière échéance. Un crédit renouvelable sans mensualité fixe compte par ses achats en
    plusieurs fois.</p><p>Le second graphique montre ce que coûtent les crédits chaque mois : la pile baisse d'une marche à
    chaque crédit qui se termine. Un remboursement anticipé raccourcit sa barre ou l'abaisse, selon son effet.</p>
    <p>Un clic sur un type dans la légende le masque, et le graphique se resserre sur la durée des crédits qui restent.</p></details>`;
  if (!d.totaux.nombre) {
    return `${lire}<p class="tb-vide" id="cr-graphique-vide">Aucun crédit : ajoute-les dans <a href="#/credits">Crédits</a>.</p>`;
  }
  return `${lire}${tuiles(d.totaux)}${endettement(d.endettement)}
    ${d.projection.series.length ? `<h4 class="cr-graphe-titre">Restant dû</h4>
      <div class="cr-ensemble" id="cr-ensemble" role="img" aria-label="Restant dû de tous les crédits, mois par mois"></div>
      <h4 class="cr-graphe-titre">Mensualités par mois</h4>
      <div class="cr-ensemble cr-mensualites" id="cr-mensualites" role="img" aria-label="Mensualités de tous les crédits, mois par mois"></div>`
    : '<p class="tb-vide">Tous les crédits sont remboursés.</p>'}`;
}

/** Le taux d'endettement : les mensualités sur les revenus d'un mois, en jauge, avec le repère de 35 %. */
export function endettement(e) {
  if (!e || !e.mensualites) return "";
  if (!e.taux) {
    return `<p class="cr-endettement-vide" id="cr-endettement">${icone("info")}Pour le taux d'endettement, déclare tes revenus
      récurrents (page Revenus) ou importe ton journal.</p>`;
  }
  const pc = (x) => `${(x * 100).toFixed(1).replace(".", ",")} %`;
  const echelle = Math.max(0.5, Math.ceil(e.taux * 10) / 10);   // la jauge va jusqu'à 50 % (plus si dépassé)
  const etat = e.taux > e.seuil ? "cr-endet-haut" : e.taux > e.seuil - 0.05 ? "cr-endet-limite" : "cr-endet-ok";
  const source = e.source === "revenus" ? "revenus récurrents" : "revenus moyens du journal (12 derniers mois)";
  return `<div class="cr-endettement ${etat}" id="cr-endettement">
    <div class="cr-endet-tete"><span>Taux d'endettement</span><b>${pc(e.taux)}</b></div>
    <div class="cr-endet-jauge" role="meter" aria-valuemin="0" aria-valuemax="${Math.round(echelle * 100)}"
      aria-valuenow="${Math.round(e.taux * 100)}" aria-label="Taux d'endettement : ${pc(e.taux)}">
      <span class="cr-endet-rempli" style="width:${Math.min(100, (e.taux / echelle) * 100)}%"></span>
      <span class="cr-endet-repere" style="left:${(e.seuil / echelle) * 100}%" title="Repère : ${pc(e.seuil)}"></span>
    </div>
    <small><span class="montant">${euros(e.mensualites)}</span> de mensualités sur <span class="montant">${euros(e.revenus)}</span>
      de ${source} par mois · repère des banques : ${pc(e.seuil)}${e.taux > e.seuil ? " (dépassé)" : ""}</small></div>`;
}

// ------------------------------------------------------------------ fins de crédit

/** Les fins de crédit à venir, en frise verticale : le mois, la mensualité libérée, le total libéré depuis aujourd'hui. */
export function fins(d) {
  const lib = d.liberations || [];
  if (!lib.length) return '<p class="tb-vide" id="cr-fins-vide">Aucune fin de crédit à venir.</p>';
  const nomCourt = (m) => nomMois(m, { long: true });
  return `<details class="tb-lire"><summary>${icone("info")}Comment lire</summary>
      <p>Chaque étape est un mois où un crédit se termine (dernière échéance estimée, au rythme des mensualités) : la
      mensualité qui s'en va et, à droite, tout ce qui sera libéré chaque mois à partir de là. Les charges reliées à
      un crédit s'arrêtent d'elles-mêmes à sa fin : la Prévision les retire déjà.</p></details>
    <ol class="cr-fins" id="cr-fins">${lib.map((x) => `<li data-mois="${x.mois}">
      <span class="cr-fins-point" aria-hidden="true"></span>
      <div class="cr-fins-quand"><b>${echapper(nomCourt(x.mois))}</b>
        <a href="#/prevision?annee=${x.mois.slice(0, 4)}" title="Ouvrir la Prévision ${x.mois.slice(0, 4)}">Prévision</a></div>
      <div class="cr-fins-quoi">${x.credits.map((c) => `<span>${echapper(c.nom)}</span>`).join("")}</div>
      <div class="cr-fins-montant"><b class="montant revenu">+${euros(x.montant)}</b><small>par mois</small></div>
      <div class="cr-fins-cumul"><span class="montant">${euros(x.cumul)}</span><small>libérés en tout</small></div>
    </li>`).join("")}</ol>`;
}

// ------------------------------------------------------------------ répartition

function anneau(el, titre, lignes, cle) {
  const p = G.palette();
  const total = lignes.reduce((s, x) => s + x[cle], 0);
  G.monter(el, {
    ...G.base(p),
    legend: { show: false },
    tooltip: { trigger: "item", confine: true, backgroundColor: p.surface, borderColor: p.hair, borderWidth: 1,
      padding: [8, 10], textStyle: { color: p.ink, fontFamily: p.police, fontSize: 13 },
      extraCssText: "border-radius:8px;box-shadow:0 8px 24px rgba(0,0,0,.14);",
      formatter: (x) => `<div style="font-size:12.5px;opacity:.75;margin-bottom:4px">${echapper(titre)}</div>
        <b>${echapper(x.name)}</b> : ${echapper(euros(x.value))} (${Math.round(x.percent)} %)` },
    series: [{
      type: "pie", radius: ["56%", "82%"], center: ["50%", "50%"], avoidLabelOverlap: true, label: { show: false },
      itemStyle: { borderColor: p.surface, borderWidth: 2, borderRadius: 4 }, emphasis: { scale: false },
      data: lignes.filter((x) => x[cle] > 0).map((x) => ({ name: TYPES[x.famille] || x.famille, value: x[cle],
        itemStyle: { color: couleurType(x.famille, p) } })),
    }],
    graphic: [{ type: "text", left: "center", top: "center", style: { text: euros(total, { centimes: false }),
      fill: p.ink, font: `600 17px ${p.police}`, textAlign: "center" } }],
  });
}

export function repartition(d) {
  const lignes = d.repartition;
  if (!lignes.length) return '<p class="tb-vide" id="cr-repartition-vide">Aucun crédit en cours.</p>';
  const restant = lignes.reduce((s, x) => s + x.restant, 0);
  const mensualites = lignes.reduce((s, x) => s + x.mensualites, 0);
  const part = (v, t) => (t ? `${Math.round((v / t) * 100)} %` : "–");
  return `<details class="tb-lire"><summary>${icone("info")}Comment lire</summary>
      <p>Le premier anneau partage ce qui reste dû aujourd'hui entre les types de crédit, le second partage les
      mensualités : un petit crédit renouvelable peut peser peu dans le restant dû et beaucoup chaque mois.</p></details>
    <div class="cr-anneaux">
      <figure><figcaption>Restant dû</figcaption><div class="cr-anneau" id="cr-anneau-restant" role="img"
        aria-label="Restant dû par type de crédit"></div></figure>
      <figure><figcaption>Mensualités</figcaption><div class="cr-anneau" id="cr-anneau-mensualites" role="img"
        aria-label="Mensualités par type de crédit"></div></figure>
    </div>
    <div class="cp-defile"><table class="table cr-repartition" id="cr-repartition"><thead><tr><th>Type</th><th class="num">Restant dû</th>
      <th class="num">Part</th><th class="num">Mensualités</th><th class="num">Part</th></tr></thead>
      <tbody>${lignes.map((x) => `<tr><td><span class="cr-pastille" style="--c:${couleurType(x.famille)}"></span>${
  echapper(TYPES[x.famille] || x.famille)} <small>(${x.nombre})</small></td>
        <td class="num montant">${euros(x.restant)}</td><td class="num">${part(x.restant, restant)}</td>
        <td class="num montant">${euros(x.mensualites)}</td><td class="num">${part(x.mensualites, mensualites)}</td></tr>`).join("")}</tbody></table></div>`;
}

export function monterRepartition(corps, d) {
  const r = corps.querySelector("#cr-anneau-restant");
  if (r) anneau(r, "Restant dû", d.repartition, "restant");
  const m = corps.querySelector("#cr-anneau-mensualites");
  if (m) anneau(m, "Mensualités", d.repartition, "mensualites");
}

// ------------------------------------------------------------------ frise

const enMs = (iso) => new Date(`${iso}T12:00:00`).getTime();
const finDuMois = (m) => { const [a, mm] = m.split("-").map(Number); return new Date(a, mm, 0, 12).getTime(); };

const SOLDE_MONTRE = 183 * 24 * 3600 * 1000;      // un crédit soldé reste sur la frise six mois

/** Les crédits de la frise : de leur début (à défaut, du premier prélèvement vu au journal) à leur dernière échéance
 * estimée ; ceux soldés depuis moins de six mois s'arrêtent au jour où ils l'ont été. */
export function lignesFrise(credits, aujourdhui = new Date()) {
  const maintenant = aujourdhui.getTime();
  return credits.map((c) => {
    const k = c.calcul;
    const vus = [c.journal?.premier?.slice(0, 10), c.restant_au].filter(Boolean).sort();
    const debut = Math.min(c.debut ? enMs(c.debut) : vus.length ? enMs(vus[0]) : maintenant, maintenant);
    if (k.solde_le) return maintenant - enMs(k.solde_le) <= SOLDE_MONTRE ? { c, debut, fin: enMs(k.solde_le), solde: true } : null;
    const fin = k.fin_estimee ? finDuMois(k.fin_estimee) : null;
    return fin && fin >= maintenant ? { c, debut, fin } : null;
  }).filter(Boolean).sort((a, b) => a.fin - b.fin);
}

export function frise(d) {
  const lignes = lignesFrise(d.credits);
  if (!lignes.length) return '<p class="tb-vide" id="cr-frise-vide">Aucun crédit en cours.</p>';
  const types = [...new Set(lignes.map((x) => x.c.famille))];
  const sansDebut = lignes.filter((x) => !x.c.debut).map((x) => `« ${echapper(x.c.nom)} »`);
  return `<details class="tb-lire"><summary>${icone("info")}Comment lire</summary>
      <p>Une barre par crédit, de sa souscription à sa dernière échéance estimée (au rythme des mensualités). La partie
      pâle est déjà derrière, le trait vertical marque aujourd'hui. Les crédits qui finissent le plus tôt sont en haut :
      chaque fin de barre est une mensualité qui disparaît du budget. Un crédit soldé reste affiché six mois, tout pâle.</p></details>
    <p class="cr-legende">${types.map((f) => `<span><span class="cr-pastille" style="--c:${couleurType(f)}"></span>${
  echapper(TYPES[f] || f)}</span>`).join("")}</p>
    <div class="cr-frise" id="cr-frise" role="img" aria-label="Frise des crédits, de leur début à leur dernière échéance"
      style="height:${70 + lignes.length * 38}px"></div>
    ${sansDebut.length ? `<p class="an-note" id="cr-frise-note">Date de début inconnue pour ${sansDebut.join(", ")} : la barre part du premier
      prélèvement vu au journal ou, à défaut, de la date du restant dû. Remplis « Souscrit le » dans sa fiche pour la corriger.</p>` : ""}`;
}

export function monterFrise(el, credits) {
  const p = G.palette();
  const lignes = lignesFrise(credits);
  const maintenant = Date.now();
  const mois = (ms) => new Date(ms).toLocaleDateString("fr-FR", { month: "long", year: "numeric" });
  G.monter(el, {
    ...G.base(p),
    legend: { show: false },
    grid: { left: 6, right: 84, top: 24, bottom: 4, containLabel: true },
    tooltip: { trigger: "item", confine: true, backgroundColor: p.surface, borderColor: p.hair, borderWidth: 1,
      padding: [8, 10], textStyle: { color: p.ink, fontFamily: p.police, fontSize: 13 },
      extraCssText: "border-radius:8px;box-shadow:0 8px 24px rgba(0,0,0,.14);",
      formatter: (x) => {
        const { c, debut, fin, solde } = lignes[x.dataIndex];
        const k = c.calcul;
        return `<div style="font-size:12.5px;opacity:.75;margin-bottom:4px">${echapper(TYPES[c.famille] || c.famille)}</div>
          <b>${echapper(c.nom)}</b><br>${c.debut ? `du ${echapper(dateCourte(c.debut))}` : `vu depuis ${echapper(mois(debut))}`} ${solde ? `· soldé le ${echapper(dateCourte(c.calcul.solde_le))}` : `à ${echapper(mois(fin))}
          (${k.mois_restants} échéance${k.mois_restants > 1 ? "s" : ""})`}<br>reste <b>${echapper(euros(k.restant_estime))}</b>,
          ${solde ? "c'est fini" : `${echapper(euros(k.mensualite_effective ?? c.mensualite))} par mois`}`;
      } },
    xAxis: { type: "time", min: Math.min(...lignes.map((x) => x.debut)), max: Math.max(...lignes.map((x) => x.fin)),
      axisLine: { lineStyle: { color: p.base } }, splitLine: { lineStyle: { color: p.hair } },
      axisLabel: { color: p.muted, fontSize: 12, hideOverlap: true, formatter: "{yyyy}" } },
    yAxis: { type: "category", inverse: true, data: lignes.map((x) => x.c.nom), axisTick: { show: false },
      axisLine: { show: false }, axisLabel: { color: p.ink2, fontSize: 12.5, lineHeight: 15, width: el.clientWidth < 500 ? 105 : 170, overflow: "break" } },
    series: [{
      type: "custom", encode: { x: [1, 2], y: 0 },
      data: lignes.map((x, i) => [i, x.debut, x.fin]),
      renderItem(params, api) {
        const y = api.value(0);
        const a = api.coord([api.value(1), y]);
        const b = api.coord([api.value(2), y]);
        const n = api.coord([maintenant, y]);
        const h = Math.min(18, api.size([0, 1])[1] * 0.55);
        const x = lignes[params.dataIndex];
        const couleur = couleurType(x.c.famille, p);
        const milieu = Math.max(a[0], Math.min(n[0], b[0]));
        return { type: "group", children: [
          { type: "rect", shape: { x: a[0], y: a[1] - h / 2, width: Math.max(x.solde ? 4 : 0, milieu - a[0]), height: h, r: [4, 0, 0, 4] },
            style: { fill: couleur, opacity: 0.28 } },
          { type: "rect", shape: { x: milieu, y: a[1] - h / 2, width: x.solde ? 0 : Math.max(4, b[0] - milieu), height: h, r: [0, 4, 4, 0] },
            style: { fill: couleur } },
          { type: "text", style: { text: x.solde ? "soldé" : new Date(x.fin).toLocaleDateString("fr-FR", { month: "short", year: "numeric" }),
            x: Math.max(b[0], milieu + 4) + 6, y: a[1], textVerticalAlign: "middle", fill: p.ink2, font: `500 12px ${p.police}` } },
        ] };
      },
      markLine: { symbol: "none", silent: true, animation: false, data: [{ xAxis: maintenant }],
        lineStyle: { color: p.ink2, type: [4, 3], width: 1 },
        label: { formatter: "aujourd'hui", color: p.muted, fontSize: 11.5, position: "start" } },
    }],
  });
}

enregistrer({
  id: "credits-repartition", titre: "La répartition des crédits", page: "credits",
  async afficher(corps, ctx) {
    const d = await ctx.charger("/api/credits");
    corps.innerHTML = repartition(d);
    monterRepartition(corps, d);
  },
});

enregistrer({
  id: "credits-frise", titre: "La frise des crédits", page: "credits",
  async afficher(corps, ctx) {
    const d = await ctx.charger("/api/credits");
    corps.innerHTML = frise(d);
    const el = corps.querySelector("#cr-frise");
    if (el) monterFrise(el, d.credits);
  },
});

enregistrer({
  id: "credits-fins", titre: "Fins de crédit et argent libéré", page: "credits", largeur: "moitie",
  async afficher(corps, ctx) {
    corps.innerHTML = fins(await ctx.charger("/api/credits"));
  },
});

enregistrer({
  id: "credits", titre: "Mes crédits", page: "credits",
  async afficher(corps, ctx) {
    const d = await ctx.charger("/api/credits");
    corps.innerHTML = syntheseCredits(d);
    const el = corps.querySelector("#cr-ensemble");
    if (el) graphiqueEnsemble(el, d.projection, { types: true });
    const m = corps.querySelector("#cr-mensualites");
    if (m) graphiqueMensualites(m, d.projection);
  },
});

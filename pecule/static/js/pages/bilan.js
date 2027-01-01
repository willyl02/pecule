// Le bilan du mois (spec lot 6 § 6.5) : l'analyse écrite par Claude, les chiffres face à « d'habitude », ce qui a
// bougé, besoin / envie / épargne, les plus grosses dépenses et le patrimoine. Vision budget, au dernier relevé.
import * as api from "../api.js";
import { MOIS, dateCourte, echapper, euros } from "../format.js";
import * as G from "../graphiques.js";
import { icone } from "../icones.js";
import { contexte } from "../cartes/index.js";
import { afficherZone, outilsVue } from "../cartes/vue.js";
import { donneesBilan } from "../cartes/bilan.js";

const POURCENT = new Intl.NumberFormat("fr-FR", { style: "percent", minimumFractionDigits: 1, maximumFractionDigits: 1 });
const pourcent = (x) => (x === null || x === undefined ? "–" : POURCENT.format(x).replace(/\s/g, " "));
const nomMois = (m) => `${MOIS[Number(m.slice(5, 7)) - 1]} ${m.slice(0, 4)}`;

function lire(texte) {
  return `<details class="tb-lire"><summary>${icone("info")}Comment lire</summary>${texte}</details>`;
}

function tuiles(b) {
  const h = b.habitude;
  const c = b.chiffres;
  const tuile = (titre, valeur, habitude) => `<div class="tb-tuile"><span class="tb-titre">${titre}</span>
    <b class="tb-valeur">${valeur}</b><small>${h ? `d'habitude : ${habitude}` : "pas encore d'habitude (premier mois)"}</small></div>`;
  return `<section class="tb-tuiles" id="bi-tuiles" aria-label="Les chiffres du mois">
      ${tuile("Revenus", `<span class="montant">${euros(c.revenus)}</span>`, h && euros(h.revenus))}
      ${tuile("Dépenses", `<span class="montant">${euros(c.depenses)}</span>`, h && euros(h.depenses))}
      ${tuile("Solde du mois", `<span class="montant">${euros(c.solde, { signe: true })}</span>`, h && euros(h.solde, { signe: true }))}
      ${tuile("Taux d'épargne", pourcent(c.taux_epargne), h && pourcent(h.taux_epargne))}
    </section>`;
}

function legende(elements) {
  return `<ul class="lg-legende">${elements.map(([couleur, nom]) => `<li><span class="lg-pastille" style="background:${couleur}"></span>${echapper(nom)}</li>`).join("")}</ul>`;
}

function couleursNatures(p) {
  return { Besoin: p.series[0], Envie: p.series[1], "Épargne": p.series[2], "Non classé": p.muted };
}

function grapheNatures(el, n, p) {
  if (!el || typeof echarts === "undefined") return;
  const couleurs = couleursNatures(p);
  G.monter(el, {
    ...G.base(p), legend: { show: false },
    grid: { left: 6, right: 14, top: 4, bottom: 4, containLabel: true },
    tooltip: { ...G.bulleEuros(p), axisPointer: { type: "none" }, formatter: (liste) => [].concat(liste)
      .map((x) => `${echapper(x.seriesName)} : <b>${pourcent(x.value)}</b>`).join("<br>") },
    xAxis: { type: "value", min: 0, max: 1, interval: 0.25, splitLine: { show: false },
      axisLabel: { color: p.muted, fontSize: 12, formatter: (v) => `${Math.round(v * 100)} %` } },
    yAxis: { type: "category", data: ["Cible", "Ce mois-ci"], inverse: true, axisLine: { show: false }, axisTick: { show: false },
      axisLabel: { color: p.ink2, fontSize: 12.5 } },
    series: n.parts.map((x) => ({ type: "bar", name: x.nature, stack: "n", barWidth: 22, emphasis: { disabled: true },
      itemStyle: { color: couleurs[x.nature], borderColor: p.surface, borderWidth: 1 }, data: [x.cible ?? 0, x.part ?? 0] })),
  });
}

function carteNatures(b, p) {
  const couleurs = couleursNatures(p);
  const lignes = b.natures.parts.map((x) => `<tr><th scope="row">${echapper(x.nature)}</th><td class="num montant">${euros(x.montant)}</td>
      <td class="num">${pourcent(x.part)}</td><td class="num">${x.cible === null ? "–" : pourcent(x.cible)}</td></tr>`).join("");
  return `<section class="card tb-carte"><h2>Besoins, envies, épargne</h2>
      ${legende(b.natures.parts.map((x) => [couleurs[x.nature], x.nature]))}
      <div class="td-g-regle" id="bi-g-natures" role="img" aria-label="Besoins, envies et épargne du mois face à la cible"></div>
      <div class="cp-defile"><table class="table td-table"><thead><tr><th scope="col">Nature</th><th scope="col" class="num">Montant</th>
        <th scope="col" class="num">Part</th><th scope="col" class="num">Cible</th></tr></thead><tbody>${lignes}</tbody></table></div>
      ${lire("<p>Les dépenses du mois selon la nature de leur catégorie, face à la règle 50/30/20 (comme dans Tendances).</p>")}</section>`;
}

function carteGrosses(b) {
  const lignes = b.plus_grosses.map((x) => `<tr><td>${dateCourte(x.date)}</td><th scope="row">${echapper(x.libelle)}</th>
      <td>${echapper(x.categorie)}<small>${echapper(x.sous_categorie)}</small></td><td class="num"><b class="montant">${euros(x.montant)}</b></td></tr>`).join("");
  return `<section class="card tb-carte"><h2>Les plus grosses dépenses</h2>${lignes
    ? `<div class="cp-defile"><table class="table bi-table" id="bi-grosses"><thead><tr><th scope="col">Date</th><th scope="col">Libellé</th>
        <th scope="col">Catégorie</th><th scope="col" class="num">Montant</th></tr></thead><tbody>${lignes}</tbody></table></div>`
    : '<p class="tb-vide" id="bi-grosses">Aucune dépense ce mois-ci.</p>'}</section>`;
}

function cartePatrimoine(b) {
  const pa = b.patrimoine;
  return `<section class="card tb-carte" id="bi-patrimoine"><h2>Le patrimoine</h2>${pa
    ? `<p class="bi-patrimoine">Fin ${nomMois(b.mois)} : <b class="montant">${euros(pa.net)}</b>${pa.variation === null
      ? "" : `, soit <b class="montant">${euros(pa.variation, { signe: true })}</b> sur le mois`}.${pa.dont_credits ? ` Ce qui reste dû sur les crédits y est compté : <span class="montant">${euros(pa.dont_credits)}</span>.` : ""}
      <a href="#/patrimoine">Le détail dans Patrimoine</a></p>`
    : '<p class="tb-vide">Pas de patrimoine calculé pour ce mois.</p>'}</section>`;
}

export async function afficher(conteneur, parametres) {
  const ctx = contexte({ annee: parametres.annee, page: "bilan", query: parametres.query,
    recharger: () => afficher(conteneur, parametres) });
  const b = await donneesBilan(ctx);
  if (!b.mois) {
    conteneur.innerHTML = `<div class="bi-page"><div class="head"><div><h1>Bilan du mois</h1></div></div>
      <p class="msg">Pas encore d'opération : <a href="#/importer">importe un relevé</a> pour faire le bilan d'un mois.</p></div>`;
    return;
  }
  const p = G.palette();
  const options = b.disponibles.slice().reverse().map((m) => `<option value="${m}"${m === b.mois ? " selected" : ""}>${nomMois(m)}</option>`).join("");
  const fleche = (cible, nom, titre) => (cible ? `<button type="button" class="btn btn-ghost btn-icone" data-mois="${cible}" title="${titre}">${icone(nom, titre)}</button>`
    : `<button type="button" class="btn btn-ghost btn-icone" disabled title="${titre}">${icone(nom, titre)}</button>`);
  conteneur.innerHTML = `<div class="bi-page">
    <div class="head"><div><h1>Bilan du mois</h1><div class="head-sub">${nomMois(b.mois)}, en vision budget.</div></div>
      <div class="head-tools bi-choix">${fleche(b.precedent, "left", "Mois précédent")}
        <select id="bi-mois" aria-label="Mois du bilan">${options}</select>${fleche(b.suivant, "right", "Mois suivant")}
        <a class="btn" id="bi-annee" href="#/bilan-annee?annee=${b.mois.slice(0, 4)}">${icone("calendar")}Bilan de l'année ${b.mois.slice(0, 4)}</a></div></div>
    ${b.complet ? "" : `<p class="an-note">${icone("info")}<span>Mois en cours : chiffres au relevé du ${dateCourte(b.au)}.</span></p>`}
    <div class="carte-grille" id="bi-cartes-haut"></div>
    ${tuiles(b)}
    <div class="an-pile"><div class="carte-grille" id="bi-cartes-ecarts"></div>${carteNatures(b, p)}${carteGrosses(b)}${cartePatrimoine(b)}</div></div>`;
  grapheNatures(conteneur.querySelector("#bi-g-natures"), b.natures, p);
  outilsVue(conteneur, "bilan", () => afficher(conteneur, parametres));
  Promise.all([afficherZone(conteneur.querySelector("#bi-cartes-haut"), "bilan-haut", ctx),
    afficherZone(conteneur.querySelector("#bi-cartes-ecarts"), "bilan-ecarts", ctx)]);
  const page = conteneur.querySelector(".bi-page");
  const aller = (m) => { location.hash = `#/bilan?${new URLSearchParams({ mois: m })}`; };
  page.addEventListener("click", async (ev) => {
    const nav = ev.target.closest("[data-mois]");
    if (nav) aller(nav.dataset.mois);
  });
  page.querySelector("#bi-mois").addEventListener("change", (ev) => aller(ev.target.value));
}

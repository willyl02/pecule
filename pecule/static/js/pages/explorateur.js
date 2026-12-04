// Explorateur : une sélection d'opérations (période, type, catégorie, sous-catégorie, compte, hors budget) et ce
// qu'elle pèse (docs/reference/analyse.md § 3). Les filtres sont gardés dans l'adresse ; l'année est celle du haut.
import * as api from "../api.js";
import { MOIS, dateCourte, echapper, euros } from "../format.js";
import * as G from "../graphiques.js";

const MOIS_COURTS = ["janv.", "févr.", "mars", "avr.", "mai", "juin", "juil.", "août", "sept.", "oct.", "nov.", "déc."];
const POURCENT = new Intl.NumberFormat("fr-FR", { style: "percent", minimumFractionDigits: 1, maximumFractionDigits: 1 });
const EVOLUTION = new Intl.NumberFormat("fr-FR", { style: "percent", maximumFractionDigits: 1, signDisplay: "exceptZero" });
const CHAMPS = ["periode", "type", "categorie", "sous_categorie", "compte"];
const A_CLASSER = "À classer";

const pourcent = (x) => (x === null || x === undefined ? "–" : POURCENT.format(x).replace(/\s/g, " "));
const evolution = (x) => (x === null || x === undefined ? "–" : EVOLUTION.format(x).replace(/\s/g, " "));
const option = (valeur, libelle, choisie) => `<option value="${echapper(valeur)}" ${valeur === choisie ? "selected" : ""}>${echapper(libelle ?? valeur)}</option>`;

/** Les filtres lus dans l'adresse ; une valeur vide veut dire « tous ». */
function lireFiltres(query) {
  const f = Object.fromEntries(CHAMPS.map((c) => [c, query.get(c) || ""]));
  f.hors_budget = query.get("hors_budget") === "true";
  if (!f.categorie) f.sous_categorie = "";
  return f;
}

function adresseDes(filtres) {
  const params = new URLSearchParams();
  for (const c of CHAMPS) if (filtres[c] && !(c === "periode" && filtres[c] === "Année entière")) params.set(c, filtres[c]);
  if (filtres.hors_budget) params.set("hors_budget", "true");
  const texte = params.toString();
  return `#/explorateur${texte ? `?${texte}` : ""}`;
}

function sousCategories(categories, filtres) {
  const cat = categories.find((c) => c.nom === filtres.categorie);
  const noms = (cat?.sous_categories || []).map((s) => s.nom);
  if (!noms.includes(A_CLASSER)) noms.push(A_CLASSER);
  // une sous-catégorie venue de l'adresse (lien de l'Analyse) reste choisie même si la liste ne l'a pas
  if (filtres.sous_categorie && !noms.includes(filtres.sous_categorie)) noms.push(filtres.sous_categorie);
  return `<option value="">Toutes les sous-catégories</option>${noms.map((n) => option(n, n, filtres.sous_categorie)).join("")}`;
}

function formulaire(filtres, periodes, categories, comptes) {
  const nomsCat = categories.map((c) => c.nom);
  if (!nomsCat.includes(A_CLASSER)) nomsCat.push(A_CLASSER);
  if (filtres.categorie && !nomsCat.includes(filtres.categorie)) nomsCat.push(filtres.categorie);
  const nomsComptes = comptes.map((c) => c.nom);
  if (filtres.compte && !nomsComptes.includes(filtres.compte)) nomsComptes.push(filtres.compte);
  return `<form class="ex-filtres" id="ex-filtres" role="search" aria-label="Filtres de l'explorateur">
      <select name="periode" aria-label="Période">${periodes.map((p) => option(p, p, filtres.periode || "Année entière")).join("")}</select>
      <select name="type" aria-label="Type">${[["", "Revenus et dépenses"], ["Dépense", "Dépenses"], ["Revenu", "Revenus"]]
        .map(([v, l]) => option(v, l, filtres.type)).join("")}</select>
      <select name="categorie" aria-label="Catégorie"><option value="">Toutes les catégories</option>${nomsCat.map((n) => option(n, n, filtres.categorie)).join("")}</select>
      <select name="sous_categorie" aria-label="Sous-catégorie" ${filtres.categorie ? "" : "disabled"}>${sousCategories(categories, filtres)}</select>
      <select name="compte" aria-label="Compte"><option value="">Tous les comptes</option>${nomsComptes.map((n) => option(n, n, filtres.compte)).join("")}</select>
      <label class="check"><input type="checkbox" name="hors_budget" ${filtres.hors_budget ? "checked" : ""}> Inclure le hors budget</label>
    </form>`;
}

function tuiles(r, filtres, annee) {
  const genre = filtres.type === "Revenu" ? "revenu" : "";
  const t = (titre, valeur, note) => `<div class="tb-tuile"><span class="tb-titre">${titre}</span>
    <b class="tb-valeur">${valeur}</b>${note ? `<small>${note}</small>` : ""}</div>`;
  return `<div class="tb-tuiles ex-tuiles">
    <div class="tb-tuile"><span class="tb-titre">Total</span>
      <b class="tb-valeur montant ${genre}" id="ex-total" data-valeur="${r.total}">${euros(r.total)}</b>
      <small>${r.nombre} opération${r.nombre > 1 ? "s" : ""}</small></div>
    ${t("Montant moyen", `<span class="montant">${euros(r.moyenne)}</span>`, "par opération")}
    ${t("Plus grosse opération", `<span class="montant">${euros(r.plus_grosse)}</span>`, "")}
    ${t("Moyenne par mois", `<span class="montant">${euros(r.moyenne_par_mois)}</span>`, `sur ${r.mois_couverts} mois`)}
    ${t("Part de l'année", pourcent(r.part_annee), `des ${filtres.type === "Revenu" ? "revenus" : filtres.type === "Dépense" ? "dépenses" : "opérations"} de ${annee}`)}
    ${t(`Même sélection en ${annee - 1}`, `<span class="montant">${euros(r.annee_precedente)}</span>`,
      r.evolution === null ? "pas de comparaison possible" : `${evolution(r.evolution)} en ${annee}`)}
  </div>`;
}

function plusGrosses(r) {
  if (!r.plus_grosses.length) return '<p class="tb-vide">Aucune opération dans cette sélection.</p>';
  return `<ol class="ex-plus-grosses" id="ex-plus-grosses">${r.plus_grosses.map((o) => {
    const mois = Number(o.date.slice(5, 7));
    const lien = `#/journal?${new URLSearchParams({ texte: o.libelle, mois })}`;
    const classement = [o.categorie, o.sous_categorie].filter(Boolean).join(" · ");
    return `<li><a href="${lien}">
      <span class="ex-date">${dateCourte(o.date)}</span>
      <span class="ex-libelle">${echapper(o.libelle)}<small>${echapper(classement)}${o.compte ? ` — ${echapper(o.compte)}` : ""}</small></span>
      <b class="montant ${o.type === "Revenu" ? "revenu" : ""}">${euros(o.type === "Dépense" ? -o.montant : o.montant, { signe: o.type === "Revenu" })}</b>
    </a></li>`;
  }).join("")}</ol>`;
}

function graphiques(el, r, filtres) {
  const p = G.palette();
  const couleur = filtres.type === "Revenu" ? p.entree : filtres.type === "Dépense" ? p.sortie : p.ink2;
  const montants = r.par_mois.map((m) => (m ? m.montant : null));
  const nombres = r.par_mois.map((m) => (m ? m.nombre : null));
  G.monter(el.querySelector("#ex-g-montants"), {
    ...G.base(p), legend: { show: false }, grid: { left: 6, right: 14, top: 14, bottom: 4, containLabel: true },
    tooltip: G.bulleEuros(p, { titre: (t) => MOIS[MOIS_COURTS.indexOf(t)] || t }),
    xAxis: G.axeCategories(p, MOIS_COURTS), yAxis: G.axeEuros(p),
    series: [G.barres(couleur, montants, { nom: "Montant" })],
  });
  G.monter(el.querySelector("#ex-g-nombre"), {
    ...G.base(p), legend: { show: false }, grid: { left: 6, right: 14, top: 14, bottom: 4, containLabel: true },
    tooltip: { ...G.bulleEuros(p), formatter: (liste) => {
      const x = [].concat(liste)[0];
      if (x.value === null || x.value === undefined) return "";
      return `<div style="font-size:12.5px;opacity:.75;margin-bottom:4px">${MOIS[x.dataIndex]}</div>
        <b style="font-weight:600">${x.value} opération${x.value > 1 ? "s" : ""}</b>`;
    } },
    xAxis: G.axeCategories(p, MOIS_COURTS),
    yAxis: { ...G.axeEuros(p), minInterval: 1, axisLabel: { color: p.muted, fontSize: 12 } },
    series: [G.barres(p.muted, nombres, { nom: "Opérations" })],
  });
}

function lireResultat(filtres, annee) {
  const params = { annee, ...Object.fromEntries(CHAMPS.map((c) => [c, filtres[c]])), hors_budget: filtres.hors_budget };
  return api.get(`/api/explorateur?${new URLSearchParams(params)}`);
}

function resultats(el, r, filtres, annee) {
  el.innerHTML = `${tuiles(r, filtres, annee)}
    <div class="ex-graphiques">
      <section class="card tb-carte"><h2>Montants par mois</h2><div class="tb-graphique" id="ex-g-montants"></div></section>
      <section class="card tb-carte"><h2>Nombre d'opérations par mois</h2><div class="tb-graphique" id="ex-g-nombre"></div></section>
    </div>
    <section class="card tb-carte ex-carte"><h2>Les ${Math.min(15, r.plus_grosses.length) || 15} plus grosses opérations</h2>
      ${plusGrosses(r)}</section>`;
  graphiques(el, r, filtres);
}

export async function afficher(conteneur, parametres) {
  const annee = parametres.annee;
  const filtres = lireFiltres(parametres.query);
  const [categories, comptes] = await Promise.all([api.get("/api/categories"), api.get("/api/comptes")]);
  conteneur.innerHTML = `
    <div class="head"><div><h1>Explorateur</h1>
      <div class="head-sub">Choisis une sélection d'opérations de ${annee} : ce qu'elle pèse, mois par mois, et ses plus grosses lignes.
        Les autres pages y mènent d'un clic.</div></div></div>
    <div id="ex-zone-filtres"></div>
    <div class="ex-resultat" id="ex-resultat" aria-live="polite"></div>`;
  const resultat = conteneur.querySelector("#ex-resultat");
  let demande = 0;
  const peindre = async () => {
    const ici = ++demande;
    const { periodes, resultat: r } = await lireResultat(filtres, annee);
    if (ici !== demande) return;   // une réponse plus récente est déjà demandée
    resultats(resultat, r, filtres, annee);
    if (!conteneur.querySelector("#ex-filtres")) {
      conteneur.querySelector("#ex-zone-filtres").innerHTML = formulaire(filtres, periodes, categories, comptes);
      brancher();
    }
  };
  const brancher = () => {
    const form = conteneur.querySelector("#ex-filtres");
    form.addEventListener("change", (e) => {
      const champ = e.target.name;
      filtres[champ] = champ === "hors_budget" ? e.target.checked : e.target.value;
      if (champ === "categorie") {   // la sous-catégorie suit la catégorie
        filtres.sous_categorie = "";
        const sc = form.querySelector("[name=sous_categorie]");
        sc.innerHTML = sousCategories(categories, filtres);
        sc.disabled = !filtres.categorie;
      }
      history.replaceState(null, "", adresseDes(filtres));
      peindre();
    });
  };
  await peindre();
}

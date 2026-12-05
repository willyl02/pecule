// Fiscalité, en onglets : taxe foncière, fiscalité locale du logement, impôt sur le revenu (docs/reference/fiscalite.md).
// Une année est réelle quand son avis est saisi, sinon projetée depuis la précédente.
import * as api from "../api.js";
import { echapper, euros, pourChamp, versCentimes } from "../format.js";
import { icone } from "../icones.js";

const TIRET = '<span class="an-zero">—</span>';
const fine = (t) => t.replace(/\s/g, " ");
const ENTIER = new Intl.NumberFormat("fr-FR", { maximumFractionDigits: 0 });
const DECIMAL = new Intl.NumberFormat("fr-FR", { maximumFractionDigits: 2 });
const EVOLUTION = new Intl.NumberFormat("fr-FR", { style: "percent", maximumFractionDigits: 1, signDisplay: "exceptZero" });
const PART = new Intl.NumberFormat("fr-FR", { style: "percent", maximumFractionDigits: 1 });
const TAUX = new Intl.NumberFormat("fr-FR", { style: "percent", minimumFractionDigits: 2, maximumFractionDigits: 3 });
const vide = (v) => v === null || v === undefined;
const montant = (c) => (vide(c) ? TIRET : `<span class="montant">${euros(c)}</span>`);
const nombre = (n, f = DECIMAL) => (vide(n) ? TIRET : fine(f.format(n)));
const echec = (err) => api.toast(err.message, "erreur");
const REGLAGES_HYPOTHESES = "#/reglages?section=hypotheses";

function lire(texte) {
  return `<details class="tb-lire"><summary>${icone("info")}Comment lire</summary>${texte}</details>`;
}

function ecart(v) {
  if (vide(v)) return TIRET;
  if (!v) return '<span class="ca-ok">0 €</span>';
  return `<span class="ma-ecart">${icone("warning")}<span class="montant">${euros(v, { signe: true })}</span> écart</span>`;
}

function statut(s) {
  return s === "à compléter" ? `<span class="fi-statut ep-a-renseigner">${icone("warning")}à compléter</span>`
    : `<span class="fi-statut">${s}</span>`;
}

function manquantes(liste, libelles = {}) {
  if (!liste.length) return "";
  return `<p class="fi-manque">${icone("warning")}<span>Hypothèse${liste.length > 1 ? "s" : ""} manquante${liste.length > 1 ? "s" : ""} :
    ${liste.map((c) => echapper(libelles[c] || c)).join(", ")} — <a href="${REGLAGES_HYPOTHESES}">Réglages → Hypothèses</a>.</span></p>`;
}

// ------------------------------------------------------------------ champs
const tauxChamp = (f) => (vide(f) ? "" : String(Math.round(f * 1e6) / 1e4).replace(".", ","));
const nombreChamp = (n) => (vide(n) ? "" : String(n).replace(".", ","));

function lireNombre(texte, libelle) {
  const t = String(texte ?? "").replace(/\s/g, "").replace(",", ".");
  if (t === "") return null;
  const n = Number(t);
  if (!Number.isFinite(n)) throw new Error(`${libelle} : nombre illisible.`);
  return n;
}
function lireTaux(texte, libelle) {
  const n = lireNombre(texte, libelle);
  return n === null ? null : Number((n / 100).toFixed(8));
}
function lireMontant(texte, libelle) {
  const c = versCentimes(texte);
  if (Number.isNaN(c)) throw new Error(`${libelle} : montant illisible.`);
  return c;
}
function lireEntier(texte, libelle) {
  const n = lireNombre(texte, libelle);
  if (n !== null && (!Number.isInteger(n) || n < 0)) throw new Error(`${libelle} : un nombre entier positif.`);
  return n;
}

function champ(nom, libelle, valeur = "", { type = "text", note = "", suffixe = "", attributs = "" } = {}) {
  const saisie = `<input type="${type}" name="${nom}"${type === "text" ? ' inputmode="decimal"' : ""} value="${echapper(valeur ?? "")}" autocomplete="off" ${attributs}>`;
  return `<label class="field" data-champ="${nom}"><span>${libelle}</span>${suffixe ? `<span class="ma-suffixe">${saisie} ${suffixe}</span>` : saisie}${note ? `<small>${note}</small>` : ""}</label>`;
}

/** Ouvre le dialogue de saisie : `envoyer(form)` enregistre (une erreur s'affiche dans le formulaire). */
function ouvrir(racine, html, envoyer, apres) {
  const dialogue = racine.querySelector("#fi-dialogue");
  dialogue.innerHTML = html;
  const form = dialogue.querySelector("form");
  form.querySelector("[data-action='fermer']").addEventListener("click", () => dialogue.close());
  form.addEventListener("submit", async (ev) => {
    ev.preventDefault();
    const erreur = form.querySelector(".ma-erreur");
    erreur.textContent = "";
    try {
      const message = await envoyer(form);
      dialogue.close();
      api.toast(message, "ok");
      await apres();
    } catch (err) {
      erreur.textContent = err.message;
    }
  });
  dialogue.showModal();
  form.querySelector("input").focus();
  return form;
}

const pied = '<p class="ma-erreur" role="alert"></p><div class="inline-actions"><button class="btn btn-primary" type="submit">Enregistrer</button><button class="btn btn-ghost" type="button" data-action="fermer">Annuler</button></div>';

// ================================================================== taxe foncière
function tableauTaxeFonciere(v) {
  const utilisees = v.collectivites.filter((c) => c.utilisee);
  const ligne = (a) => {
    const projetee = a.statut === "projection";
    const actions = a.saisie
      ? `<button type="button" class="btn btn-ghost btn-icone" data-action="modifier" data-annee="${a.annee}" title="Modifier l'avis ${a.annee}">${icone("pencil", "Modifier")}</button>
         <button type="button" class="btn btn-ghost btn-icone btn-danger" data-action="supprimer" data-annee="${a.annee}" title="Supprimer l'avis ${a.annee}">${icone("trash", "Supprimer")}</button>`
      : "";
    return `<tr data-annee="${a.annee}"${projetee ? ' class="fi-projetee"' : ""}>
      <th scope="row">${a.annee}</th>
      <td class="num montant">${montant(a.base)}</td><td class="num">${vide(a.evolution_base) ? TIRET : fine(EVOLUTION.format(a.evolution_base))}</td>
      <td class="num montant"><b>${montant(a.total)}</b></td><td class="num montant">${montant(a.avis)}</td>
      <td class="num">${projetee ? TIRET : ecart(a.ecart)}</td><td>${statut(a.statut)}</td>
      ${utilisees.map((c) => (vide(a.taux[c.cle]) ? `<td class="num">${TIRET}</td>`
    : `<td class="num montant">${montant(a.cotisations[c.cle])}<small class="fi-taux">${fine(TAUX.format(a.taux[c.cle]))}</small></td>`)).join("")}
      <td class="num montant">${montant(a.total_cotisations)}</td><td class="num montant">${montant(a.frais)}</td>
      <td class="ep-actions">${actions}</td></tr>`;
  };
  return `<div class="cp-defile"><table class="table fi-table" id="tf-annees">
    <thead><tr><th scope="col">Année</th><th scope="col" class="num">Base</th><th scope="col" class="num">Évolution</th>
      <th scope="col" class="num">Total calculé</th><th scope="col" class="num">Avis</th><th scope="col" class="num">Écart</th><th scope="col">Statut</th>
      ${utilisees.map((c) => `<th scope="col" class="num fi-groupe">${echapper(c.libelle)}<small>cotisation et taux</small></th>`).join("")}
      <th scope="col" class="num">Cotisations</th><th scope="col" class="num">Frais de gestion</th><th scope="col"></th></tr></thead>
    <tbody>${v.annees.map(ligne).join("") || `<tr><td colspan="${10 + utilisees.length}" class="tb-vide">Aucun avis : saisis le premier.</td></tr>`}</tbody>
  </table></div>`;
}

function formulaireTaxeFonciere(v, a) {
  const annees = v.annees;
  const derniere = annees.length ? annees[annees.length - 1] : null;
  const base = a || (derniere ? { ...derniere, annee: derniere.annee + 1, avis: null } : { annee: new Date().getFullYear(), taux: {}, base: null, avis: null });
  return `<form id="tf-form" class="ma-form" novalidate>
    <h2>${a?.saisie ? `Modifier l'avis ${a.annee}` : "Saisir un avis de taxe foncière"}</h2>
    <div class="ma-champs">
      ${champ("annee", "Année", base.annee, { type: "number", attributs: 'min="1901" max="2999" step="1" required' })}
      ${champ("base", "Base", pourChamp(base.base), { suffixe: "€", note: "vide : à compléter" })}
      ${v.collectivites.map((c) => champ(c.cle, `Taux ${c.libelle}`, tauxChamp(base.taux[c.cle]), { suffixe: "%", note: "vide : taxe non appliquée" })).join("")}
      ${champ("avis", "Montant de l'avis", pourChamp(base.avis), { suffixe: "€", note: "vide : avis pas encore reçu" })}
    </div>${pied}</form>`;
}

async function ongletTaxeFonciere(zone, outils, racine, redessiner) {
  const v = await api.get("/api/fiscalite/taxe-fonciere");
  outils.innerHTML = `<button type="button" class="btn btn-primary" id="tf-saisir" data-action="saisir">${icone("plus")}Saisir un avis</button>`;
  zone.innerHTML = `${manquantes(v.hypotheses_manquantes)}
    <section class="card tb-carte"><h2>Taxe foncière par année</h2>
      ${lire(`<p>Chaque collectivité applique son taux à la base ; s'y ajoutent des frais de gestion (Réglages →
        Hypothèses). Le total calculé devrait égaler le montant de l'avis : l'écart vaut 0 sur une année réelle. Une année
        sans avis est projetée : base revalorisée, taux de l'année précédente reconduits, y compris une taxe supprimée
        (taux vide). Le détail par collectivité suit le statut ; seules les collectivités qui ont un taux apparaissent.</p>`)}
      ${tableauTaxeFonciere(v)}</section>`;

  const saisir = (a) => {
    const form = ouvrir(racine, formulaireTaxeFonciere(v, a), async (f) => {
      const annee = lireEntier(f.annee.value, "Année");
      if (annee === null) throw new Error("Saisis l'année de l'avis.");
      await api.put(`/api/fiscalite/taxe-fonciere/${annee}`, {
        base: lireMontant(f.base.value, "Base"),
        taux: Object.fromEntries(v.collectivites.map((c) => [c.cle, lireTaux(f.elements[c.cle].value, `Taux ${c.libelle}`)])),
        avis: lireMontant(f.avis.value, "Montant de l'avis"),
      });
      return `Avis ${annee} enregistré.`;
    }, redessiner);
    form.annee.addEventListener("change", () => {   // une année du tableau : ses valeurs
      const x = v.annees.find((y) => String(y.annee) === form.annee.value);
      if (!x) return;
      form.base.value = pourChamp(x.base);
      v.collectivites.forEach((c) => { form.elements[c.cle].value = tauxChamp(x.taux[c.cle]); });
      form.avis.value = pourChamp(x.avis);
    });
  };

  racine.addEventListener("click", async (ev) => {
    const bouton = ev.target.closest("[data-action]");
    if (!bouton || bouton.closest("#fi-dialogue")) return;
    const a = v.annees.find((x) => String(x.annee) === bouton.dataset.annee);
    if (bouton.dataset.action === "saisir") saisir(v.annees.find((x) => x.statut !== "réel") || null);
    else if (bouton.dataset.action === "modifier" && a) saisir(a);
    else if (bouton.dataset.action === "supprimer" && a) {
      if (!confirm(`Supprimer l'avis de taxe foncière ${a.annee} ? L'année redeviendra projetée.`)) return;
      try {
        await api.del(`/api/fiscalite/taxe-fonciere/${a.annee}`);
        api.toast(`Avis ${a.annee} supprimé.`, "ok");
        await redessiner();
      } catch (err) { echec(err); }
    }
  });
}

// ================================================================== fiscalité locale
function tableauLogement(v) {
  const e = v.evolution, premiere = v.annees.find((a) => a.total !== null);
  const ligne = (a) => `<tr data-annee="${a.annee}"${a.statut === "projection" ? ' class="fi-projetee"' : ""}>
      <th scope="row">${a.annee}</th><td class="num montant">${montant(a.taxe_fonciere)}</td><td class="num montant">${montant(a.dechets)}</td>
      <td class="num montant"><b>${montant(a.total)}</b></td><td class="num">${vide(a.evolution) ? TIRET : fine(EVOLUTION.format(a.evolution))}</td>
      <td class="num montant">${montant(a.cout_par_mois)}</td><td class="num">${vide(a.part_dechets) ? TIRET : fine(PART.format(a.part_dechets))}</td>
      <td>${statut(a.statut)}</td></tr>`;
  return `<div class="cp-defile"><table class="table fi-table" id="fl-logement">
    <thead><tr><th scope="col">Année</th><th scope="col" class="num">Taxe foncière</th><th scope="col" class="num">Service déchets</th>
      <th scope="col" class="num">Total</th><th scope="col" class="num">Évolution</th><th scope="col" class="num">Coût / mois</th>
      <th scope="col" class="num">Part déchets</th><th scope="col">Statut</th></tr></thead>
    <tbody>${v.annees.map(ligne).join("") || '<tr><td colspan="8" class="tb-vide">Saisis un avis de taxe foncière.</td></tr>'}</tbody>
    ${premiere ? `<tfoot><tr><th scope="row" colspan="3">Depuis ${premiere.annee}</th><td class="num montant">${vide(e.euros) ? TIRET : `<span class="montant">${euros(e.euros, { signe: true })}</span>`}</td>
      <td class="num">${vide(e.part) ? TIRET : fine(EVOLUTION.format(e.part))}</td><td class="num montant">${vide(e.par_mois) ? TIRET : `<span class="montant">${euros(e.par_mois, { signe: true })}</span>`}</td>
      <td></td><td></td></tr></tfoot>` : ""}
  </table></div>`;
}

function boutonsDechets(annee) {
  return `<button type="button" class="btn btn-ghost btn-icone" data-action="modifier" data-annee="${annee}" title="Modifier l'année ${annee}">${icone("pencil", "Modifier")}</button>
    <button type="button" class="btn btn-ghost btn-icone btn-danger" data-action="supprimer" data-annee="${annee}" title="Supprimer l'année ${annee}">${icone("trash", "Supprimer")}</button>`;
}

function tableauFactures(v) {
  return `<div class="cp-defile"><table class="table fi-table" id="fl-factures">
    <thead><tr><th scope="col">Année</th><th scope="col" class="num">Tarif annuel</th><th scope="col" class="num">Abonnement facturé</th>
      <th scope="col" class="num">Régularisation</th><th scope="col" class="num">Total facturé</th><th scope="col"></th></tr></thead>
    <tbody>${v.factures.map((f) => `<tr data-annee="${f.annee}"><th scope="row">${f.annee}</th><td class="num montant">${montant(f.tarif)}</td>
      <td class="num montant">${montant(f.abonnement)}</td><td class="num montant">${montant(f.regularisation)}</td>
      <td class="num montant"><b>${montant(f.total)}</b></td><td class="ep-actions">${boutonsDechets(f.annee)}</td></tr>`).join("")
    || '<tr><td colspan="6" class="tb-vide">Aucune facture saisie.</td></tr>'}</tbody></table></div>`;
}

function tableauLevees(v) {
  const facturees = new Set(v.factures.map((f) => f.annee));
  return `<div class="cp-defile"><table class="table fi-table" id="fl-levees">
    <thead><tr><th scope="col">Année</th><th scope="col" class="num">Levées</th><th scope="col" class="num">Incluses</th>
      <th scope="col" class="num">En plus</th><th scope="col" class="num">Coût des levées en plus</th><th scope="col" class="num">Abonnement</th>
      <th scope="col" class="num">Coût réel</th><th scope="col" class="num">Par levée</th><th scope="col" class="num">Intervalle moyen</th><th scope="col"></th></tr></thead>
    <tbody>${v.levees.map((l) => `<tr data-annee="${l.annee}"><th scope="row">${l.annee}</th><td class="num"><b>${nombre(l.levees, ENTIER)}</b></td>
      <td class="num">${nombre(l.forfait, ENTIER)}</td><td class="num">${nombre(l.supplementaires, ENTIER)}</td>
      <td class="num montant">${montant(l.cout_supplementaires)}</td><td class="num montant">${montant(l.abonnement)}</td>
      <td class="num montant"><b>${montant(l.cout_reel)}</b></td><td class="num montant">${vide(l.cout_par_levee) ? TIRET : montant(Math.round(l.cout_par_levee))}</td>
      <td class="num">${vide(l.intervalle) ? TIRET : `${nombre(l.intervalle, ENTIER)} jours`}</td>
      <td class="ep-actions">${facturees.has(l.annee) ? "" : boutonsDechets(l.annee)}</td></tr>`).join("")
    || '<tr><td colspan="10" class="tb-vide">Aucun nombre de levées saisi.</td></tr>'}</tbody></table></div>`;
}

const SIMULATION = [
  ["dechets_forfait_levees", "entier", ""], ["dechets_prix_levee", "euros", "€"],
  ["dechets_objectif_levees", "entier", ""], ["dechets_tarif", "euros", "€"],
];
const valeurChamp = (genre, x) => (vide(x) ? "" : genre === "euros" ? Number(x).toFixed(2).replace(".", ",") : nombreChamp(x));

function simulation(v) {
  const s = v.simulation, h = v.hypotheses;
  const libelle = (cle) => echapper(h[cle].libelle.replace(/\s*\(€\)$/, ""));
  const r = (titre, valeur, id = "") => `<div><dt>${titre}</dt><dd${id ? ` id="${id}"` : ""}>${valeur}</dd></div>`;
  const moyennes = s.annees_moyenne.length ? ` (${s.annees_moyenne.join(", ")})` : "";
  return `<form class="ma-hypotheses" id="fl-simulation">
      ${SIMULATION.map(([cle, genre, suffixe]) => champ(cle, libelle(cle), valeurChamp(genre, h[cle].valeur), { suffixe })).join("")}
      <div class="inline-actions"><button class="btn btn-primary" type="submit">Enregistrer</button></div>
    </form>
    <dl class="ep-controle fi-resultats">
      ${r(`Levées moyennes${moyennes}`, vide(s.levees_moyennes) ? TIRET : nombre(s.levees_moyennes))}
      ${r("Écart à l'objectif", vide(s.ecart_objectif) ? TIRET : fine(new Intl.NumberFormat("fr-FR", { maximumFractionDigits: 2, signDisplay: "exceptZero" }).format(s.ecart_objectif)))}
      ${r("Économie annuelle", montant(s.economie), "fl-economie")}
      ${r("Coût déchets projeté", montant(s.cout_projete))}
      ${r("Coût d'une levée de plus", montant(s.cout_marginal))}
      ${r("Fréquence visée", vide(s.frequence) ? TIRET : `une levée tous les ${nombre(s.frequence, ENTIER)} jours`)}
    </dl>`;
}

function teom(v) {
  const t = v.teom, h = v.hypotheses.teom_taux_avant;
  const r = (titre, valeur) => `<div><dt>${titre}</dt><dd>${valeur}</dd></div>`;
  return `<form class="ma-hypotheses" id="fl-teom">
      ${champ("teom_taux_avant", echapper(h.libelle), tauxChamp(h.valeur), { suffixe: "%" })}
      <div class="inline-actions"><button class="btn btn-primary" type="submit">Enregistrer</button></div>
    </form>
    <dl class="ep-controle fi-resultats">
      ${r(`Base${vide(t.annee_base) ? "" : ` ${t.annee_base}`}`, montant(t.base))}
      ${r("Cotisation", montant(t.cotisation))}
      ${r("Frais de gestion", montant(t.frais))}
      ${r("Coût théorique de la TEOM", montant(t.theorique))}
      ${r("Coût réel de la redevance", montant(t.reel))}
      ${r("Écart", vide(t.ecart) ? TIRET : `<span class="montant">${euros(t.ecart, { signe: true })}</span>`)}
    </dl>`;
}

function formulaireDechets(v, annee) {
  const f = v.factures.find((x) => x.annee === annee) || {}, l = v.levees.find((x) => x.annee === annee) || {};
  const connues = [...v.factures.map((x) => x.annee), ...v.levees.map((x) => x.annee)];
  const nouvelle = annee === null;
  const a = nouvelle ? (connues.length ? Math.max(...connues) + 1 : new Date().getFullYear()) : annee;
  return `<form id="fl-form" class="ma-form" novalidate>
    <h2>${nouvelle ? "Saisir une année de déchets" : `Modifier l'année ${a}`}</h2>
    <div class="ma-champs">
      ${champ("annee", "Année", a, { type: "number", attributs: 'min="1901" max="2999" step="1" required' })}
      ${champ("tarif", "Tarif annuel", pourChamp(f.tarif), { suffixe: "€" })}
      ${champ("abonnement", "Abonnement facturé", pourChamp(f.abonnement), { suffixe: "€" })}
      ${champ("regularisation", "Régularisation", pourChamp(f.regularisation), { suffixe: "€", note: "celle de l'année précédente, négative si remboursée" })}
      ${champ("levees", "Levées de bac", nombreChamp(l.levees), { type: "number", attributs: 'min="0" step="1"' })}
    </div>${pied}</form>`;
}

async function enregistrerHypotheses(form, champs) {
  const existantes = Object.fromEntries((await api.get("/api/hypotheses")).map((h) => [h.cle, h]));
  for (const [cle, lireValeur] of champs) {
    const valeur = lireValeur(form.elements[cle].value);
    const avant = existantes[cle];
    if (avant && avant.valeur === valeur) continue;
    await api.post("/api/hypotheses", { cle, libelle: avant?.libelle || form.elements[cle].closest("label").querySelector("span").textContent,
      valeur, commentaire: avant?.commentaire || "" });
  }
}

async function ongletLocale(zone, outils, racine, redessiner) {
  const v = await api.get("/api/fiscalite/locale");
  const libelles = Object.fromEntries(Object.entries(v.hypotheses).map(([c, h]) => [c, h.libelle]));
  outils.innerHTML = `<button type="button" class="btn btn-primary" id="fl-saisir" data-action="saisir">${icone("plus")}Saisir une année de déchets</button>`;
  zone.innerHTML = `${manquantes(v.hypotheses_manquantes, libelles)}
    <section class="card tb-carte"><h2>Ce que coûte le logement</h2>
      ${lire(`<p>La taxe foncière de l'année (son total calculé) et le service déchets : ce qui a été facturé pour les
        années saisies, puis le coût projeté par la simulation. La part déchets de la première année vient de la TEOM,
        alors comprise dans la taxe foncière. La dernière ligne compare la dernière année à la première.</p>`)}
      ${tableauLogement(v)}</section>
    <div class="an-pile">
      <section class="card tb-carte"><h2>La facture déchets</h2>
        ${lire("<p>Le tarif de l'année, l'abonnement facturé et la régularisation de l'année précédente : leur somme est le service déchets de l'année.</p>")}
        ${tableauFactures(v)}</section>
      <section class="card tb-carte"><h2>Les levées de bac</h2>
        ${lire("<p>Les levées au-delà de celles incluses dans l'abonnement se paient en plus (prix de la simulation) ; le coût réel les ajoute à l'abonnement.</p>")}
        ${tableauLevees(v)}</section>
    </div>
    <section class="card tb-carte"><h2>Simulation : une sortie de bac en moins</h2>
      ${lire(`<p>Les levées moyennes portent sur les trois dernières années saisies. L'économie annuelle est ce que
        rapporterait l'objectif de levées ; le coût projeté (tarif retenu et levées en plus de la dernière année) sert
        aux années projetées du coût du logement.</p>`)}
      ${simulation(v)}</section>
    <section class="card tb-carte"><h2>Et si la TEOM n'avait pas été supprimée ?</h2>
      ${lire(`<p>La taxe d'ordures ménagères d'avant, appliquée à la base de la dernière année réelle de taxe foncière
        (avec ses frais de gestion), comparée à ce que coûte aujourd'hui la redevance.</p>`)}
      ${teom(v)}</section>`;

  const saisir = (annee) => ouvrir(racine, formulaireDechets(v, annee), async (f) => {
    const a = lireEntier(f.annee.value, "Année");
    if (a === null) throw new Error("Saisis l'année.");
    await api.put(`/api/fiscalite/dechets/${a}`, {
      tarif: lireMontant(f.tarif.value, "Tarif annuel"), abonnement: lireMontant(f.abonnement.value, "Abonnement facturé"),
      regularisation: lireMontant(f.regularisation.value, "Régularisation"), levees: lireEntier(f.levees.value, "Levées de bac"),
    });
    return `Année ${a} enregistrée.`;
  }, redessiner);

  racine.addEventListener("click", async (ev) => {
    const bouton = ev.target.closest("[data-action]");
    if (!bouton || bouton.closest("#fi-dialogue")) return;
    const annee = Number(bouton.dataset.annee);
    if (bouton.dataset.action === "saisir") saisir(null);
    else if (bouton.dataset.action === "modifier") saisir(annee);
    else if (bouton.dataset.action === "supprimer") {
      if (!confirm(`Supprimer l'année de déchets ${annee} (facture et levées) ?`)) return;
      try {
        await api.del(`/api/fiscalite/dechets/${annee}`);
        api.toast(`Année ${annee} supprimée.`, "ok");
        await redessiner();
      } catch (err) { echec(err); }
    }
  });

  const surPlace = (id, champs) => zone.querySelector(id).addEventListener("submit", async (ev) => {
    ev.preventDefault();
    try {
      await enregistrerHypotheses(ev.currentTarget, champs);
      api.toast("Hypothèses enregistrées.", "ok");
      await redessiner();
    } catch (err) { echec(err); }
  });
  const lecteurs = { entier: (cle) => (t) => lireEntier(t, libelles[cle]), euros: (cle) => (t) => lireNombre(t, libelles[cle]) };
  surPlace("#fl-simulation", SIMULATION.map(([cle, genre]) => [cle, lecteurs[genre](cle)]));
  surPlace("#fl-teom", [["teom_taux_avant", (t) => lireTaux(t, libelles.teom_taux_avant)]]);
}

// ================================================================== la page
const ONGLETS = [
  { id: "taxe-fonciere", titre: "Taxe foncière", afficher: ongletTaxeFonciere,
    resume: "Base, taux de chaque collectivité et frais de gestion, année par année ; les années sans avis sont projetées." },
  { id: "locale", titre: "Fiscalité locale", afficher: ongletLocale,
    resume: "Ce que coûte le logement (taxe foncière et service déchets), les levées de bac et deux simulations." },
];

export async function afficher(conteneur, parametres) {
  const onglet = ONGLETS.find((o) => o.id === parametres.query.get("onglet")) || ONGLETS[0];
  const redessiner = () => afficher(conteneur, parametres).catch(echec);
  // Tout vit dans .fi-page, recréée à chaque rendu : ses écouteurs disparaissent avec elle.
  conteneur.innerHTML = `<div class="fi-page">
    <div class="head"><div><h1>Fiscalité</h1><div class="head-sub">${onglet.resume}</div></div><div class="head-tools" id="fi-outils"></div></div>
    <nav class="fi-onglets" aria-label="Rubriques de la fiscalité">${ONGLETS.map((o) => `<a href="#/fiscalite?onglet=${o.id}"${o === onglet ? ' aria-current="page"' : ""}>${o.titre}</a>`).join("")}</nav>
    <div class="an-pile" id="fi-corps"></div>
    <dialog class="ma-dialogue" id="fi-dialogue" aria-label="Saisie"></dialog></div>`;
  const racine = conteneur.querySelector(".fi-page");
  await onglet.afficher(racine.querySelector("#fi-corps"), racine.querySelector("#fi-outils"), racine, redessiner);
}

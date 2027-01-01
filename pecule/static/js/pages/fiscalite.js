// Impôts (#/fiscalite), en onglets : taxe foncière, fiscalité locale du logement, impôt sur le revenu (docs/reference/fiscalite.md).
// Une année est réelle quand son avis est saisi, sinon projetée depuis la précédente.
import * as api from "../api.js";
import * as documents from "../documents.js";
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

async function ongletTaxeFonciere(zone, outils, racine, redessiner, lecture) {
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
        avis: lireMontant(f.avis.value, "Montant de l'avis"), depuis_pdf: documents.depuisPdf(f),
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
    return form;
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

  if (lecture) {   // un avis lu dans un PDF : modification si l'année est déjà saisie
    const c = lecture.champs;
    const form = saisir(v.annees.find((x) => x.annee === lecture.existant && x.saisie) || null);
    const valeurs = { annee: c.annee, base: c.base, avis: c.avis };
    documents.preremplir(form, {
      ...Object.fromEntries(Object.entries(valeurs).filter(([, x]) => x !== undefined)
        .map(([k, x]) => [k, k === "annee" ? String(x) : pourChamp(x)])),
      ...Object.fromEntries(v.collectivites.map((k) => [k.cle, tauxChamp(c.taux?.[k.cle])])),
    }, lecture);
  }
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

async function ongletLocale(zone, outils, racine, redessiner, lecture) {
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
      depuis_pdf: documents.depuisPdf(f),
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

  if (lecture) {   // une année lue dans un échéancier : ce qui est déjà saisi pour l'année reste, le lu s'y ajoute
    const form = saisir(lecture.existant ?? null);
    documents.preremplir(form, Object.fromEntries(Object.entries(lecture.champs)
      .map(([k, x]) => [k, ["annee", "levees"].includes(k) ? String(x) : pourChamp(x)])), lecture);
  }
}

// ================================================================== impôt sur le revenu
const pourcent = (f, format = PART) => (vide(f) ? TIRET : fine(format.format(f)));
const signe = (c) => (vide(c) ? TIRET : `<span class="montant">${euros(c, { signe: true })}</span>`);

function controle(c) {
  if (!c) return `<span class="ir-controle">${TIRET}</span>`;
  if (c.ok) return `<span class="ir-controle ir-ok">${icone("check")}OK</span>`;
  return `<span class="ir-controle ma-ecart">${icone("warning")}écart <span class="montant">${euros(c.ecart, { signe: true })}</span></span>`;
}

function soldeAvis(v) {
  if (vide(v)) return TIRET;
  if (!v) return '<span class="ca-ok">soldé</span>';
  return `<span class="montant">${euros(Math.abs(v))}</span> <small class="ma-sens">${v > 0 ? "à payer" : "remboursé"}</small>`;
}

/** Un tableau de contrôle : `colonnes` = [titre, (année) => cellule], la colonne Contrôle en dernier si `cle`. */
function tableauImpot(id, annees, colonnes, { cle = null, pied = "" } = {}) {
  const ecartee = (a) => cle && a[cle].controle && !a[cle].controle.ok;
  return `<div class="cp-defile"><table class="table fi-table" id="${id}">
    <thead><tr><th scope="col">Année</th>${colonnes.map(([t]) => `<th scope="col" class="num">${t}</th>`).join("")}${cle ? '<th scope="col" class="num">Contrôle</th>' : ""}</tr></thead>
    <tbody>${annees.map((a) => `<tr data-annee="${a.annee}"${ecartee(a) ? ' class="ir-ecart"' : ""}><th scope="row">${a.annee}</th>
      ${colonnes.map(([, f]) => `<td class="num">${f(a)}</td>`).join("")}${cle ? `<td class="num">${controle(a[cle].controle)}</td>` : ""}</tr>`).join("")
    || `<tr><td colspan="${colonnes.length + 2}" class="tb-vide">Aucun avis saisi.</td></tr>`}</tbody>
    ${pied && annees.length ? `<tfoot><tr><th scope="row">Total</th>${pied}${cle ? "<td></td>" : ""}</tr></tfoot>` : ""}
  </table></div>`;
}

function historique(v) {
  const e = v.evolution, premiere = v.annees[0], derniere = v.annees[v.annees.length - 1];
  const actions = (a) => `<button type="button" class="btn btn-ghost btn-icone" data-action="modifier" data-annee="${a.annee}" title="Modifier l'avis ${a.annee}">${icone("pencil", "Modifier")}</button>
    <button type="button" class="btn btn-ghost btn-icone btn-danger" data-action="supprimer" data-annee="${a.annee}" title="Supprimer l'avis ${a.annee}">${icone("trash", "Supprimer")}</button>`;
  const evolution = (cle) => {
    const x = e[cle];
    return vide(x.ecart) ? `<td class="num">${TIRET}</td>` : `<td class="num">${signe(x.ecart)}<small class="fi-taux">${pourcent(x.part, EVOLUTION)}</small></td>`;
  };
  return `<div class="cp-defile"><table class="table fi-table" id="ir-historique">
    <thead><tr><th scope="col">Revenus</th><th scope="col" class="num">Avis en</th><th scope="col" class="num">Parts</th>
      <th scope="col" class="num">Salaires déclarant 1</th><th scope="col" class="num">Salaires déclarant 2</th><th scope="col" class="num">Total brut</th>
      <th scope="col" class="num">Revenu imposable</th><th scope="col" class="num">Revenu fiscal de référence</th><th scope="col" class="num">Impôt net</th>
      <th scope="col" class="num">Taux moyen<small>et marginal</small></th><th scope="col" class="num">Solde de l'avis</th>
      <th scope="col">Statut</th><th scope="col"></th></tr></thead>
    <tbody>${v.annees.map((a) => `<tr data-annee="${a.annee}"><th scope="row">${a.annee}</th><td class="num">${vide(a.avis_en) ? TIRET : a.avis_en}</td>
      <td class="num">${nombre(a.parts)}</td><td class="num montant">${montant(a.salaires_1)}</td><td class="num montant">${montant(a.salaires_2)}</td>
      <td class="num montant">${montant(a.total_brut)}</td><td class="num montant"><b>${montant(a.revenu_imposable)}</b></td>
      <td class="num montant">${montant(a.revenu_fiscal)}</td><td class="num montant"><b>${montant(a.impot_net)}</b></td>
      <td class="num">${pourcent(a.taux_moyen, TAUX)}${vide(a.taux_marginal) ? "" : `<small class="fi-taux">marginal ${pourcent(a.taux_marginal, PART)}</small>`}</td>
      <td class="num">${signe(a.solde)}</td>
      <td>${a.statut === "à compléter" ? statut(a.statut).replace("fi-statut", "fi-statut ir-statut") : `<span class="fi-statut ir-statut">${a.statut}</span>`}</td>
      <td class="ep-actions">${actions(a)}</td></tr>`).join("") || '<tr><td colspan="13" class="tb-vide">Aucun avis : saisis le premier.</td></tr>'}</tbody>
    ${v.annees.length > 1 ? `<tfoot><tr><th scope="row" colspan="3">Évolution ${premiere.annee} → ${derniere.annee}</th>
      ${["salaires_1", "salaires_2", "total_brut", "revenu_imposable", "revenu_fiscal", "impot_net"].map(evolution).join("")}
      <td colspan="4"></td></tr></tfoot>` : ""}
  </table></div>`;
}

function synthese(v) {
  const s = v.synthese, n = v.annees.length;
  if (!n) return '<p class="tb-vide">Les premiers avis saisis donneront la synthèse.</p>';
  const t = (titre, valeur, note = "") => `<div class="tb-tuile"><span class="tb-titre">${titre}</span><b class="tb-valeur">${valeur}</b>${note ? `<small>${note}</small>` : ""}</div>`;
  const premiere = v.annees[0].annee;
  const phrases = [];
  if (!vide(s.evolution_revenu) && !vide(s.evolution_impot)) {
    phrases.push(`Depuis ${premiere}, le revenu imposable a évolué de ${pourcent(s.evolution_revenu, EVOLUTION)} et l'impôt net de
      ${pourcent(s.evolution_impot, EVOLUTION)}${!vide(s.rapport) && s.rapport > 0 && s.evolution_revenu > 0
    ? ` : l'impôt progresse ${s.rapport >= 1 ? `${fine(DECIMAL.format(s.rapport))} fois plus vite que le revenu`
      : `moins vite que le revenu (${fine(DECIMAL.format(s.rapport))} fois sa progression)`}` : ""}.`);
  }
  if (!vide(s.taux_moyen_premiere) && !vide(s.taux_moyen_derniere)) {
    phrases.push(`Le taux moyen est passé de ${pourcent(s.taux_moyen_premiere, TAUX)} à ${pourcent(s.taux_moyen_derniere, TAUX)}.`);
  }
  phrases.push(`${s.annees_saisies} année${s.annees_saisies > 1 ? "s" : ""} saisie${s.annees_saisies > 1 ? "s" : ""}, dont
    ${s.annees_remboursees} remboursée${s.annees_remboursees > 1 ? "s" : ""}.`);
  return `<div class="tb-tuiles ir-tuiles">
      ${t("Revenu imposable", pourcent(s.evolution_revenu, EVOLUTION), `depuis ${premiere}`)}
      ${t("Impôt net", pourcent(s.evolution_impot, EVOLUTION), `depuis ${premiere}`)}
      ${t("Taux moyen", pourcent(s.taux_moyen_derniere, TAUX), vide(s.taux_moyen_premiere) ? "" : `${pourcent(s.taux_moyen_premiere, TAUX)} en ${premiere}`)}
      ${t("Impôt net cumulé", montant(s.impot_cumule))}
      ${t("Retenue à la source cumulée", montant(s.retenue_cumulee))}
      ${t("Crédits frais de garde cumulés", montant(s.credits_garde_cumules))}
      ${t("Revenus exonérés cumulés", montant(s.exoneres_cumules), `économie estimée ${euros(s.economie_cumulee)}`)}
      ${t("Solde moyen", soldeAvis(s.solde_moyen), "en fin d'année")}
    </div>
    <div class="ir-phrases">${phrases.map((p) => `<p>${p}</p>`).join("")}</div>`;
}

const GROUPES_IMPOT = [
  ["L'avis", [["avis_en", "Avis établi en", "entier", "vide : l'année suivante"], ["parts", "Parts", "nombre"],
    ["salaires_1", "Salaires bruts déclarant 1", "euros"], ["salaires_2", "Salaires bruts déclarant 2", "euros"],
    ["revenu_imposable", "Revenu imposable", "euros"], ["revenu_fiscal", "Revenu fiscal de référence", "euros"],
    ["impot_net", "Impôt net", "euros"], ["taux_marginal", "Taux marginal", "taux"],
    ["solde", "Solde de l'avis", "euros", "positif : à payer ; négatif : remboursé"]]],
  ["Revenu fiscal de référence", [["heures_sup_1", "Heures supplémentaires exonérées déclarant 1", "euros"],
    ["heures_sup_2", "Heures supplémentaires exonérées déclarant 2", "euros"], ["prime_partage", "Prime de partage de la valeur", "euros"]]],
  ["Du barème à l'impôt net (signés comme sur l'avis)", [["bareme", "Impôt au barème", "euros"],
    ["decote", "Décote", "euros", "négative sur l'avis"], ["reduction", "Réduction sous condition de revenu", "euros", "négative sur l'avis"],
    ["reprise_avance", "Reprise d'avance", "euros"], ["credit_garde", "Crédit frais de garde", "euros", "négatif sur l'avis"],
    ["credit_modernisation", "Crédit modernisation du recouvrement", "euros", "négatif sur l'avis"]]],
  ["Prélèvement à la source", [["retenue_source", "Retenue à la source", "euros"], ["avance_reprise", "Avance de crédits reprise", "euros"]]],
  ["Frais de garde", [["garde_depenses", "Dépenses déclarées", "euros"], ["garde_retenu", "Montant retenu", "euros"]]],
];

/** Les saisies d'une année, à plat, depuis la vue calculée. */
function saisiesImpot(a) {
  return { avis_en: a.avis_en, parts: a.parts, salaires_1: a.salaires_1, salaires_2: a.salaires_2,
    revenu_imposable: a.revenu_imposable, revenu_fiscal: a.revenu_fiscal, impot_net: a.impot_net, taux_marginal: a.taux_marginal,
    solde: a.solde, heures_sup_1: a.rfr.heures_sup_1, heures_sup_2: a.rfr.heures_sup_2, prime_partage: a.rfr.prime_partage,
    ...Object.fromEntries(["bareme", "decote", "reduction", "reprise_avance", "credit_garde", "credit_modernisation"].map((c) => [c, a.bareme[c]])),
    retenue_source: a.source.retenue_source, avance_reprise: a.source.avance_reprise,
    garde_depenses: a.garde.depenses, garde_retenu: a.garde.retenu };
}

function formulaireImpot(v, a) {
  const valeurs = a ? saisiesImpot(a) : {};
  const annee = a ? a.annee : (v.annees.length ? v.annees[v.annees.length - 1].annee + 1 : new Date().getFullYear() - 1);
  const enChamp = (genre, x) => (genre === "euros" ? pourChamp(x) : genre === "taux" ? tauxChamp(x) : nombreChamp(x));
  const suffixe = { euros: "€", taux: "%" };
  return `<form id="ir-form" class="ma-form" novalidate>
    <h2>${a ? `Modifier l'avis des revenus ${a.annee}` : "Saisir un avis d'impôt sur le revenu"}</h2>
    <div class="ma-champs">${champ("annee", "Année des revenus", annee, { type: "number", attributs: 'min="1901" max="2999" step="1" required' })}</div>
    ${GROUPES_IMPOT.map(([titre, champs]) => `<fieldset class="ir-groupe"><legend>${titre}</legend><div class="ma-champs">
      ${champs.map(([nom, libelle, genre, note]) => champ(nom, libelle, enChamp(genre, valeurs[nom]), { suffixe: suffixe[genre] || "", note: note || "" })).join("")}
    </div></fieldset>`).join("")}${pied}</form>`;
}

function lireImpot(form) {
  const corps = {};
  for (const [, champs] of GROUPES_IMPOT) {
    for (const [nom, libelle, genre] of champs) {
      const texte = form.elements[nom].value;
      corps[nom] = genre === "euros" ? lireMontant(texte, libelle) : genre === "taux" ? lireTaux(texte, libelle)
        : genre === "entier" ? lireEntier(texte, libelle) : lireNombre(texte, libelle);
    }
  }
  return corps;
}

async function ongletImpot(zone, outils, racine, redessiner, lecture) {
  const v = await api.get("/api/fiscalite/impot");
  const a = v.annees, t = v.totaux;
  const ecarts = a.flatMap((x) => ["rfr", "bareme", "source"].filter((c) => x[c].controle && !x[c].controle.ok));
  outils.innerHTML = `<button type="button" class="btn btn-primary" id="ir-saisir" data-action="saisir">${icone("plus")}Saisir un avis</button>`;
  const bandeau = !a.length ? "" : ecarts.length
    ? `<p class="fi-manque" id="ir-bandeau">${icone("warning")}<span>${ecarts.length} contrôle${ecarts.length > 1 ? "s" : ""} en écart :
        un montant de l'avis est mal saisi (ou de signe inversé). <button type="button" class="btn-lien" data-action="voir-ecart">Voir le premier</button></span></p>`
    : `<p class="ir-tout-ok" id="ir-bandeau">${icone("check")}<span>Tous les contrôles sont OK : chaque avis se refait à partir de ses composantes.</span></p>`;
  const tot = (c) => `<td class="num">${signe(c)}</td>`;
  zone.innerHTML = `${bandeau}
    <section class="card tb-carte"><h2>Historique des avis</h2>
      ${lire(`<p>Une ligne par année de revenus. Le taux moyen rapporte l'impôt net au revenu imposable. Le solde de l'avis
        est positif quand il reste à payer, négatif quand l'administration rembourse. La dernière ligne compare la dernière
        année saisie à la première.</p>`)}
      ${historique(v)}</section>
    <section class="card tb-carte"><h2>Revenu fiscal de référence : d'où vient l'écart</h2>
      ${lire("<p>Le revenu fiscal de référence ajoute au revenu imposable les revenus exonérés : heures supplémentaires et prime de partage de la valeur. Le contrôle tolère un euro d'écart.</p>")}
      ${tableauImpot("ir-rfr", a, [["Revenu imposable", (x) => montant(x.revenu_imposable)], ["Revenu fiscal", (x) => montant(x.revenu_fiscal)],
    ["Écart", (x) => signe(x.rfr.ecart)], ["Heures sup. déclarant 1", (x) => montant(x.rfr.heures_sup_1)],
    ["Heures sup. déclarant 2", (x) => montant(x.rfr.heures_sup_2)], ["Prime de partage", (x) => montant(x.rfr.prime_partage)],
    ["Total exonéré", (x) => montant(x.rfr.exonere)]], { cle: "rfr" })}</section>
    <section class="card tb-carte"><h2>Du barème à l'impôt net</h2>
      ${lire("<p>Les lignes de l'avis, signées comme sur l'avis (une décote, une réduction, un crédit sont négatifs), doivent redonner l'impôt net.</p>")}
      ${tableauImpot("ir-bareme", a, [["Barème", (x) => signe(x.bareme.bareme)], ["Décote", (x) => signe(x.bareme.decote)],
    ["Réduction", (x) => signe(x.bareme.reduction)], ["Reprise d'avance", (x) => signe(x.bareme.reprise_avance)],
    ["Crédit frais de garde", (x) => signe(x.bareme.credit_garde)], ["Crédit modernisation", (x) => signe(x.bareme.credit_modernisation)],
    ["Impôt net", (x) => `<b>${montant(x.bareme.impot_net)}</b>`]], { cle: "bareme",
    pied: ["bareme", "decote", "reduction", "reprise_avance", "credit_garde", "credit_modernisation", "impot_net"].map((c) => tot(t.bareme[c])).join("") })}</section>
    <section class="card tb-carte"><h2>Prélèvement à la source et solde</h2>
      ${lire("<p>L'impôt net, moins la retenue à la source, plus l'avance de crédits reprise, redonne le solde de l'avis. Une couverture au-dessus de 100 % : trop prélevé, remboursement.</p>")}
      ${tableauImpot("ir-source", a, [["Impôt net", (x) => montant(x.source.impot_net)], ["Retenue à la source", (x) => montant(x.source.retenue_source)],
    ["Avance reprise", (x) => montant(x.source.avance_reprise)], ["Solde recalculé", (x) => signe(x.source.solde_recalcule)],
    ["Solde de l'avis", (x) => signe(x.source.solde)], ["Couverture", (x) => pourcent(x.source.couverture)]], { cle: "source" })}</section>
    <section class="card tb-carte"><h2>Crédit pour frais de garde</h2>
      ${lire("<p>Le montant retenu est plafonné : au-delà, les dépenses ne donnent pas de crédit. Le crédit obtenu est celui de l'avis, ici en positif.</p>")}
      ${tableauImpot("ir-garde", a, [["Dépenses déclarées", (x) => montant(x.garde.depenses)], ["Montant retenu", (x) => montant(x.garde.retenu)],
    ["Plafond atteint", (x) => (vide(x.garde.plafond_atteint) ? TIRET : x.garde.plafond_atteint ? "oui" : "non")],
    ["Crédit obtenu", (x) => montant(x.garde.credit)], ["Dépenses au-delà", (x) => montant(x.garde.au_dela)]],
  { pied: `<td class="num">${montant(t.garde.depenses)}</td><td class="num">${montant(t.garde.retenu)}</td><td></td><td class="num">${montant(t.garde.credit)}</td><td class="num">${montant(t.garde.au_dela)}</td>` })}</section>
    <section class="card tb-carte"><h2>Ce que rapporte l'exonération des heures supplémentaires</h2>
      ${lire("<p>Les revenus exonérés multipliés par le taux marginal : l'impôt qu'ils auraient coûté. Une estimation.</p>")}
      ${tableauImpot("ir-heures", a, [["Total exonéré", (x) => montant(x.heures_sup.exonere)], ["Taux marginal", (x) => pourcent(x.heures_sup.taux_marginal)],
    ["Économie estimée", (x) => montant(x.heures_sup.economie)], ["Part du revenu", (x) => pourcent(x.heures_sup.part)]],
  { pied: `<td class="num">${montant(t.heures_sup.exonere)}</td><td></td><td class="num">${montant(t.heures_sup.economie)}</td><td></td>` })}</section>
    <section class="card tb-carte" id="ir-synthese"><h2>Ce que disent ces années</h2>${synthese(v)}</section>`;

  const saisir = (x) => ouvrir(racine, formulaireImpot(v, x), async (f) => {
    const annee = lireEntier(f.annee.value, "Année des revenus");
    if (annee === null) throw new Error("Saisis l'année des revenus.");
    await api.put(`/api/fiscalite/impot/${annee}`, { ...lireImpot(f), depuis_pdf: documents.depuisPdf(f) });
    return `Avis des revenus ${annee} enregistré.`;
  }, redessiner);

  racine.addEventListener("click", async (ev) => {
    const bouton = ev.target.closest("[data-action]");
    if (!bouton || bouton.closest("#fi-dialogue")) return;
    const x = a.find((y) => String(y.annee) === bouton.dataset.annee);
    if (bouton.dataset.action === "saisir") saisir(null);
    else if (bouton.dataset.action === "modifier" && x) saisir(x);
    else if (bouton.dataset.action === "voir-ecart") {
      const ligne = zone.querySelector("tr.ir-ecart");
      ligne?.scrollIntoView({ behavior: "smooth", block: "center" });
      ligne?.classList.add("ir-vu");
    } else if (bouton.dataset.action === "supprimer" && x) {
      if (!confirm(`Supprimer l'avis des revenus ${x.annee} ?`)) return;
      try {
        await api.del(`/api/fiscalite/impot/${x.annee}`);
        api.toast(`Avis des revenus ${x.annee} supprimé.`, "ok");
        await redessiner();
      } catch (err) { echec(err); }
    }
  });

  if (lecture) {   // un avis lu dans un PDF : modification si l'année est déjà saisie
    const genres = Object.fromEntries(GROUPES_IMPOT.flatMap(([, champs]) => champs.map(([nom, , genre]) => [nom, genre])));
    const enChamp = (nom, x) => (nom === "annee" ? String(x) : genres[nom] === "euros" ? pourChamp(x)
      : genres[nom] === "taux" ? tauxChamp(x) : nombreChamp(x));
    const form = saisir(a.find((y) => y.annee === lecture.existant) || null);
    documents.preremplir(form, Object.fromEntries(Object.entries(lecture.champs).map(([k, x]) => [k, enChamp(k, x)])), lecture);
  }
}

// ================================================================== la page
const ONGLETS = [
  { id: "taxe-fonciere", titre: "Taxe foncière", afficher: ongletTaxeFonciere,
    resume: "Base, taux de chaque collectivité et frais de gestion, année par année ; les années sans avis sont projetées." },
  { id: "locale", titre: "Fiscalité locale", afficher: ongletLocale,
    resume: "Ce que coûte le logement (taxe foncière et service déchets), les levées de bac et deux simulations." },
  { id: "impot", titre: "Impôt sur le revenu", afficher: ongletImpot,
    resume: "Les avis année par année, les contrôles qui refont chaque avis à partir de ses lignes, et ce qu'ils disent." },
];

export async function afficher(conteneur, parametres) {
  const onglet = ONGLETS.find((o) => o.id === parametres.query.get("onglet")) || ONGLETS[0];
  const redessiner = () => afficher(conteneur, parametres).catch(echec);
  // Tout vit dans .fi-page, recréée à chaque rendu : ses écouteurs disparaissent avec elle.
  conteneur.innerHTML = `<div class="fi-page">
    <div class="head"><div><h1>Impôts</h1><div class="head-sub">${onglet.resume}</div></div><div class="head-tools" id="fi-outils"></div></div>
    <section id="lp-apercu" aria-live="polite"></section>
    <nav class="fi-onglets" aria-label="Rubriques des impôts">${ONGLETS.map((o) => `<a href="#/fiscalite?onglet=${o.id}"${o === onglet ? ' aria-current="page"' : ""}>${o.titre}</a>`).join("")}</nav>
    <div class="an-pile" id="fi-corps"></div>
    <dialog class="ma-dialogue" id="fi-dialogue" aria-label="Saisie"></dialog></div>`;
  const racine = conteneur.querySelector(".fi-page");
  const lecture = documents.reprendre(parametres.query.get("lecture"));
  const outils = racine.querySelector("#fi-outils");
  await onglet.afficher(racine.querySelector("#fi-corps"), outils, racine, redessiner,
    lecture?.onglet?.replace("_", "-") === onglet.id ? lecture : null);
  outils.insertAdjacentHTML("afterbegin", documents.bouton());
  documents.brancher(racine, racine.querySelector("#lp-apercu"));
}

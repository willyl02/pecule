// Tableau de bord : la vue de la personne, composée de tuiles (spec lot 9 § 6.1 à 6.3) ; sans vue enregistrée, la vue
// d'origine. Une tuile montre une carte (une copie, dessinée par le même code que dans sa page) ou une tuile libre ;
// elle a une largeur (douzièmes), une hauteur (0 : automatique, sinon des rangées de 120 px, au dixième), un titre et
// des réglages.
// « Modifier la vue » : déplacer (boutons ou glisser-déposer), élargir, rehausser, régler (roue crantée), retirer,
// ajouter, revenir à la vue d'origine ; chaque changement est enregistré aussitôt (préférence `tableau_de_bord`).
import * as api from "../api.js";
import { MOIS, dateCourte, echapper, euros } from "../format.js";
import { icone } from "../icones.js";
import { carte, contexte } from "../cartes/index.js";
import { catalogue, defauts, monterVue, regler } from "../cartes/vue.js";
import { allerAuMois } from "../cartes/tableau-de-bord.js";
import "../cartes/graphiques.js";
import "../cartes/budget.js";
import "../cartes/charges.js";
import "../cartes/tendances.js";
import "../cartes/bilan.js";
import "../cartes/patrimoine.js";
import "../cartes/projets.js";
import "../cartes/prevision.js";
import "../cartes/libres.js";
import "../cartes/assistant.js";
import { deposer as deposerFiches } from "./fiches-de-paie.js";
import { importer } from "./importer.js";

export { HAUTEUR_MAX, HAUTEUR_MIN, hauteurEnMots, LARGEURS } from "../cartes/vue.js";

// La barre d'imports, tout en haut : chaque bouton ouvre le choix de fichiers, puis la page Importer en montre l'aperçu
// (un relevé n'est importé qu'après « Importer » ; un PDF pré-remplit le formulaire de sa page).
const IMPORTS = [
  { id: "releves", libelle: "Relevés CSV", aide: "Relevés du compte et des cartes (.csv)", accept: ".csv,text/csv", icone: "upload" },
  { id: "paypal", libelle: "PayPal", aide: "Export PayPal (Download.csv)", accept: ".csv,text/csv", icone: "upload" },
  { id: "eau", libelle: "Facture d'eau", aide: "Facture d'eau en PDF", accept: ".pdf,application/pdf", icone: "receipt" },
  { id: "electricite", libelle: "Facture d'électricité", aide: "Facture d'électricité en PDF", accept: ".pdf,application/pdf", icone: "receipt" },
  { id: "impots", libelle: "Impôts et taxes", aide: "Avis d'impôt sur le revenu, taxe foncière, déchets (PDF)", accept: ".pdf,application/pdf", icone: "receipt" },
  { id: "paie", libelle: "Bulletins de paie", aide: "Tes PDF, ou l'archive .zip de ton coffre-fort de paie", accept: ".pdf,.zip,application/pdf,application/zip", icone: "wallet" },
];

function barreImports() {
  return `<nav class="tb-imports" aria-label="Importer">
    ${IMPORTS.map((x) => `<button type="button" class="btn" data-import="${x.id}" title="${echapper(x.aide)}">${icone(x.icone)}${echapper(x.libelle)}</button>`).join("")}
    <input type="file" id="tb-fichiers" multiple hidden>
    <span class="tb-imports-aide" role="status">ou dépose tes fichiers ici</span></nav>`;
}

function brancherImports(page) {
  const barre = page.querySelector(".tb-imports");
  const champ = barre.querySelector("#tb-fichiers");
  // L'envoi part ici même, dans l'événement ; la page Importer s'ouvre une fois les fichiers lus
  const aide = barre.querySelector(".tb-imports-aide"), invite = aide.textContent;
  const occuper = (oui, texte) => {
    barre.classList.toggle("lecture", oui);
    barre.querySelectorAll("[data-import]").forEach((b) => { b.disabled = oui; });
    aide.textContent = texte;
  };
  const lire = (fichiers, quoi = null) => {
    const nombre = fichiers.length;
    if (!nombre) return;
    if (quoi === "paie" || [...fichiers].every((f) => /\.zip$/i.test(f.name))) {
      deposerFiches(fichiers).catch((err) => { api.toast(err.message, "erreur"); occuper(false, invite); });
    } else importer(fichiers);
    occuper(true, `Lecture de ${nombre > 1 ? `tes ${nombre} fichiers` : "ton fichier"}…`);
  };
  barre.addEventListener("click", (ev) => {
    const b = ev.target.closest("[data-import]");
    if (!b) return;
    champ.accept = IMPORTS.find((x) => x.id === b.dataset.import).accept;
    champ.dataset.quoi = b.dataset.import;
    champ.click();
  });
  champ.addEventListener("change", () => { lire(champ.files, champ.dataset.quoi); champ.value = ""; });
  barre.addEventListener("dragover", (ev) => { ev.preventDefault(); barre.classList.add("survol"); });
  barre.addEventListener("dragleave", () => barre.classList.remove("survol"));
  barre.addEventListener("drop", (ev) => {
    ev.preventDefault();
    barre.classList.remove("survol");
    lire(ev.dataTransfer.files);
  });
}

// Découvert à venir : le premier mois où le solde projeté passerait sous zéro, et un bouton qui y envoie la Projection.
function bandeauAlerte(zone, a) {
  const mois = `${MOIS[Number(a.mois.slice(5, 7)) - 1]} ${a.mois.slice(0, 4)}`;
  const jour = (iso) => `${Number(iso.slice(8, 10))} ${MOIS[Number(iso.slice(5, 7)) - 1]}`;
  zone.innerHTML = `<div class="tb-alerte-decouvert${a.depasse ? " tb-alerte-forte" : ""}" role="alert">${icone("warning")}
    <p>Découvert prévu : le compte passerait sous zéro le <b>${jour(a.date)} ${a.date.slice(0, 4)}</b>, jusqu'à
      <b class="montant">${euros(a.point_bas)}</b> le ${jour(a.point_bas_le)}${a.depasse ? ", au-delà du découvert autorisé" : ""}.</p>
    <button type="button" class="btn" data-mois="${a.mois}">Voir ${mois}</button>
    <a class="btn btn-ghost icon-btn" href="#/reglages?section=alertes" title="Choisir quand être prévenu">${icone("settings", "Choisir quand être prévenu")}</a></div>`;
  zone.querySelector("button").addEventListener("click", () => {
    if (!allerAuMois(a.mois)) api.toast("Ajoute la tuile « Projection du mois » (Modifier la vue) pour voir ce mois.", "info");
  });
}

// Le journal prend du retard : tous les calculs en partent.
async function bandeauRappel(page) {
  const r = await api.get("/api/rappel-import");
  if (!r.montrer || !page.isConnected) return;
  const zone = page.querySelector("#tb-rappel");
  const dates = r.en_retard.length === r.releves.length ? [...new Set(r.en_retard.map((x) => x.au))] : [];
  zone.innerHTML = `<div class="tb-alerte-decouvert" role="status">${icone("calendar")}
    <p>${dates.length === 1 ? `Les relevés s'arrêtent au <b>${dateCourte(dates[0])}</b>, il y a ${r.jours} jours`
    : `Des relevés prennent du retard : ${r.en_retard.map((x) => `<b>${echapper(x.compte)}</b> au ${dateCourte(x.au)}`).join(", ")}`}.
      Reste à vivre, budgets et projection partent de là.</p>
    <a class="btn btn-primary" href="#/importer">Importer</a>
    <button type="button" class="btn btn-ghost" title="Me le redire dans trois jours">Plus tard</button></div>`;
  zone.querySelector("button").addEventListener("click", async () => {
    try { await api.post("/api/rappel-import/plus-tard"); zone.innerHTML = ""; } catch (err) { api.toast(err.message, "erreur"); }
  });
}

let edition = false;   // le mode « Modifier la vue » survit au redessin de la page

export async function afficher(conteneur, parametres) {
  const annee = parametres.annee;
  // le cadre de la page est posé tout de suite : si la personne change de page (ou si la page est redessinée) pendant
  // le chargement, ce dessin-ci, détaché, s'arrête au lieu d'écraser le nouveau
  conteneur.innerHTML = `<div class="tb-page${edition ? " tb-edition" : ""}">${barreImports()}<div class="head"><div><h1>Tableau de bord</h1>
      <div class="head-sub" id="tb-sous-titre">L'année ${annee} en vision budget.</div></div>
      <div class="head-tools tb-outils">${edition
    ? `<button type="button" class="btn" id="tb-ajouter">${icone("plus")}Ajouter une tuile</button>
      <button type="button" class="btn btn-ghost" id="tb-origine">Revenir à la vue d'origine</button>
      <button type="button" class="btn btn-primary" id="tb-terminer">${icone("check")}Terminer</button>
      <span class="tb-compte" id="tb-compte"></span>`
    : `<button type="button" class="btn" id="tb-modifier">${icone("pencil")}Modifier la vue</button>`}</div></div>
    <div id="tb-rappel"></div>
    <div id="tb-alerte"></div>
    <div class="tuile-grille" id="tb-cartes"></div>
    <dialog class="ma-dialogue" id="tb-catalogue" aria-label="Ajouter une tuile"></dialog>
    <dialog class="ma-dialogue" id="tb-reglage" aria-label="Régler la tuile"></dialog></div>`;
  const page = conteneur.querySelector(".tb-page");
  brancherImports(page);
  if (!edition) bandeauRappel(page).catch(() => { /* le rappel attendra le prochain affichage */ });
  // les boutons d'en-tête répondent dès qu'ils sont là ; ceux qui ont besoin de la vue attendent qu'elle soit lue
  const outils = {};
  const vueLue = new Promise((resoudre) => { outils.resoudre = resoudre; });
  page.querySelector(".tb-outils").addEventListener("click", async (ev) => {
    const bouton = ev.target.closest("button");
    if (!bouton) return;
    const redessinerPage = () => afficher(conteneur, parametres);
    if (bouton.id === "tb-modifier") { edition = true; await redessinerPage(); return; }
    if (bouton.id === "tb-terminer") { edition = false; await redessinerPage(); return; }
    const x = await vueLue;
    if (bouton.id === "tb-ajouter") catalogue(page.querySelector("#tb-catalogue"), x.typesListe, x.tuiles, x.ajouter);
    else if (bouton.id === "tb-origine" && confirm("Revenir à la vue d'origine ? Les tuiles ajoutées sont retirées du Tableau de bord (pas de leur page).")) {
      await x.enregistrerOuDire(null);
    }
  });
  const { types: typesListe, vue } = await api.get("/api/tableau-de-bord/cartes");
  if (!page.isConnected) return;
  const types = Object.fromEntries(typesListe.map((t) => [t.type, t]));
  const tuiles = vue.tuiles;
  const n = tuiles.filter((t) => carte(t.type)).length;
  const compte = page.querySelector("#tb-compte");
  if (compte) compte.textContent = `${n} tuile${n > 1 ? "s" : ""}`;
  const racine = conteneur.querySelector(".tb-page");
  const grille = racine.querySelector("#tb-cartes");
  const redessiner = () => afficher(conteneur, parametres);

  /** Enregistre la composition (null : vue d'origine) ; rend le message d'erreur du serveur, ou rien. */
  async function enregistrer(nouvelles) {
    try {
      const valeur = nouvelles === null ? null : JSON.stringify({ version: 2, tuiles: nouvelles });
      await api.post("/api/preferences", { cle: "tableau_de_bord", valeur });
      parametres.app.rafraichirMoi().catch(() => {});   // le reste de l'application relira la vue à jour
      await redessiner();
      return null;
    } catch (err) { return err.message; }
  }
  const enregistrerOuDire = async (nouvelles) => {
    const erreur = await enregistrer(nouvelles);
    if (erreur) api.toast(erreur, "erreur");
  };
  const dialogueReglage = racine.querySelector("#tb-reglage");

  async function ajouter(type) {
    const spec = types[type];
    const t = { type, w: spec.largeur, h: spec.hauteur, titre: "", reglages: defauts(spec) };
    // une tuile libre n'a de sens qu'avec ce qu'elle suit : ses réglages d'abord
    if (carte(type)?.reglerAvantAjout) regler(dialogueReglage, t, spec, (pret) => enregistrer([...tuiles, pret]));
    else await enregistrerOuDire([...tuiles, t]);
  }

  outils.resoudre({ typesListe, tuiles, ajouter, enregistrerOuDire });

  const ctx = contexte({ annee, page: "tableau-de-bord", recharger: redessiner });
  await monterVue(grille, { tuiles, types, ctx, edition, enregistrer, dialogueReglage });
  const d = await ctx.charger(`/api/tableau-de-bord?annee=${annee}`).catch(() => null);
  if (d?.alerte) bandeauAlerte(racine.querySelector("#tb-alerte"), d.alerte);
  if (d?.compte) racine.querySelector("#tb-sous-titre").innerHTML = `L'année ${annee} en vision budget ; le solde du compte suit <b>${echapper(d.compte)}</b>.`;
}

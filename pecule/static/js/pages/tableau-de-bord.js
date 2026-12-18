// Tableau de bord : la vue de la personne, composée de tuiles (spec lot 9 § 6.1 à 6.3) ; sans vue enregistrée, la vue
// d'origine. Une tuile montre une carte (une copie, dessinée par le même code que dans sa page) ou une tuile libre ;
// elle a une largeur (douzièmes), une hauteur (0 : automatique, sinon des rangées de 120 px, au dixième), un titre et
// des réglages.
// « Modifier la vue » : déplacer (boutons ou glisser-déposer), élargir, rehausser, régler (roue crantée), retirer,
// ajouter, revenir à la vue d'origine ; chaque changement est enregistré aussitôt (préférence `tableau_de_bord`).
import * as api from "../api.js";
import { echapper } from "../format.js";
import { icone } from "../icones.js";
import { afficherTuiles, carte, contexte, EDITEURS_REGLAGES } from "../cartes/index.js";
import "../cartes/tableau-de-bord.js";
import "../cartes/graphiques.js";
import "../cartes/budget.js";
import "../cartes/charges.js";
import "../cartes/tendances.js";
import "../cartes/bilan.js";
import "../cartes/epargne.js";
import "../cartes/projets.js";
import "../cartes/prevision.js";
import "../cartes/libres.js";
import "../cartes/assistant.js";
import { importer } from "./importer.js";

export const LARGEURS = [3, 4, 6, 8, 9, 12];
export const HAUTEUR_MIN = 0.5, HAUTEUR_MAX = 8;
const RANGEE = 120;   // px, comme .tuile-fixe dans app.css
const POURCENTS = { 3: "25 %", 4: "33 %", 6: "50 %", 8: "66 %", 9: "75 %", 12: "100 %" };
const TITRES_PAGES = {
  "tableau-de-bord": "Tableau de bord", graphiques: "Graphiques", budget: "Budget", charges: "Charges",
  tendances: "Tendances", bilan: "Bilan", epargne: "Épargne", prevision: "Prévision",
};
// La barre d'imports, tout en haut : chaque bouton ouvre le choix de fichiers, puis la page Importer en montre l'aperçu
// (un relevé n'est importé qu'après « Importer » ; un PDF pré-remplit le formulaire de sa page).
const IMPORTS = [
  { id: "releves", libelle: "Relevés CSV", aide: "Relevés du compte et des cartes (.csv)", accept: ".csv,text/csv", icone: "upload" },
  { id: "paypal", libelle: "PayPal", aide: "Export PayPal (Download.csv)", accept: ".csv,text/csv", icone: "upload" },
  { id: "eau", libelle: "Facture d'eau", aide: "Facture d'eau en PDF", accept: ".pdf,application/pdf", icone: "receipt" },
  { id: "electricite", libelle: "Facture d'électricité", aide: "Facture d'électricité en PDF", accept: ".pdf,application/pdf", icone: "receipt" },
  { id: "impots", libelle: "Impôts et taxes", aide: "Avis d'impôt sur le revenu, taxe foncière, déchets (PDF)", accept: ".pdf,application/pdf", icone: "receipt" },
];

function barreImports() {
  return `<nav class="tb-imports" aria-label="Importer">
    ${IMPORTS.map((x) => `<button type="button" class="btn" data-import="${x.id}" title="${echapper(x.aide)}">${icone(x.icone)}${echapper(x.libelle)}</button>`).join("")}
    <input type="file" id="tb-fichiers" multiple hidden>
    <span class="tb-imports-aide">ou dépose tes fichiers ici</span></nav>`;
}

function brancherImports(page) {
  const barre = page.querySelector(".tb-imports");
  const champ = barre.querySelector("#tb-fichiers");
  barre.addEventListener("click", (ev) => {
    const b = ev.target.closest("[data-import]");
    if (!b) return;
    champ.accept = IMPORTS.find((x) => x.id === b.dataset.import).accept;
    champ.click();
  });
  champ.addEventListener("change", () => {
    const fichiers = [...champ.files];
    champ.value = "";
    if (fichiers.length) importer(fichiers);
  });
  barre.addEventListener("dragover", (ev) => { ev.preventDefault(); barre.classList.add("survol"); });
  barre.addEventListener("dragleave", () => barre.classList.remove("survol"));
  barre.addEventListener("drop", (ev) => {
    ev.preventDefault();
    barre.classList.remove("survol");
    if (ev.dataTransfer.files.length) importer(ev.dataTransfer.files);
  });
}

let edition = false;   // le mode « Modifier la vue » survit au redessin de la page

/** La hauteur écrite à la française : « 2,4 », « Auto » pour 0. */
export const hauteurEnMots = (h) => (h ? String(h).replace(".", ",") : "Auto");

/** Arrondit au dixième, entre HAUTEUR_MIN et HAUTEUR_MAX. */
const auDixieme = (h) => Math.min(HAUTEUR_MAX, Math.max(HAUTEUR_MIN, Math.round(h * 10) / 10));

/** La hauteur que la tuile occupe à l'écran, en rangées au dixième (pour partir d'« Auto »). */
function hauteurMesuree(el) {
  const ecart = parseFloat(getComputedStyle(el.parentElement).rowGap) || 0;
  return auDixieme((el.getBoundingClientRect().height + ecart) / (RANGEE + ecart));
}

function titreDe(t, types) {
  return t.titre || carte(t.type)?.titre || types[t.type]?.libelle || t.type;
}

function barre(t, i, n, types) {
  const titre = echapper(titreDe(t, types));
  const k = LARGEURS.indexOf(t.w);
  const b = (outil, texte, libelle, inactif) => `<button type="button" class="btn btn-ghost" data-outil="${outil}"
    aria-label="${libelle}" title="${libelle}"${inactif ? " disabled" : ""}>${texte}</button>`;
  return `<div class="tuile-outils" role="toolbar" aria-label="Outils de la tuile « ${titre} »">
    <span class="tuile-groupe">${b("avant", "←", "Déplacer avant", i === 0)}${b("apres", "→", "Déplacer après", i === n - 1)}</span>
    <span class="tuile-groupe" title="Largeur">${b("largeur-", "−", "Largeur : moins", k <= 0)}<span class="tuile-valeur"
      data-valeur="largeur">↔ ${POURCENTS[t.w] || `${t.w}/12`}</span>${b("largeur+", "+", "Largeur : plus", k >= LARGEURS.length - 1)}</span>
    <span class="tuile-groupe" title="Hauteur (au dixième de rangée)">${b("hauteur-", "−", "Hauteur : moins un dixième", t.h && t.h <= HAUTEUR_MIN)}<span class="tuile-valeur"
      data-valeur="hauteur">↕ ${hauteurEnMots(t.h)}</span>${b("hauteur+", "+", "Hauteur : plus un dixième", t.h >= HAUTEUR_MAX)}</span>
    <span class="tuile-groupe">${b("regler", icone("settings"), `Régler la tuile « ${titre} »`)}${
  b("retirer", icone("trash"), `Retirer la tuile « ${titre} »`)}</span></div>`;
}

function defauts(type) {
  return Object.fromEntries((type.reglages || []).map((r) => [r.cle, structuredClone(r.defaut)]));
}

/** Le catalogue : les cartes par page, puis les tuiles libres ; une carte peut être posée plusieurs fois. */
function catalogue(dialogue, typesListe, tuiles, ajouter) {
  const presents = new Set(tuiles.map((t) => t.type));
  const bouton = (t) => `<button type="button" class="btn" data-ajouter="${t.type}">${echapper(carte(t.type).titre || t.libelle)}${
    presents.has(t.type) ? "<small>déjà sur le Tableau de bord</small>" : ""}</button>`;
  const cartes = typesListe.filter((t) => t.page && carte(t.type));
  const libres = typesListe.filter((t) => !t.page && carte(t.type));
  const pages = [...new Set(cartes.map((t) => t.page))];
  dialogue.innerHTML = `<div class="tb-catalogue"><h2>Ajouter une tuile</h2>
      <p class="st-intro">Une tuile ajoutée va en bas du Tableau de bord ; une carte reste aussi dans sa page.</p>
      ${pages.map((page) => `<section><h3>${echapper(TITRES_PAGES[page] || page)}</h3><div class="tb-catalogue-liste">${
    cartes.filter((t) => t.page === page).map(bouton).join("")}</div></section>`).join("")}
      ${libres.length ? `<section class="tb-libres"><h3>Tuiles libres</h3><div class="tb-catalogue-liste">${libres.map((t) => `<button type="button"
        class="btn" data-ajouter="${t.type}">${echapper(t.libelle)}<small>${echapper(carte(t.type).indice || "")}</small></button>`).join("")}</div></section>` : ""}
      <div class="inline-actions"><button type="button" class="btn btn-ghost" data-action="fermer">Fermer</button></div></div>`;
  dialogue.querySelector("[data-action=fermer]").addEventListener("click", () => dialogue.close());
  dialogue.querySelectorAll("[data-ajouter]").forEach((b) => b.addEventListener("click", async () => {
    dialogue.close();
    await ajouter(b.dataset.ajouter);
  }));
  dialogue.showModal();
}

/** La roue crantée : le titre, les réglages du type, puis la taille (largeur en % de la page, hauteur au dixième) ;
 * `enregistrer(tuile)` rend un message d'erreur ou rien. */
function regler(dialogue, t, type, enregistrer) {
  const titreCarte = carte(t.type)?.titre || type.libelle;
  const editeurs = [];
  dialogue.innerHTML = `<form class="tb-reglage-form" method="dialog" novalidate><h2>Régler la tuile</h2>
      <label class="champ">Titre <input name="titre" maxlength="60" value="${echapper(t.titre || "")}" placeholder="${echapper(titreCarte)}"></label>
      <div class="tb-reglages"></div>
      <fieldset class="tb-taille"><legend>Taille</legend>
        <label class="champ">Largeur (% de la page) <select name="w">${LARGEURS.map((w) => `<option value="${w}"${
  w === t.w ? " selected" : ""}>${POURCENTS[w]}</option>`).join("")}</select></label>
        <div class="champ tb-hauteur">Hauteur (rangées, au dixième)
          <span class="tb-hauteur-ligne"><button type="button" class="btn btn-ghost" data-pas="-1" aria-label="Hauteur : moins un dixième">−</button>
            <input name="h" type="number" inputmode="decimal" step="0.1" min="${HAUTEUR_MIN}" max="${HAUTEUR_MAX}" placeholder="Auto"
              aria-label="Hauteur en rangées" value="${t.h || ""}">
            <button type="button" class="btn btn-ghost" data-pas="1" aria-label="Hauteur : plus un dixième">+</button>
            <label class="tb-auto"><input type="checkbox" name="auto"${t.h ? "" : " checked"}> Auto</label></span>
          <small>De ${hauteurEnMots(HAUTEUR_MIN)} à ${HAUTEUR_MAX} rangées de ${RANGEE} px ; « Auto » : la tuile prend la place de son contenu.</small></div>
      </fieldset>
      <p class="msg" hidden></p>
      <div class="inline-actions"><button type="button" class="btn btn-ghost" data-action="annuler">Annuler</button>
        <button type="submit" class="btn btn-primary">Enregistrer</button></div></form>`;
  const zone = dialogue.querySelector(".tb-reglages");
  for (const r of type.reglages || []) {
    const editeur = EDITEURS_REGLAGES[r.genre];
    if (!editeur) continue;
    const bloc = document.createElement("div");
    bloc.className = "tb-reglage";
    bloc.dataset.cle = r.cle;
    zone.append(bloc);
    editeurs.push([r.cle, editeur(bloc, r, t.reglages?.[r.cle] ?? structuredClone(r.defaut))]);
  }
  const msg = dialogue.querySelector(".msg");
  const form = dialogue.querySelector("form");
  const champH = form.elements.h, auto = form.elements.auto;
  // « Auto » coché vide la hauteur ; une hauteur tapée (ou un pas) décoche « Auto »
  auto.addEventListener("change", () => {
    if (auto.checked) champH.value = "";
    else if (!champH.value) champH.value = t.h || 3;
  });
  champH.addEventListener("input", () => { auto.checked = champH.value === ""; });
  form.querySelectorAll("[data-pas]").forEach((b) => b.addEventListener("click", () => {
    const depart = champH.value === "" ? (t.h || 3) : Number(champH.value);
    champH.value = auDixieme(depart + Number(b.dataset.pas) / 10);
    auto.checked = false;
  }));
  dialogue.querySelector("[data-action=annuler]").addEventListener("click", () => dialogue.close());
  form.addEventListener("submit", async (ev) => {
    ev.preventDefault();
    const reglages = { ...(t.reglages || {}) };
    for (const [cle, ed] of editeurs) reglages[cle] = ed.valeur();
    let h = 0;
    if (!auto.checked && champH.value !== "") {
      h = Number(champH.value);
      if (!Number.isFinite(h) || h < HAUTEUR_MIN || h > HAUTEUR_MAX || Math.abs(h * 10 - Math.round(h * 10)) > 1e-6) {
        msg.textContent = `La hauteur va de ${hauteurEnMots(HAUTEUR_MIN)} à ${HAUTEUR_MAX} rangées, au dixième (laisse vide pour « Auto »).`;
        msg.hidden = false;
        return;
      }
      h = Math.round(h * 10) / 10;
    }
    const erreur = await enregistrer({ ...t, titre: form.elements.titre.value.trim(), reglages, w: Number(form.elements.w.value), h });
    if (erreur) { msg.textContent = erreur; msg.hidden = false; } else dialogue.close();
  });
  dialogue.showModal();
}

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
    <div class="tuile-grille" id="tb-cartes"></div>
    <dialog class="ma-dialogue" id="tb-catalogue" aria-label="Ajouter une tuile"></dialog>
    <dialog class="ma-dialogue" id="tb-reglage" aria-label="Régler la tuile"></dialog></div>`;
  const page = conteneur.querySelector(".tb-page");
  brancherImports(page);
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
  const visibles = tuiles.filter((t) => carte(t.type));
  const n = visibles.length;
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
  const ouvrirReglage = (t, apres) => regler(racine.querySelector("#tb-reglage"), t, types[t.type], apres);
  const remplacer = (t) => enregistrer(tuiles.map((x) => (x.id === t.id ? t : x)));

  async function ajouter(type) {
    const spec = types[type];
    const t = { type, w: spec.largeur, h: spec.hauteur, titre: "", reglages: defauts(spec) };
    // une tuile libre n'a de sens qu'avec ce qu'elle suit : ses réglages d'abord
    if (carte(type)?.reglerAvantAjout) ouvrirReglage(t, (pret) => enregistrer([...tuiles, pret]));
    else await enregistrerOuDire([...tuiles, t]);
  }

  outils.resoudre({ typesListe, tuiles, ajouter, enregistrerOuDire });

  const ctx = contexte({ annee, page: "tableau-de-bord", recharger: redessiner });
  ctx.regler = (t) => ouvrirReglage(t, remplacer);
  await afficherTuiles(grille, tuiles, ctx);

  if (edition) {
    visibles.forEach((t, i) => grille.querySelector(`[data-tuile="${t.id}"]`)?.insertAdjacentHTML("afterbegin", barre(t, i, n, types)));
    /** Déplace la tuile `id` avant ou après la tuile visible `cible` (les tuiles inconnues gardent leur place). */
    const deplacer = (id, cible, apres) => {
      const liste = tuiles.filter((x) => x.id !== id);
      const j = liste.findIndex((x) => x.id === cible);
      liste.splice(apres ? j + 1 : j, 0, tuiles.find((x) => x.id === id));
      return liste;
    };
    grille.addEventListener("click", async (ev) => {
      const b = ev.target.closest(".tuile-outils [data-outil]");
      if (!b) return;
      const t = tuiles.find((x) => x.id === b.closest(".tuile").dataset.tuile);
      const i = visibles.indexOf(t);
      const outil = b.dataset.outil;
      if (outil === "avant") await enregistrerOuDire(deplacer(t.id, visibles[i - 1].id, false));
      else if (outil === "apres") await enregistrerOuDire(deplacer(t.id, visibles[i + 1].id, true));
      else if (outil.startsWith("largeur")) {
        const k = LARGEURS.indexOf(t.w) + (outil.endsWith("+") ? 1 : -1);
        await enregistrerOuDire(tuiles.map((x) => (x === t ? { ...x, w: LARGEURS[k] } : x)));
      } else if (outil.startsWith("hauteur")) {
        // au dixième ; depuis « Auto », on part de la hauteur que la tuile a à l'écran
        const depart = t.h || hauteurMesuree(b.closest(".tuile"));
        const h = auDixieme(depart + (outil.endsWith("+") ? 0.1 : -0.1));
        await enregistrerOuDire(tuiles.map((x) => (x === t ? { ...x, h } : x)));
      } else if (outil === "regler") ctx.regler(t);
      else if (outil === "retirer") await enregistrerOuDire(tuiles.filter((x) => x !== t));
    });
    // Glisser-déposer (ordinateur) : avant ou après la tuile visée, selon la moitié où l'on lâche.
    let tenue = null;
    grille.querySelectorAll(".tuile").forEach((el) => {
      el.draggable = true;
      el.addEventListener("dragstart", (ev) => {
        tenue = el.dataset.tuile;
        ev.dataTransfer.effectAllowed = "move";
        ev.dataTransfer.setData("text/plain", tenue);
        el.classList.add("tuile-tenue");
      });
      el.addEventListener("dragend", () => {
        tenue = null;
        grille.querySelectorAll(".tuile").forEach((x) => x.classList.remove("tuile-tenue", "tuile-avant", "tuile-apres"));
      });
      el.addEventListener("dragover", (ev) => {
        if (!tenue || tenue === el.dataset.tuile) return;
        ev.preventDefault();
        const r = el.getBoundingClientRect();
        const apres = ev.clientX > r.left + r.width / 2;
        el.classList.toggle("tuile-apres", apres);
        el.classList.toggle("tuile-avant", !apres);
      });
      el.addEventListener("dragleave", () => el.classList.remove("tuile-avant", "tuile-apres"));
      el.addEventListener("drop", async (ev) => {
        if (!tenue || tenue === el.dataset.tuile) return;
        ev.preventDefault();
        const r = el.getBoundingClientRect();
        const id = tenue;
        tenue = null;
        await enregistrerOuDire(deplacer(id, el.dataset.tuile, ev.clientX > r.left + r.width / 2));
      });
    });
  }
  const d = await ctx.charger(`/api/tableau-de-bord?annee=${annee}`).catch(() => null);
  if (d?.compte) racine.querySelector("#tb-sous-titre").innerHTML = `L'année ${annee} en vision budget ; le solde du compte suit <b>${echapper(d.compte)}</b>.`;
}

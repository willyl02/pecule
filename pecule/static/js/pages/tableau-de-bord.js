// Tableau de bord : la vue de la personne, composée de tuiles (spec lot 9 § 6.1 à 6.3) ; sans vue enregistrée, la vue
// d'origine. Une tuile montre une carte (une copie, dessinée par le même code que dans sa page) ou une tuile libre ;
// elle a une largeur (douzièmes), une hauteur (0 : automatique, sinon des rangées de 120 px), un titre et des réglages.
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
import "../cartes/prevision.js";
import "../cartes/libres.js";

export const LARGEURS = [3, 4, 6, 8, 9, 12];
export const HAUTEUR_MAX = 8;
const POURCENTS = { 3: "25 %", 4: "33 %", 6: "50 %", 8: "66 %", 9: "75 %", 12: "100 %" };
const TITRES_PAGES = {
  "tableau-de-bord": "Tableau de bord", graphiques: "Graphiques", budget: "Budget", charges: "Charges",
  tendances: "Tendances", bilan: "Bilan", epargne: "Épargne", prevision: "Prévision",
};
let edition = false;   // le mode « Modifier la vue » survit au redessin de la page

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
    <span class="tuile-groupe" title="Hauteur">${b("hauteur-", "−", "Hauteur : moins", t.h <= 0)}<span class="tuile-valeur"
      data-valeur="hauteur">↕ ${t.h ? t.h : "Auto"}</span>${b("hauteur+", "+", "Hauteur : plus", t.h >= HAUTEUR_MAX)}</span>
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

/** La roue crantée : le titre, puis les réglages du type ; `enregistrer(tuile)` rend un message d'erreur ou rien. */
function regler(dialogue, t, type, enregistrer) {
  const titreCarte = carte(t.type)?.titre || type.libelle;
  const editeurs = [];
  dialogue.innerHTML = `<form class="tb-reglage-form" method="dialog"><h2>Régler la tuile</h2>
      <label class="champ">Titre <input name="titre" maxlength="60" value="${echapper(t.titre || "")}" placeholder="${echapper(titreCarte)}"></label>
      <div class="tb-reglages"></div>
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
  dialogue.querySelector("[data-action=annuler]").addEventListener("click", () => dialogue.close());
  dialogue.querySelector("form").addEventListener("submit", async (ev) => {
    ev.preventDefault();
    const reglages = { ...(t.reglages || {}) };
    for (const [cle, ed] of editeurs) reglages[cle] = ed.valeur();
    const erreur = await enregistrer({ ...t, titre: dialogue.querySelector("input[name=titre]").value.trim(), reglages });
    if (erreur) { msg.textContent = erreur; msg.hidden = false; } else dialogue.close();
  });
  dialogue.showModal();
}

export async function afficher(conteneur, parametres) {
  const annee = parametres.annee;
  // le cadre de la page est posé tout de suite : si la personne change de page (ou si la page est redessinée) pendant
  // le chargement, ce dessin-ci, détaché, s'arrête au lieu d'écraser le nouveau
  conteneur.innerHTML = `<div class="tb-page${edition ? " tb-edition" : ""}"><div class="head"><div><h1>Tableau de bord</h1>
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
        const h = Math.min(HAUTEUR_MAX, Math.max(0, t.h + (outil.endsWith("+") ? 1 : -1)));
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

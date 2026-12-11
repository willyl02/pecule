// Tableau de bord : la vue de la personne, composée de cartes (spec lot 7 § 6.2 et 6.3) ; sans vue enregistrée, la
// vue d'origine. Les cartes des autres pages y sont des copies, dessinées par le même code que dans leur page.
// « Modifier la vue » : ajouter, monter, descendre, retirer, revenir à la vue d'origine ; chaque changement est
// enregistré aussitôt dans la préférence `tableau_de_bord` de la personne.
import * as api from "../api.js";
import { echapper } from "../format.js";
import { icone } from "../icones.js";
import { afficherCartes, carte, contexte } from "../cartes/index.js";
import "../cartes/tableau-de-bord.js";
import "../cartes/graphiques.js";
import "../cartes/budget.js";
import "../cartes/charges.js";
import "../cartes/tendances.js";
import "../cartes/bilan.js";
import "../cartes/epargne.js";
import "../cartes/prevision.js";

export const VUE_ORIGINE = ["reste-a-vivre", "indicateurs", "douze-mois", "rapprochement", "flux-compte", "excedent",
  "socle-charges", "projection"];
const TITRES_PAGES = {
  "tableau-de-bord": "Tableau de bord", graphiques: "Graphiques", budget: "Budget", charges: "Charges",
  tendances: "Tendances", bilan: "Bilan", epargne: "Épargne", prevision: "Prévision",
};
let edition = false;   // le mode « Modifier la vue » survit au redessin de la page

/** La vue enregistrée (même règle que pecule/vues.py : cartes inconnues ignorées, vide → vue d'origine). */
export function vueDe(preferences, connues) {
  let liste = [];
  try { liste = JSON.parse(preferences?.tableau_de_bord || "[]"); } catch { liste = []; }
  if (!Array.isArray(liste)) liste = [];
  const vue = [...new Set(liste.filter((x) => typeof x === "string" && connues(x)))];
  return vue.length ? vue : [...VUE_ORIGINE];
}

function outils(vue) {
  return `<button type="button" class="btn" id="tb-ajouter">${icone("plus")}Ajouter une carte</button>
    <button type="button" class="btn btn-ghost" id="tb-origine">Revenir à la vue d'origine</button>
    <button type="button" class="btn btn-primary" id="tb-terminer">${icone("check")}Terminer</button>
    <span class="tb-compte">${vue.length} carte${vue.length > 1 ? "s" : ""}</span>`;
}

function barreCarte(id, i, n) {
  const c = carte(id);
  const bouton = (action, texte, libelle) => `<button type="button" class="btn btn-ghost" data-action="${action}" data-id="${id}"
    aria-label="${libelle} « ${echapper(c.titre)} »">${texte}</button>`;
  return `<div class="carte-outils">
    ${i > 0 ? bouton("monter", "↑ Monter", "Monter") : ""}
    ${i < n - 1 ? bouton("descendre", "↓ Descendre", "Descendre") : ""}
    ${bouton("retirer", `${icone("trash")}Retirer`, "Retirer")}</div>`;
}

async function catalogue(dialogue, vue, ajouter) {
  const { cartes } = await api.get("/api/tableau-de-bord/cartes");
  const pages = [...new Set(cartes.map((c) => c.page))];
  dialogue.innerHTML = `<div class="tb-catalogue"><h2>Ajouter une carte</h2>
      <p class="st-intro">Une carte ajoutée va en bas du Tableau de bord ; elle reste aussi dans sa page.</p>
      ${pages.map((page) => `<section><h3>${echapper(TITRES_PAGES[page] || page)}</h3><div class="tb-catalogue-liste">${cartes
    .filter((c) => c.page === page && carte(c.id)).map((c) => {
      const present = vue.includes(c.id);
      return `<button type="button" class="btn" data-ajouter="${c.id}"${present ? " disabled" : ""}>${echapper(carte(c.id).titre)}${
        present ? "<small>déjà sur le Tableau de bord</small>" : ""}</button>`;
    }).join("")}</div></section>`).join("")}
      <div class="inline-actions"><button type="button" class="btn btn-ghost" data-action="fermer">Fermer</button></div></div>`;
  dialogue.querySelector("[data-action=fermer]").addEventListener("click", () => dialogue.close());
  dialogue.querySelectorAll("[data-ajouter]").forEach((b) => b.addEventListener("click", async () => {
    dialogue.close();
    await ajouter(b.dataset.ajouter);
  }));
  dialogue.showModal();
}

export async function afficher(conteneur, parametres) {
  const annee = parametres.annee;
  const vue = vueDe(parametres.moi.preferences, (id) => Boolean(carte(id)));
  conteneur.innerHTML = `<div class="tb-page${edition ? " tb-edition" : ""}"><div class="head"><div><h1>Tableau de bord</h1>
      <div class="head-sub" id="tb-sous-titre">L'année ${annee} en vision budget.</div></div>
      <div class="head-tools tb-outils">${edition ? outils(vue)
    : `<button type="button" class="btn" id="tb-modifier">${icone("pencil")}Modifier la vue</button>`}</div></div>
    <div class="carte-grille" id="tb-cartes"></div>
    <dialog class="ma-dialogue" id="tb-catalogue" aria-label="Ajouter une carte"></dialog></div>`;
  const racine = conteneur.querySelector(".tb-page");
  const grille = racine.querySelector("#tb-cartes");
  const redessiner = () => afficher(conteneur, parametres);

  async function enregistrer(nouvelle) {
    try {
      const valeur = nouvelle === null ? null : JSON.stringify(nouvelle);
      await api.post("/api/preferences", { cle: "tableau_de_bord", valeur });
      const preferences = { ...(parametres.moi.preferences || {}) };
      if (valeur === null) delete preferences.tableau_de_bord; else preferences.tableau_de_bord = valeur;
      parametres.moi.preferences = preferences;
      parametres.app.rafraichirMoi().catch(() => {});   // le reste de l'application relira la vue à jour
      await redessiner();
    } catch (err) { api.toast(err.message, "erreur"); }
  }

  racine.querySelector(".tb-outils").addEventListener("click", async (ev) => {
    const bouton = ev.target.closest("button");
    if (!bouton) return;
    if (bouton.id === "tb-modifier") { edition = true; await redessiner(); }
    else if (bouton.id === "tb-terminer") { edition = false; await redessiner(); }
    else if (bouton.id === "tb-ajouter") {
      await catalogue(racine.querySelector("#tb-catalogue"), vue, (id) => enregistrer([...vue, id]));
    } else if (bouton.id === "tb-origine" && confirm("Revenir à la vue d'origine ? Les cartes ajoutées sont retirées du Tableau de bord (pas de leur page).")) {
      await enregistrer(null);
    }
  });

  const ctx = contexte({ annee, page: "tableau-de-bord", recharger: redessiner });
  await afficherCartes(grille, vue, ctx);
  if (edition) {
    vue.forEach((id, i) => grille.querySelector(`[data-carte="${id}"]`)?.insertAdjacentHTML("afterbegin", barreCarte(id, i, vue.length)));
    grille.addEventListener("click", async (ev) => {
      const b = ev.target.closest(".carte-outils [data-action]");
      if (!b) return;
      const i = vue.indexOf(b.dataset.id);
      const nouvelle = [...vue];
      if (b.dataset.action === "retirer") nouvelle.splice(i, 1);
      else {
        const j = b.dataset.action === "monter" ? i - 1 : i + 1;
        [nouvelle[i], nouvelle[j]] = [nouvelle[j], nouvelle[i]];
      }
      await enregistrer(nouvelle);
    });
  }
  const d = await ctx.charger(`/api/tableau-de-bord?annee=${annee}`).catch(() => null);
  if (d?.compte) racine.querySelector("#tb-sous-titre").innerHTML = `L'année ${annee} en vision budget ; le solde du compte suit <b>${echapper(d.compte)}</b>.`;
}

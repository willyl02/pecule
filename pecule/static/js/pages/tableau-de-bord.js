// Tableau de bord : la vue de la personne, composée de cartes (spec lot 7 § 6.2) ; sans vue enregistrée, la vue
// d'origine. Les cartes des autres pages y sont des copies, dessinées par le même code que dans leur page.
import { echapper } from "../format.js";
import { afficherCartes, carte, contexte } from "../cartes/index.js";
import "../cartes/tableau-de-bord.js";

export const VUE_ORIGINE = ["reste-a-vivre", "indicateurs", "douze-mois", "rapprochement", "flux-compte", "excedent",
  "socle-charges", "projection"];

/** La vue enregistrée (même règle que pecule/vues.py : cartes inconnues ignorées, vide → vue d'origine). */
export function vueDe(preferences, connues) {
  let liste = [];
  try { liste = JSON.parse(preferences?.tableau_de_bord || "[]"); } catch { liste = []; }
  if (!Array.isArray(liste)) liste = [];
  const vue = [...new Set(liste.filter((x) => typeof x === "string" && connues(x)))];
  return vue.length ? vue : [...VUE_ORIGINE];
}

export async function afficher(conteneur, parametres) {
  const annee = parametres.annee;
  conteneur.innerHTML = `<div class="tb-page"><div class="head"><div><h1>Tableau de bord</h1>
      <div class="head-sub" id="tb-sous-titre">L'année ${annee} en vision budget.</div></div></div>
    <div class="carte-grille" id="tb-cartes"></div></div>`;
  const ctx = contexte({ annee, page: "tableau-de-bord", recharger: () => afficher(conteneur, parametres) });
  await afficherCartes(conteneur.querySelector("#tb-cartes"), vueDe(parametres.moi.preferences, carte), ctx);
  const d = await ctx.charger(`/api/tableau-de-bord?annee=${annee}`);
  if (d.compte) conteneur.querySelector("#tb-sous-titre").innerHTML = `L'année ${annee} en vision budget ; le solde du compte suit <b>${echapper(d.compte)}</b>.`;
}

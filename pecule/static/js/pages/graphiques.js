// Graphiques : les six vues du classeur (docs/reference/analyse.md § 4) et deux vues d'un mois, dessinées par leurs cartes
// (pecule/static/js/cartes/graphiques.js), les mêmes que celles copiées sur le Tableau de bord.
import { contexte } from "../cartes/index.js";
import { afficherZone, outilsVue } from "../cartes/vue.js";
import "../cartes/graphiques.js";

export async function afficher(conteneur, parametres) {
  const annee = parametres.annee;
  conteneur.innerHTML = `<div class="gr-page">
    <div class="head"><div><h1>Graphiques</h1>
      <div class="head-sub">L'année ${annee} en huit vues (vision budget). Survole un graphique pour lire ses montants.</div></div></div>
    <div class="carte-grille" id="gr-cartes"></div></div>`;
  outilsVue(conteneur, "graphiques", () => afficher(conteneur, parametres));
  await afficherZone(conteneur.querySelector("#gr-cartes"), "graphiques", contexte({ annee, page: "graphiques" }));
}

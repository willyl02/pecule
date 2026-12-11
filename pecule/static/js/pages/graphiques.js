// Graphiques : les six vues du classeur (docs/reference/analyse.md § 4), dessinées par leurs cartes
// (pecule/static/js/cartes/graphiques.js), les mêmes que celles copiées sur le Tableau de bord.
import { afficherCartes, cartesDe, contexte } from "../cartes/index.js";
import "../cartes/graphiques.js";

const ORDRE = ["rythme", "revenus-au-solde", "postes-lourds", "socle-categorie", "fixe-variable", "depenses-identifiees"];

export async function afficher(conteneur, parametres) {
  const annee = parametres.annee;
  conteneur.innerHTML = `<div class="gr-page">
    <div class="head"><div><h1>Graphiques</h1>
      <div class="head-sub">L'année ${annee} en six vues (vision budget). Survole un graphique pour lire ses montants.</div></div></div>
    <div class="carte-grille" id="gr-cartes"></div></div>`;
  const ids = ORDRE.filter((id) => cartesDe("graphiques").some((c) => c.id === id));
  await afficherCartes(conteneur.querySelector("#gr-cartes"), ids, contexte({ annee, page: "graphiques" }));
}

// Patrimoine : ce que le foyer a, moins ce qu'il doit, et où ça mène. Deux cartes (cartes/patrimoine.js et
// cartes/projection-patrimoine.js), les mêmes que celles copiées sur le Tableau de bord.
import { contexte } from "../cartes/index.js";
import { afficherZone, outilsVue } from "../cartes/vue.js";

export async function afficher(conteneur, parametres) {
  const redessiner = () => afficher(conteneur, parametres);
  conteneur.innerHTML = `<div class="pa-page">
    <div class="head"><div><h1>Patrimoine</h1>
      <div class="head-sub">Ce que le foyer possède, moins ce qu'il doit, mois après mois ; et où ça mène dans les années qui viennent.
        Les livrets se tiennent dans <a href="#/epargne">Épargne</a>, les crédits dans <a href="#/credits">Crédits</a>.</div></div></div>
    <div class="carte-grille" id="pa-cartes"></div></div>`;
  outilsVue(conteneur, "patrimoine", redessiner);
  await afficherZone(conteneur.querySelector("#pa-cartes"), "patrimoine",
    contexte({ annee: parametres.annee, page: "patrimoine", query: parametres.query, recharger: redessiner }));
}

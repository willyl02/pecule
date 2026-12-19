// Tendances : Pareto des sous-catégories, moyenne mobile sur trois mois et règle 50/30/20
// (docs/reference/analyse.md § 2). Vision budget, année choisie. Les trois sections sont des cartes
// (pecule/static/js/cartes/tendances.js), les mêmes que celles copiées sur le Tableau de bord.
import { euros } from "../format.js";
import { contexte } from "../cartes/index.js";
import { afficherZone, outilsVue } from "../cartes/vue.js";
import { donneesTendances } from "../cartes/tendances.js";

export async function afficher(conteneur, parametres) {
  const annee = parametres.annee;
  const ctx = contexte({ annee, page: "tendances" });
  const { pareto, moyenne_mobile: mm } = await donneesTendances(ctx);
  const nbAlertes = mm.mois.filter((m) => m.alerte).length;
  conteneur.innerHTML = `<div class="td-page">
    <div class="head"><div><h1>Tendances</h1>
      <div class="head-sub">Ce qui pèse, ce qui dérape et comment se répartissent les dépenses de ${annee} (vision budget).</div></div></div>
    <div class="tb-tuiles td-tuiles">
      <div class="tb-tuile" id="td-tuile-pareto"><span class="tb-titre">Concentration</span>
        <b class="tb-valeur">${pareto.zone_a} poste${pareto.zone_a > 1 ? "s" : ""} font 80 % des dépenses</b>
        <small>sur ${pareto.postes_positifs} sous-catégorie${pareto.postes_positifs > 1 ? "s" : ""} chiffrée${pareto.postes_positifs > 1 ? "s" : ""}</small></div>
      <div class="tb-tuile"><span class="tb-titre">Dépenses moyennes / mois</span>
        <b class="tb-valeur montant">${euros(mm.moyenne_depenses)}</b><small>sur les mois qui ont des dépenses</small></div>
      <div class="tb-tuile"><span class="tb-titre">Mois au-dessus de la moyenne</span>
        <b class="tb-valeur">${nbAlertes}</b><small>de plus de 15 %</small></div>
    </div>
    <div class="carte-grille" id="td-cartes"></div></div>`;
  outilsVue(conteneur, "tendances", () => afficher(conteneur, parametres));
  await afficherZone(conteneur.querySelector("#td-cartes"), "tendances", ctx);
}

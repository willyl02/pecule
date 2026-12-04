// Une page d'un lot pas encore livré : ce qu'elle montrera, et quand elle arrive.
import { echapper } from "../format.js";
import { icone } from "../icones.js";

const CE_QU_ELLE_MONTRERA = {
  "tableau-de-bord": "Les indicateurs de l'année, le tableau mois par mois, le rapprochement bancaire et la projection du mois en cours.",
  prevision: "L'année mois par mois : le réel des mois passés, la simulation des mois à venir, et la marge de fin d'année.",
  "cartes-paypal": "Les achats carte à débit différé et les opérations PayPal, rapprochées des lignes de la banque.",
  charges: "Le socle des dépenses qui reviennent, leur coût annuel et la détection des doublons.",
  revenus: "Les revenus qui reviennent chaque mois ou chaque année.",
  echelonnes: "Les paiements en plusieurs fois : ce qui est payé, ce qui reste, la prochaine échéance.",
  analyse: "Les dépenses et revenus par catégorie et sous-catégorie, mois par mois.",
  tendances: "Ce qui pèse le plus (Pareto), les moyennes mobiles et la répartition 50/30/20.",
  explorateur: "Filtrer le journal par catégorie, compte, période et texte, avec les totaux.",
  budget: "Le flux du budget : d'où vient l'argent et où il va.",
  graphiques: "Les graphiques de l'année et la santé du compte.",
  eau: "Les factures d'eau, la consommation et la projection des prochaines.",
  electricite: "Les factures d'électricité, la consommation et la projection des prochaines.",
  fiscalite: "Taxe foncière, fiscalité locale du logement et impôt sur le revenu, année par année.",
  epargne: "Les livrets du foyer, les versements de l'année et les intérêts projetés.",
  surveillance: "Les prélèvements attendus et pas encore passés, les montants qui changent et les libellés jamais vus.",
};

export function afficher(conteneur, { page }) {
  conteneur.innerHTML = `<div class="a-venir">
    <span class="pastille">${icone(page.icone)}</span>
    <h1>${echapper(page.titre)}</h1>
    <p><b>Cette vue arrive avec le lot ${page.lot}.</b></p>
    <p>${echapper(CE_QU_ELLE_MONTRERA[page.id] || "")}</p>
    <p class="inline-actions" style="justify-content:center;margin-top:18px"><a class="btn" href="#/journal">${icone("list")}Ouvrir le journal</a></p>
  </div>`;
}

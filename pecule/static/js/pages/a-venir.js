// Une page du menu marquée « bientôt » : ce qu'elle montrera (pecule/web/navigation.py dit lesquelles).
import { echapper } from "../format.js";
import { icone } from "../icones.js";

const CE_QU_ELLE_MONTRERA = {
  "fiches-de-paie": `Ton brut, ton net, l'impôt prélevé et les primes, mois par mois, d'après les fiches de paie en PDF que tu
    déposeras. Pécule gardera les chiffres, jamais les fichiers.`,
};

export function afficher(conteneur, { page }) {
  conteneur.innerHTML = `<div class="a-venir">
    <span class="pastille">${icone(page.icone)}</span>
    <h1>${echapper(page.titre)}</h1>
    <p><b>Cette page arrive bientôt.</b></p>
    <p>${CE_QU_ELLE_MONTRERA[page.id] || ""}</p>
    <p class="inline-actions" style="justify-content:center;margin-top:18px"><a class="btn" href="#/revenus">${icone("income")}Voir les revenus</a></p>
  </div>`;
}

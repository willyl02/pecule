// Une page du menu marquée « bientôt » (pecule/web/navigation.py dit lesquelles ; aucune en ce moment).
import { echapper } from "../format.js";
import { icone } from "../icones.js";

export function afficher(conteneur, { page }) {
  conteneur.innerHTML = `<div class="a-venir">
    <span class="pastille">${icone(page.icone)}</span>
    <h1>${echapper(page.titre)}</h1>
    <p><b>Cette page arrive bientôt.</b></p>
    <p class="inline-actions" style="justify-content:center;margin-top:18px"><a class="btn" href="#/tableau-de-bord">${icone("gauge")}Tableau de bord</a></p>
  </div>`;
}

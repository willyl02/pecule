// La carte « Solde cumulé et marge de manœuvre » de la Prévision (docs/reference/prevision.md), aussi copiable sur le
// Tableau de bord (spec lot 7 § 6.1).
import { MOIS } from "../format.js";
import * as G from "../graphiques.js";
import { icone } from "../icones.js";
import { enregistrer } from "./index.js";

const MOIS_COURTS = ["janv.", "févr.", "mars", "avr.", "mai", "juin", "juil.", "août", "sept.", "oct.", "nov.", "déc."];
const lire = (texte) => `<details class="tb-lire"><summary>${icone("info")}Comment lire</summary>${texte}</details>`;

function graphique(el, d) {
  const p = G.palette();
  const t = d.totaux;
  G.monter(el, {
    ...G.base(p),
    xAxis: G.axeCategories(p, MOIS_COURTS),
    yAxis: G.axeEuros(p),
    tooltip: G.bulleEuros(p, { titre: (c) => MOIS[MOIS_COURTS.indexOf(c)] || c }),
    series: [G.courbe(p.accent, t.solde_cumule, { nom: "Solde cumulé", aire: true }),
      G.courbe(p.ink2, t.marge, { nom: "Marge de manœuvre", pointille: true }),
      { ...G.courbe(p.bad, t.decouvert, { nom: "Découvert autorisé", pointille: true }), lineStyle: { width: 1, color: p.bad, type: [3, 4] } },
      ...(d.et_si?.prevision ? [G.courbe(p.series[2], d.et_si.prevision.solde_cumule, { nom: "Et si : solde cumulé", pointille: true })] : [])],
  });
}

enregistrer({
  id: "solde-cumule", titre: "Solde cumulé et marge de manœuvre", page: "prevision", classe: "pv-graphique-carte",
  async afficher(corps, ctx) {
    const d = await ctx.charger(`/api/prevision?annee=${ctx.annee}`);
    corps.innerHTML = `<div class="tb-graphique" id="pv-g" role="img" aria-label="Solde cumulé, marge de manœuvre et découvert, mois par mois"></div>
      ${lire(`<p>La courbe pleine suit le solde du compte en fin de mois, réel puis simulé ; la courbe en pointillés,
        la marge de manœuvre. Tant qu'elle reste au-dessus de la ligne rouge du découvert, le mois passe. Avec des
        hypothèses « Et si… » cochées, une courbe de plus montre le solde cumulé qu'elles donneraient.</p>`)}`;
    graphique(corps.querySelector("#pv-g"), d);
  },
});

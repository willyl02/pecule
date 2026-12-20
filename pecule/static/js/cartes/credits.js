// La carte « Crédits » (0.11.0), en tête de la page Crédits et copiable sur le Tableau de bord : ce qui reste dû en
// tout, les mensualités du mois, les intérêts encore à payer, le mois où le dernier crédit se termine, et la
// projection du restant dû de tous les crédits ensemble, mois par mois.
import * as G from "../graphiques.js";
import { echapper, euros } from "../format.js";
import { icone } from "../icones.js";
import { enregistrer } from "./index.js";

/** « 2027-01 » → « janv. 2027 » ; long : « janvier 2027 ». */
export function nomMois(m, { long = false } = {}) {
  if (!m) return "";
  const d = new Date(Number(m.slice(0, 4)), Number(m.slice(5, 7)) - 1, 1);
  return d.toLocaleDateString("fr-FR", { month: long ? "long" : "short", year: "numeric" });
}

/** Les séries du graphique d'ensemble : les quatre plus gros restants, le reste réuni en « Autres crédits ». */
function regrouper(series) {
  const triees = [...series].sort((a, b) => b.valeurs[0] - a.valeurs[0]);
  if (triees.length <= 5) return triees;
  const autres = triees.slice(4);
  return [...triees.slice(0, 4), { nom: `Autres crédits (${autres.length})`,
    valeurs: autres[0].valeurs.map((_, i) => autres.reduce((s, x) => s + x.valeurs[i], 0)) }];
}

export function graphiqueEnsemble(el, projection) {
  const p = G.palette();
  const series = regrouper(projection.series);
  G.monter(el, {
    ...G.base(p),
    tooltip: G.bulleEuros(p, { titre: (m) => `Restant dû fin ${nomMois(m, { long: true })}` }),
    xAxis: G.axeCategories(p, projection.mois, { libelles: (m) => nomMois(m) }),
    yAxis: G.axeEuros(p, { min: 0 }),
    series: series.map((s, i) => ({ ...G.courbe(p.series[i % p.series.length], s.valeurs, { nom: s.nom }),
      stack: "restant", areaStyle: { color: p.series[i % p.series.length], opacity: 0.22 } })),
  });
}

function tuiles(t) {
  const tuile = (titre, valeur, note, id) => `<div class="tb-tuile" id="${id}"><span class="tb-titre">${titre}</span>
    <b class="tb-valeur">${valeur}</b>${note ? `<small>${note}</small>` : ""}</div>`;
  return `<div class="tb-tuiles" id="cr-tuiles">
    ${tuile("Restant dû", `<span class="montant">${euros(t.restant)}</span>`, `${t.en_cours} crédit${t.en_cours > 1 ? "s" : ""} en cours, estimé aujourd'hui`, "cr-t-restant")}
    ${tuile("Mensualités", `<span class="montant">${euros(t.mensualites)}</span>`, "par mois", "cr-t-mensualites")}
    ${tuile("Intérêts restants", `<span class="montant">${euros(t.interets_restants)}</span>`, "d'ici la dernière échéance", "cr-t-interets")}
    ${tuile("Libre de crédits", t.fin ? echapper(nomMois(t.fin, { long: true })) : "–", t.fin ? "à ce rythme, sans nouvel emprunt" : "", "cr-t-fin")}
    ${t.plafonds ? tuile("Disponible", `<span class="montant">${euros(t.disponible)}</span>`, `sur <span class="montant">${euros(t.plafonds)}</span> de crédits renouvelables`, "cr-t-disponible") : ""}
  </div>`;
}

export function syntheseCredits(d) {
  const lire = `<details class="tb-lire"><summary>${icone("info")}Comment lire</summary>
    <p>Le restant dû de chaque crédit est celui donné par la banque à une date, diminué des échéances passées depuis
    (calculées avec le taux et la mensualité). La courbe empile ce qui reste dû sur tous les crédits, fin de mois par
    fin de mois, jusqu'à la dernière échéance. Un crédit renouvelable sans mensualité fixe compte par ses achats en
    plusieurs fois.</p></details>`;
  if (!d.totaux.nombre) {
    return `${lire}<p class="tb-vide" id="cr-graphique-vide">Aucun crédit : ajoute-les dans <a href="#/credits">Crédits</a>.</p>`;
  }
  return `${lire}${tuiles(d.totaux)}
    ${d.projection.series.length ? `<div class="cr-ensemble" id="cr-ensemble" role="img" aria-label="Restant dû de tous les crédits, mois par mois"></div>`
    : '<p class="tb-vide">Tous les crédits sont remboursés.</p>'}`;
}

enregistrer({
  id: "credits", titre: "Mes crédits", page: "credits",
  async afficher(corps, ctx) {
    const d = await ctx.charger("/api/credits");
    corps.innerHTML = syntheseCredits(d);
    const el = corps.querySelector("#cr-ensemble");
    if (el) graphiqueEnsemble(el, d.projection);
  },
});

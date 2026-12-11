// La carte « Schéma des flux » de Budget (docs/reference/budget-flux.md), aussi copiable sur le Tableau de bord
// (spec lot 7 § 6.1). Vision budget, année choisie.
import { echapper, euros } from "../format.js";
import * as G from "../graphiques.js";
import { icone } from "../icones.js";
import { enregistrer } from "./index.js";

export const NOMS = { incompressible: "Socle incompressible", pilotable: "Dépenses pilotables", epargne: "Épargne",
  mixte: "Mixte (le récurrent en socle, le reste pilotable)" };

export const donneesBudget = (ctx) => ctx.charger(`/api/budget?${new URLSearchParams({ annee: ctx.annee })}`);

function lire(texte) {
  return `<details class="tb-lire"><summary>${icone("info")}Comment lire</summary>${texte}</details>`;
}

export /** Les couleurs des blocs : toujours les mêmes, quel que soit leur poids. */
function couleursBlocs(p) {
  return { incompressible: p.series[1], pilotable: p.series[3], epargne: p.series[2], non_affecte: p.series[0] };
}

function schema(el, sankey, p) {
  const noms = Object.fromEntries(sankey.noeuds.map((n) => [n.id, n.nom]));
  const blocs = couleursBlocs(p);
  const couleur = (n) => {
    if (n.id.startsWith("bloc:")) return blocs[n.id.slice(5)];
    if (n.id === "src:tresorerie") return p.sortie;
    if (n.colonne === 0) return p.entree;
    return p.muted;
  };
  const categories = sankey.noeuds.filter((n) => n.colonne === 3).length;
  const sources = sankey.noeuds.filter((n) => n.colonne === 0).length;
  el.style.height = `${Math.max(380, Math.max(categories, sources) * 30 + 40)}px`;
  G.monter(el, {
    ...G.base(p), legend: { show: false },
    tooltip: { ...G.bulleEuros(p), trigger: "item", axisPointer: undefined, formatter: (x) => {
      if (x.dataType === "edge") {
        return `<div style="font-size:12.5px;opacity:.75;margin-bottom:4px">${echapper(noms[x.data.source])} → ${echapper(noms[x.data.target])}</div>
          <b style="font-weight:600">${echapper(euros(x.data.value))}</b>`;
      }
      return `<div style="font-size:12.5px;opacity:.75;margin-bottom:4px">${echapper(noms[x.name])}</div>
        <b style="font-weight:600">${echapper(euros(x.value))}</b>`;
    } },
    series: [{
      type: "sankey", left: 6, right: 150, top: 8, bottom: 8, nodeWidth: 12, nodeGap: 14, nodeAlign: "justify",
      layoutIterations: 0, draggable: false, emphasis: { focus: "adjacency" },
      data: sankey.noeuds.map((n) => ({ name: n.id, depth: n.colonne, itemStyle: { color: couleur(n), borderWidth: 0 } })),
      // ce qui part du total des entrées prend la couleur de son bloc ; le reste, celle de sa source
      links: sankey.liens.map((l) => ({ source: l.source, target: l.cible, value: l.valeur,
        lineStyle: l.source === "entrees" ? { color: blocs[l.cible.slice(5)] } : undefined })),
      lineStyle: { color: "source", opacity: 0.28, curveness: 0.5 },
      label: { color: p.ink2, fontSize: 12, fontFamily: p.police, formatter: (x) => noms[x.name] },
      levels: [0, 1, 2].map((depth) => ({ depth, label: { position: "right" } })),
    }],
  });
}

enregistrer({
  id: "schema-flux", titre: "Schéma des flux", page: "budget",
  async afficher(corps, ctx) {
    const f = await donneesBudget(ctx);
    const p = G.palette();
    const blocs = couleursBlocs(p);
    const legende = ["incompressible", "pilotable", "epargne", "non_affecte"].map((b) => `<li><span class="lg-pastille" style="background:${blocs[b]}"></span>${
      b === "non_affecte" ? "Non affecté" : NOMS[b]}</li>`).join("");
    corps.innerHTML = `${lire(`<p>À gauche, les revenus de l'année par catégorie, et la trésorerie prise sur le compte si l'année est en
        déficit. Au centre, le total des entrées se partage entre les trois blocs (et le « non affecté » d'une année en
        excédent). À droite, chaque bloc se répartit entre les catégories. L'épaisseur d'un trait est son montant ;
        survole-le pour le lire.</p>`)}
      <ul class="lg-legende">${legende}</ul>
      <div class="cp-defile"><div class="bu-sankey" id="bu-sankey"></div></div>`;
    if (f.sankey.liens.length) schema(corps.querySelector("#bu-sankey"), f.sankey, p);
    else corps.querySelector("#bu-sankey").outerHTML = `<p class="tb-vide">Aucun mouvement en ${ctx.annee}.</p>`;
  },
});

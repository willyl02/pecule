// Budget : d'où vient l'argent de l'année et où il va (docs/reference/budget-flux.md). Vision budget, année
// choisie. Chaque catégorie de dépense se range dans un bloc ; on peut forcer ce bloc ligne par ligne.
import * as api from "../api.js";
import { echapper, euros } from "../format.js";
import * as G from "../graphiques.js";
import { icone } from "../icones.js";

const POURCENT = new Intl.NumberFormat("fr-FR", { style: "percent", minimumFractionDigits: 1, maximumFractionDigits: 1 });
const pourcent = (x) => (x === null || x === undefined ? "–" : POURCENT.format(x).replace(/\s/g, " "));
const NOMS = { incompressible: "Socle incompressible", pilotable: "Dépenses pilotables", epargne: "Épargne",
  mixte: "Mixte (le récurrent en socle, le reste pilotable)" };
const montant = (v) => (v ? `<span class="montant">${euros(v)}</span>` : '<span class="an-zero">–</span>');

function lire(texte) {
  return `<details class="tb-lire"><summary>${icone("info")}Comment lire</summary>${texte}</details>`;
}

/** Les couleurs des blocs : toujours les mêmes, quel que soit leur poids. */
function couleursBlocs(p) {
  return { incompressible: p.series[1], pilotable: p.series[3], epargne: p.series[2], non_affecte: p.series[0] };
}

function tuiles(s) {
  const t = (cle, titre, valeur, note, classe = "") => `<div class="tb-tuile" data-indicateur="${cle}">
      <span class="tb-titre">${titre}</span>
      <b class="tb-valeur montant ${classe}" data-valeur="${valeur}">${euros(valeur, cle === "solde" ? { signe: true } : {})}</b>
      ${note ? `<small>${note}</small>` : ""}</div>`;
  const equilibre = s.solde < 0
    ? t("tresorerie_mobilisee", "Trésorerie mobilisée", s.tresorerie_mobilisee, "prise sur le compte pour couvrir le déficit")
    : t("non_affecte", "Non affecté", s.non_affecte, "l'excédent de l'année, encore libre");
  return `<div class="tb-tuiles" id="bu-tuiles">
      ${t("revenus", "Revenus", s.revenus, "", "revenu")}
      ${t("depenses", "Dépenses", s.depenses, "")}
      ${t("solde", "Solde", s.solde, "", s.solde > 0 ? "tb-plus" : s.solde < 0 ? "tb-moins" : "")}
      ${equilibre}
      ${t("incompressible", "Socle incompressible", s.incompressible, `${pourcent(s.parts.incompressible)} des dépenses`)}
      ${t("pilotable", "Dépenses pilotables", s.pilotable, `${pourcent(s.parts.pilotable)} des dépenses`)}
      ${t("epargne", "Épargne", s.epargne, `${pourcent(s.parts.epargne)} des dépenses`)}
    </div>`;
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

function choixDuBloc(l, nature) {
  const automatique = nature === "Épargne" ? "Automatique (épargne)" : "Automatique (mixte)";
  const options = [["", automatique], ...["incompressible", "pilotable", "epargne", "mixte"].map((b) => [b, NOMS[b]])];
  return `<select data-categorie="${echapper(l.categorie)}" aria-label="${echapper(`Bloc de ${l.categorie}`)}">${options.map(([v, libelle]) =>
    `<option value="${v}" ${(l.bloc_force || "") === v ? "selected" : ""}>${echapper(libelle)}</option>`).join("")}</select>`;
}

function tableau(f, natures) {
  const lignes = f.categories.filter((l) => l.type !== "Revenu" || l.depense > 0);
  const corps = lignes.map((l) => `<tr class="${l.depense ? "" : "bu-vide"}">
      <th scope="row">${echapper(l.categorie)}</th>
      <td class="num">${montant(l.depense)}</td>
      <td class="num">${montant(l.recurrent)}</td>
      <td class="bu-choix">${choixDuBloc(l, natures[l.categorie])}</td>
      <td class="num">${montant(l.incompressible)}</td>
      <td class="num">${montant(l.pilotable)}</td>
      <td class="num">${montant(l.epargne)}</td>
    </tr>`).join("");
  const s = f.synthese;
  const horsListe = s.hors_liste_depense ? `<tr class="bu-hors-liste"><th scope="row">Hors liste</th>
      <td class="num">${montant(s.hors_liste_depense)}</td><td></td><td class="bu-note">toujours pilotable</td>
      <td class="num">${montant(0)}</td><td class="num">${montant(s.hors_liste_depense)}</td><td class="num">${montant(0)}</td></tr>` : "";
  return `<div class="cp-defile"><table class="table bu-table" id="bu-table">
      <thead><tr><th scope="col">Catégorie</th><th scope="col" class="num">Dépense</th><th scope="col" class="num">Récurrent</th>
        <th scope="col">Bloc</th><th scope="col" class="num">Incompressible</th><th scope="col" class="num">Pilotable</th>
        <th scope="col" class="num">Épargne</th></tr></thead>
      <tbody>${corps}${horsListe}</tbody>
      <tfoot><tr><th scope="row">Total</th><td class="num">${montant(s.depenses)}</td><td></td><td></td>
        <td class="num">${montant(s.incompressible)}</td><td class="num">${montant(s.pilotable)}</td><td class="num">${montant(s.epargne)}</td></tr></tfoot>
    </table></div>`;
}

export async function afficher(conteneur, parametres) {
  const annee = parametres.annee;
  const [f, categories] = await Promise.all([api.get(`/api/budget?${new URLSearchParams({ annee })}`), api.get("/api/categories")]);
  const natures = Object.fromEntries(categories.map((c) => [c.nom, c.nature]));
  const p = G.palette();
  const blocs = couleursBlocs(p);
  const legende = ["incompressible", "pilotable", "epargne", "non_affecte"].map((b) => `<li><span class="lg-pastille" style="background:${blocs[b]}"></span>${
    b === "non_affecte" ? "Non affecté" : NOMS[b]}</li>`).join("");
  conteneur.innerHTML = `
    <div class="head"><div><h1>Budget</h1>
      <div class="head-sub">D'où vient l'argent de ${annee} et où il va : le socle incompressible, les dépenses pilotables
        et l'épargne (vision budget).</div></div></div>
    ${tuiles(f.synthese)}
    <div class="an-pile">
      <section class="card tb-carte"><h2>Schéma des flux</h2>
        ${lire(`<p>À gauche, les revenus de l'année par catégorie, et la trésorerie prise sur le compte si l'année est en
          déficit. Au centre, le total des entrées se partage entre les trois blocs (et le « non affecté » d'une année en
          excédent). À droite, chaque bloc se répartit entre les catégories. L'épaisseur d'un trait est son montant ;
          survole-le pour le lire.</p>`)}
        <ul class="lg-legende">${legende}</ul>
        <div class="cp-defile"><div class="bu-sankey" id="bu-sankey"></div></div>
      </section>
      <section class="card tb-carte"><h2>Par catégorie</h2>
        ${lire(`<p>En automatique, une catégorie de nature Épargne va en épargne ; les autres sont mixtes : la part couverte
          par leurs charges récurrentes de l'année est incompressible, le reste pilotable. Le choix du bloc force une
          catégorie dans un bloc, pour toutes les années, et s'enregistre aussitôt. « Hors liste » : les dépenses dont la
          catégorie n'est plus dans tes catégories.</p>`)}
        ${tableau(f, natures)}
      </section>
    </div>`;
  if (f.sankey.liens.length) schema(conteneur.querySelector("#bu-sankey"), f.sankey, p);
  else conteneur.querySelector("#bu-sankey").outerHTML = `<p class="tb-vide">Aucun mouvement en ${annee}.</p>`;
  conteneur.querySelectorAll("#bu-table select[data-categorie]").forEach((choix) => choix.addEventListener("change", async () => {
    choix.disabled = true;
    try {
      await api.put("/api/budget/blocs", { categorie: choix.dataset.categorie, bloc: choix.value || null });
    } catch (err) {
      api.toast(err.message, "erreur");
    }
    const defilement = window.scrollY;
    await afficher(conteneur, parametres);
    window.scrollTo(0, defilement);
  }));
}

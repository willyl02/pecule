// Deux tuiles sur un mois : les dépenses additionnées jour après jour, et la frise de tous les mouvements du compte.
import * as api from "../api.js";
import { echapper, euros, MOIS } from "../format.js";
import * as G from "../graphiques.js";
import { icone } from "../icones.js";
import { enregistrer } from "./index.js";
import { decalerMois, navMois } from "./nav-mois.js";

const lire = (texte) => `<details class="tb-lire"><summary>${icone("info")}Comment lire</summary><p>${texte}</p></details>`;
const entiers = (c) => `<span class="montant">${euros(c, { centimes: false })}</span>`;
const jour = (n) => (n === 1 ? "1er" : String(n));
const pastille = (couleur, nom, forme = "") => `<li><span class="lg-pastille${forme ? ` lg-${forme}` : ""}" style="${forme === "pointille" ? "border-color" : "background"}:${couleur}"></span>${nom}</li>`;

/** Une tuile qui va d'un mois à l'autre : `dessiner(corps, donnees)` après chaque lecture de `adresse(mois)`. */
async function deMoisEnMois(corps, ctx, adresse, dessiner) {
  let d = await ctx.charger(adresse(""));
  dessiner(corps, d);
  corps.addEventListener("click", async (ev) => {
    const nav = ev.target.closest("[data-nav]");
    if (!nav) return;
    try {
      const suite = await api.get(adresse(decalerMois(d.mois, Number(nav.dataset.nav))));
      if (!corps.isConnected) return;
      d = suite;
      dessiner(corps, d);
    } catch (err) { api.toast(err.message, "erreur"); }
  });
}

// ------------------------------------------------------------------------------------------------ dépenses cumulées
function phrases(d) {
  const ici = d.vus ? d.ici[d.vus - 1] : 0, finMois = d.vus === d.jours;
  const face = (v, nom) => {
    const e = ici - v;
    return `${e ? `${entiers(Math.abs(e))} de ${e > 0 ? "plus" : "moins"} qu'` : "autant qu'"}${nom}${finMois ? "" : " au même jour"}`;
  };
  const avant = d.avant && d.vus ? face(d.avant[d.vus - 1], `en ${d.nom_avant}`) : "";
  return [d.vus ? `${finMois ? "Sur tout le mois" : `Au ${jour(d.vus)}`} : ${entiers(ici)}${avant ? `, ${avant}` : ""}.` : "Pas encore d'opération ce mois-ci.",
    d.fin_estimee !== null ? `Si la suite ressemble ${d.mois_moyenne > 1 ? `aux ${d.mois_moyenne} mois d'avant` : "au mois d'avant"} : environ ${entiers(d.fin_estimee)} à la fin du mois.` : ""].join(" ");
}

function cumul(corps, d) {
  const p = G.palette();
  const nom = d.nom[0].toUpperCase() + d.nom.slice(1), nomAvant = d.nom_avant[0].toUpperCase() + d.nom_avant.slice(1);
  corps.innerHTML = `<div class="bd-haut">${navMois(d.nom)}</div><p class="co-resume">${phrases(d)}</p>
    ${d.courantes && !d.regle ? `<p class="tb-attention">${icone("info")}<span>Aucune catégorie n'est « à budget variable » : règle-les dans Réglages, Catégories.</span></p>` : ""}
    <ul class="lg-legende">${pastille(p.sortie, echapper(nom))}${d.avant ? pastille(p.muted, echapper(nomAvant)) : ""}${d.moyenne ? pastille(p.ink, `Moyenne des ${d.mois_moyenne} mois d'avant`, "pointille") : ""}</ul>
    <div class="tb-graphique" role="img" aria-label="Dépenses additionnées jour après jour, ${echapper(d.nom)}"></div>
    ${lire(`Chaque jour ajoute ses dépenses aux précédentes : une marche est une grosse dépense, comme le loyer. Sous la courbe du mois d'avant, tu as moins dépensé qu'au même jour.
      Un achat par carte compte à sa date d'achat ; les versements d'épargne n'y sont pas. Le crayon de la tuile permet de ne garder que les dépenses courantes, sans les charges.`)}`;
  const option = {
    ...G.base(p), legend: { show: false }, grid: { left: 6, right: 14, top: 12, bottom: 4, containLabel: true },
    tooltip: G.bulleEuros(p, { titre: (t) => `Le ${jour(Number(t))}` }),
    xAxis: { ...G.axeCategories(p, d.ici.map((_, i) => String(i + 1))), boundaryGap: false }, yAxis: G.axeEuros(p),
    series: [{ ...G.courbe(p.sortie, d.ici, { nom, aire: true }), z: 3 },
      ...(d.avant ? [G.courbe(p.muted, d.avant, { nom: nomAvant })] : []),
      ...(d.moyenne ? [G.courbe(p.ink, d.moyenne, { nom: `Moyenne des ${d.mois_moyenne} mois`, pointille: true })] : [])],
  };
  G.monter(corps.querySelector(".tb-graphique"), option);
}

enregistrer({
  id: "depenses-cumulees", titre: "Les dépenses, jour après jour", page: "graphiques", largeur: "moitie",
  async afficher(corps, ctx) {
    const courantes = ctx.reglages?.quoi === "courantes";
    await deMoisEnMois(corps, ctx, (mois) => `/api/depenses-cumulees?${new URLSearchParams({ ...(mois ? { mois } : {}), courantes })}`, cumul);
  },
});

// ------------------------------------------------------------------------------------------------------ frise du mois
/** Les points d'un même jour sur une même ligne n'en font qu'un : leur total, et leur détail dans la bulle. */
function bulles(d) {
  const par = new Map();
  for (const x of d.points) {
    const cle = `${x.jour}|${x.ligne}|${x.attendu}`;
    const b = par.get(cle) || { jour: x.jour, ligne: x.ligne, attendu: x.attendu, total: 0, liste: [] };
    b.total += x.entree === (x.ligne === "Revenus") ? x.montant : -x.montant;
    b.liste.push(x);
    par.set(cle, b);
  }
  return [...par.values()];
}

function frise(corps, d) {
  if (!d) { corps.innerHTML = '<p class="tb-vide">Choisis le compte suivi dans les réglages pour voir sa frise.</p>'; return; }
  const p = G.palette();
  const couleurs = [p.entree, p.sortie, p.series[2], p.series[3]];
  const points = bulles(d), max = Math.max(...points.map((b) => Math.abs(b.total)), 1);
  const attendus = points.some((b) => b.attendu);
  corps.innerHTML = `<div class="bd-haut">${navMois(d.nom)}</div>
    <ul class="lg-legende">${pastille(p.ink2, "Passé au compte")}${attendus ? `<li><span class="lg-pastille fr-attendu"></span>Attendu</li>` : ""}</ul>
    <div class="fr-graphique" role="img" aria-label="Mouvements du compte en ${echapper(d.nom)}, et son solde"></div>
    ${lire(`Chaque rond est un jour de mouvements du compte suivi, d'autant plus gros que la somme l'est ; vide, c'est ce qui est encore attendu. En dessous, le solde du compte
      en fin de journée, en pointillé pour la suite du mois. Touche un rond pour voir ses opérations.`)}`;
  const jours = d.soldes.map((_, i) => String(i + 1));
  const titre = (t) => `<div style="font-size:12.5px;opacity:.75;margin-bottom:4px">${t}</div>`;
  const dernier = d.soldes.findLastIndex((s) => !s.prevu);
  const axeX = (i, montrer) => ({ ...G.axeCategories(p, jours), gridIndex: i, axisLabel: { show: montrer, color: p.muted, fontSize: 12, hideOverlap: true } });
  const gauche = 76;
  const g = G.monter(corps.querySelector(".fr-graphique"), {
    ...G.base(p), legend: { show: false },
    grid: [{ left: gauche, right: 14, top: 6, height: 150 }, { left: gauche, right: 14, top: 178, bottom: 24 }],
    tooltip: { ...G.bulleEuros(p), trigger: "item", formatter: (x) => {
      if (x.seriesType === "line") return `${titre(`Le ${jour(x.dataIndex + 1)}, en fin de journée`)}<b>${echapper(euros(x.value))}</b>`;
      const b = x.data.bulle;
      return `${titre(`Le ${jour(b.jour)} ${MOIS[Number(d.mois.slice(5)) - 1]} · ${b.ligne}${b.attendu ? ", attendu" : ""}`)}${b.liste.slice(0, 8).map((o) =>
        `<div style="display:flex;gap:14px;justify-content:space-between"><span style="max-width:240px;overflow:hidden;text-overflow:ellipsis">${echapper(o.libelle)}</span><b style="font-weight:600">${echapper(euros(o.entree ? o.montant : -o.montant, { signe: true }))}</b></div>`).join("")}${
        b.liste.length > 8 ? `<div>et ${b.liste.length - 8} autres</div>` : ""}`;
    } },
    xAxis: [axeX(0, false), axeX(1, true)],
    yAxis: [{ ...G.axeCategories(p, d.lignes), gridIndex: 0, inverse: true, axisLine: { show: false }, splitLine: { show: true, lineStyle: { color: p.hair } }, axisLabel: { color: p.ink2, fontSize: 12.5 } },
      { ...G.axeEuros(p), gridIndex: 1, splitNumber: 2, scale: true }],
    series: [{ type: "scatter", xAxisIndex: 0, yAxisIndex: 0, emphasis: { scale: 1.15 },
      data: points.map((b) => { const c = couleurs[d.lignes.indexOf(b.ligne)];
        return { value: [b.jour - 1, b.ligne], bulle: b, symbolSize: 8 + 22 * Math.sqrt(Math.abs(b.total) / max),
          itemStyle: b.attendu ? { color: p.surface, borderColor: c, borderWidth: 2 } : { color: c, borderColor: p.surface, borderWidth: 1.5, opacity: 0.9 } }; }) },
    { ...G.courbe(p.ink, d.soldes.map((s) => (s.prevu ? null : s.solde)), { nom: "Solde", marches: true }), xAxisIndex: 1, yAxisIndex: 1, symbol: "circle", symbolSize: 5, showSymbol: false },
    { ...G.courbe(p.accent, d.soldes.map((s, i) => (s.prevu || i === dernier ? s.solde : null)), { nom: "Solde prévu", pointille: true, marches: true }), xAxisIndex: 1, yAxisIndex: 1, symbol: "circle", symbolSize: 5, showSymbol: false }],
  });
  g.on("click", (x) => {
    const b = x.data?.bulle;
    if (!b || b.attendu) return;
    const le = `${d.mois}-${String(b.jour).padStart(2, "0")}`;
    location.hash = `#/journal?${new URLSearchParams({ annee: "toutes", du: le, au: le, compte: d.compte })}`;
  });
}

enregistrer({
  id: "frise-mois", titre: "La frise du mois", page: "graphiques",
  async afficher(corps, ctx) {
    await deMoisEnMois(corps, ctx, (mois) => `/api/frise${mois ? `?mois=${mois}` : ""}`, frise);
  },
});

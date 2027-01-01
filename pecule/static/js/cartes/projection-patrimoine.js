// La carte « Où va le patrimoine » de la page Patrimoine : les années qui viennent en trois scénarios, à partir de ce que le foyer
// met vraiment de côté (pecule/patrimoine.py, `projeter`). Les réglages sont ceux de la personne.
import * as api from "../api.js";
import { euros, pourChamp, versCentimes } from "../format.js";
import * as G from "../graphiques.js";
import { icone } from "../icones.js";
import { enregistrer } from "./index.js";
import { nomMois } from "./nav-mois.js";

const SCENARIOS = [["prudent", "Prudent"], ["milieu", "Comme maintenant"], ["haut", "En mettant plus"]];
const HORIZONS = [1, 3, 5, 10, 20];
const MOIS_COURTS = ["janv.", "févr.", "mars", "avr.", "mai", "juin", "juil.", "août", "sept.", "oct.", "nov.", "déc."];
const court = (m) => `${MOIS_COURTS[Number(m.slice(5, 7)) - 1]} ${m.slice(0, 4)}`;
const montant = (c, options) => `<span class="montant">${euros(c, options)}</span>`;
const duree = (n) => `${n} an${n > 1 ? "s" : ""}`;

const AIDE = `<details class="tb-lire"><summary>${icone("info")}Comment lire</summary>
  <p><b>Ce que tu mets de côté par mois</b> vient du journal : ce dont les comptes et les livrets ont grossi, en moyenne, sur les
    douze derniers mois entiers, sans les intérêts ni les remboursements anticipés. Tu peux le remplacer. Les deux autres
    scénarios mettent de côté un peu moins ou un peu plus que ça.</p>
  <p>À chaque mois s'ajoutent ce que les <b>crédits</b> remboursent (leur échéancier), les <b>intérêts des livrets</b> au taux
    d'Épargne, et ce que les <b>biens</b> prennent si tu l'indiques. Quand un crédit finit, sa mensualité est libre : coche la
    case pour voir ce que ça donne si tu la gardes.</p>
  <p>C'est une simulation, sans la hausse des prix ni les imprévus : elle montre une direction, pas une promesse.</p></details>`;

function formulaire(d) {
  const r = d.reglages;
  return `<form class="pp-form">
      <label class="field"><span>Dans</span><select name="annees">${HORIZONS.map((n) => `<option value="${n}"${n === r.annees ? " selected" : ""}>${duree(n)}</option>`).join("")}</select></label>
      <label class="field"><span>Mis de côté par mois (€)</span><input type="text" name="mensuel" inputmode="text" autocomplete="off"
        value="${r.mensuel === null ? "" : pourChamp(r.mensuel)}" placeholder="${d.rythme ? `${pourChamp(d.rythme.montant)} (ton rythme)` : "0"}"></label>
      <label class="field"><span>Écart des scénarios (€ par mois)</span><input type="text" name="ecart" inputmode="decimal" autocomplete="off" value="${pourChamp(r.ecart)}"></label>
      <label class="field"><span>Les biens prennent (% par an)</span><input type="text" name="biens" inputmode="text" autocomplete="off" value="${(r.biens * 100).toLocaleString("fr-FR", { maximumFractionDigits: 2 })}"></label>
      <label class="pp-case"><input type="checkbox" name="liberees"${r.liberees ? " checked" : ""}> Garder aussi les mensualités des crédits finis</label></form>
    <p class="ma-erreur" role="alert"></p>`;
}

function resultat(d) {
  const fin = d.points.at(-1), r = d.reglages;
  const tuiles = SCENARIOS.map(([cle, nom], i) => {
    const parMois = d.mensuel + [-1, 0, 1][i] * r.ecart;
    return `<div class="tb-tuile" data-scenario="${cle}"><span class="tb-titre">${nom}</span><b class="tb-valeur">${montant(fin[cle])}</b>
      <small>${montant(parMois)} par mois · ${montant(fin[cle] - d.depart.net, { signe: true })}</small></div>`;
  }).join("");
  const dettes = d.depart.dettes ? `<div class="tb-tuile"><span class="tb-titre">Dettes restantes</span><b class="tb-valeur">${montant(fin.dettes)}</b>
      <small>${d.fin_credits ? `crédits finis en ${nomMois(d.fin_credits)}` : `${montant(d.depart.dettes)} aujourd'hui`}</small></div>` : "";
  const phrases = [
    d.rythme ? `${d.rythme.mois === 12 ? "Ces douze derniers mois" : `Sur ${d.rythme.mois} mois`}, comptes et livrets ont pris ${montant(d.rythme.montant, { signe: true })} par mois en moyenne.`
      : "Le journal est trop court pour savoir ce que tu mets de côté : écris-le ci-dessus.",
    d.positif ? `Au rythme actuel, le patrimoine redevient positif en <b>${nomMois(d.positif)}</b>.` : "",
    d.liberable && !r.liberees ? `Des crédits finissent d'ici là : ${montant(d.liberable)} par mois se libèrent, comptés seulement si tu coches la case.` : ""];
  const annees = d.points.filter((p, i) => (i + 1) % 12 === 0);
  return `<p class="pp-resume">Dans ${duree(r.annees)}, en ${nomMois(fin.mois)}</p><div class="tb-tuiles pp-tuiles">${tuiles}${dettes}</div>
    <ul class="lg-legende pp-legende"><li><span class="lg-pastille lg-ligne" style="background:var(--ink)"></span>Jusqu'ici</li>
      <li><span class="lg-pastille lg-ligne" style="background:var(--accent)"></span>Comme maintenant</li>
      <li><span class="lg-pastille pp-bande"></span>De « prudent » à « en mettant plus »</li></ul>
    <div class="td-graphique pp-graphique" role="img" aria-label="Le patrimoine net jusqu'ici, puis en trois scénarios"></div>
    <p class="pp-phrases">${phrases.filter(Boolean).join(" ")}</p>
    ${annees.length > 1 ? `<details class="pp-annees"><summary>Année par année</summary><div class="cp-defile"><table class="table"><thead><tr><th scope="col">Fin</th>
      ${SCENARIOS.map(([, nom]) => `<th scope="col" class="num">${nom}</th>`).join("")}${d.depart.dettes ? '<th scope="col" class="num">Dettes</th>' : ""}</tr></thead>
      <tbody>${annees.map((p) => `<tr><th scope="row">${court(p.mois)}</th>${SCENARIOS.map(([cle]) => `<td class="num">${montant(p[cle], { centimes: false })}</td>`).join("")}${
  d.depart.dettes ? `<td class="num">${montant(p.dettes, { centimes: false })}</td>` : ""}</tr>`).join("")}</tbody></table></div></details>` : ""}`;
}

function graphique(el, d) {
  if (!el || typeof echarts === "undefined") return;
  const p = G.palette(), vide = (n) => Array(n).fill(null), passe = d.passe.length, avant = vide(passe - 1), net = d.depart.net;
  const serie = (cle) => [...avant, net, ...d.points.map((x) => x[cle])];
  const bord = (cle, nom) => ({ ...G.courbe(p.accent, serie(cle), { nom }), lineStyle: { width: 1, color: p.accent, opacity: .55 } });
  const bande = { type: "line", stack: "bande", stackStrategy: "all", symbol: "none", silent: true, lineStyle: { opacity: 0 },
    emphasis: { disabled: true }, tooltip: { show: false } };
  const axe = G.axeCategories(p, [...d.passe, ...d.points].map((x) => x.mois), { libelles: court });
  if (d.reglages.annees > 1) Object.assign(axe.axisLabel, { interval: (i, m) => m.endsWith("-01"), formatter: (m) => m.slice(0, 4) });
  G.monter(el, { ...G.base(p), legend: { show: false }, xAxis: axe, yAxis: G.axeEuros(p),
    tooltip: G.bulleEuros(p, { titre: nomMois }),
    series: [{ ...bande, data: serie("prudent") },
      { ...bande, data: [...avant, 0, ...d.points.map((x) => x.haut - x.prudent)], areaStyle: { color: p.accent, opacity: .14 } },
      bord("haut", "En mettant plus"), G.courbe(p.accent, serie("milieu"), { nom: "Comme maintenant" }), bord("prudent", "Prudent"),
      G.courbe(p.ink, [...d.passe.map((x) => x.net), ...vide(d.points.length)], { nom: "Jusqu'ici" })] });
}

/** Les réglages écrits dans le formulaire ; une erreur claire si un champ ne se lit pas. */
function lus(f) {
  const nombre = (nom, quoi) => {
    const texte = f.elements[nom].value.trim();
    const v = texte ? versCentimes(texte) : null;
    if (Number.isNaN(v)) throw new Error(`${quoi} : écris un nombre, par exemple 150.`);
    return v;
  };
  return { annees: Number(f.elements.annees.value), mensuel: nombre("mensuel", "Mis de côté par mois"), ecart: Math.abs(nombre("ecart", "Écart des scénarios") ?? 0),
    biens: (nombre("biens", "Les biens prennent") ?? 0) / 10000, liberees: f.elements.liberees.checked };
}

enregistrer({
  id: "projection-patrimoine", titre: "Où va le patrimoine", page: "patrimoine",
  async afficher(corps, ctx) {
    const d = await ctx.charger("/api/patrimoine/projection");
    if (!d.points.length) {
      corps.innerHTML = '<p class="tb-vide">Le journal est vide : la projection part des opérations importées.</p>';
      return;
    }
    corps.innerHTML = `${formulaire(d)}<div class="pp-resultat" aria-live="polite">${resultat(d)}</div>${AIDE}`;
    const f = corps.querySelector(".pp-form"), sortie = corps.querySelector(".pp-resultat"), erreur = corps.querySelector(".ma-erreur");
    graphique(sortie.querySelector(".pp-graphique"), d);
    let envoi = 0;
    const refaire = async () => {
      const moi = ++envoi;                            // deux champs changés à la suite : seul le dernier compte
      erreur.textContent = "";
      try {
        await api.post("/api/preferences", { cle: "projection_patrimoine", valeur: JSON.stringify(lus(f)) });
        const nouveau = await api.get("/api/patrimoine/projection");
        if (moi !== envoi || !sortie.isConnected) return;
        const ouvert = sortie.querySelector(".pp-annees")?.open;
        echarts.getInstanceByDom(sortie.querySelector(".pp-graphique"))?.dispose();
        sortie.innerHTML = resultat(nouveau);
        if (ouvert && sortie.querySelector(".pp-annees")) sortie.querySelector(".pp-annees").open = true;
        graphique(sortie.querySelector(".pp-graphique"), nouveau);
      } catch (err) { if (moi === envoi) erreur.textContent = err.message; }
    };
    f.addEventListener("change", refaire);
    f.addEventListener("submit", (ev) => { ev.preventDefault(); refaire(); });
  },
});

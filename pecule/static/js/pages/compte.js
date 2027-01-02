// La page d'un compte (ouverte depuis Comptes ou le menu) : son solde, sa courbe sur douze mois, ses virements et ses
// derniers mouvements.
import * as api from "../api.js";
import * as B from "../banque.js";
import * as G from "../graphiques.js";
import { dateCourte, echapper, euros, pourChamp, versCentimes } from "../format.js";
import { icone } from "../icones.js";
import * as V from "../virements.js";
import { annonce, attendu, chiffre } from "./comptes.js";

const NATURES = { courant: "Compte courant", carte: "Carte à débit différé", epargne: "Épargne", autre: "Autre compte" };

function tuiles(c, banque) {
  const tuile = (titre, valeur, note) => `<div class="tb-tuile"><span class="tb-titre">${titre}</span>
    <b class="tb-valeur">${valeur}</b>${note ? `<small>${note}</small>` : ""}</div>`;
  const x = chiffre(c);
  return `<div class="tb-tuiles" id="co-tuiles">
    ${tuile(x.titre, x.valeur, c.nature === "carte" ? "achats pas encore débités" : c.lu ? B.solde(banque, c.id) + annonce(c) : c.au ? `au ${dateCourte(c.au)}, toutes les lignes comprises` : "aucune opération")}
    ${B.tuile(banque, c.id)}
    ${c.attendu ? tuile("Virements attendus", `<span class="montant">${euros(c.attendu, { signe: true })}</span>`,
    c.solde === null ? "" : `<span class="montant">${euros(c.solde + c.attendu)}</span> après`) : ""}
    ${c.decouvert ? tuile("Découvert autorisé", `<span class="montant">${euros(c.decouvert)}</span>`, "se règle dans Réglages → Comptes") : ""}
  </div>`;
}

function formulaireSolde(c) {
  if (c.nature === "carte" || c.lu) return "";          // lu à la banque : rien à corriger
  if (!c.reglable) {
    return `<p class="an-note">${icone("info")}<span>Le solde de départ de ce compte se règle avec son rapprochement, au
      <a href="#/tableau-de-bord">Tableau de bord</a>.</span></p>`;
  }
  const form = `<form class="lv-simulation" id="co-solde">
      <label class="field"><span>Solde du compte (€)</span><input type="text" name="solde" inputmode="decimal" autocomplete="off" required
        value="${pourChamp(c.solde)}"></label>
      <label class="field"><span>Le soir du</span><input type="date" name="date" required value="${c.au ? c.au.slice(0, 10) : ""}"></label>
      <div class="inline-actions"><button class="btn btn-primary" type="submit">Enregistrer</button></div>
      <small class="lv-rythme">Recopie un solde lu sur ton relevé : Rubaro compte ensuite toutes les lignes du compte à partir de là.</small></form>`;
  return c.solde === null ? `<section class="card tb-carte"><h2>Donne un solde</h2>${form}</section>`
    : `<details class="vi-faits"><summary>Corriger le solde</summary>${form}</details>`;
}

function mouvements(d) {
  const journal = `#/journal?${new URLSearchParams({ compte: d.compte.nom, annee: "toutes" })}`;
  if (!d.mouvements.length) return `<p class="an-note">${icone("info")}<span>Aucune opération sur ce compte pour l'instant.</span></p>`;
  return `<ul class="lv-mouvements" id="co-mouvements">${d.mouvements.map((m) => `<li><span class="lv-date">${dateCourte(m.date)}</span>
      <span class="lv-libelle" title="${echapper(m.libelle)}">${echapper(m.libelle)}${m.banque ? '<small class="bq-notes">lu à la banque</small>' : ""}</span>
      <span class="montant ${m.type === "Revenu" ? "revenu" : ""}">${euros(m.type === "Revenu" ? m.montant : -m.montant, { signe: true })}</span></li>`).join("")}</ul>
    <p class="an-note"><a href="${journal}">Tout voir dans le Journal</a></p>`;
}

function graphique(courbe) {
  const el = document.getElementById("co-graphique");
  if (!el || typeof echarts === "undefined") return;
  const p = G.palette();
  const option = { ...G.base(p), xAxis: { ...G.axeCategories(p, courbe.map((j) => j.date), { libelles: (j) => dateCourte(j).slice(0, 5) }), boundaryGap: false },
    yAxis: G.axeEuros(p), series: [G.courbe(p.series[0], courbe.map((j) => j.solde), { nom: "Solde", aire: true })],
    tooltip: G.bulleEuros(p, { titre: dateCourte }) };
  delete option.legend;
  G.monter(el, option);
}

export async function afficher(conteneur, parametres) {
  const ici = location.hash;
  const id = parametres.query.get("id");
  const existe = (await api.get("/api/mes-comptes/liste")).some((c) => String(c.id) === id);
  if (location.hash !== ici) return;
  if (!existe) {
    conteneur.innerHTML = `<div class="head"><h1>Compte</h1></div><p class="msg">Ce compte n'existe plus. <a href="#/comptes">Retour aux comptes</a></p>`;
    return;
  }
  const d = await api.get(`/api/mes-comptes/${id}`);
  if (location.hash !== ici) return;
  const c = d.compte;
  const redessiner = () => afficher(conteneur, parametres);
  document.title = `${c.nom} — Rubaro`;
  const carte = c.nature === "carte";
  conteneur.innerHTML = `
    <div class="head"><div><a class="lv-retour" href="#/comptes">${icone("left")}Comptes</a><h1>${echapper(c.nom)}</h1>
      <div class="head-sub">${NATURES[c.nature] === c.nom ? "" : NATURES[c.nature]}${carte ? ` · <a href="#/cartes-paypal">détail des cartes</a>` : ""}</div></div>
      ${carte ? "" : `<button class="btn btn-primary" type="button" id="co-virement">${icone("plus")}Nouveau virement</button>`}</div>
    ${tuiles(c, d.banque)}
    <div class="an-pile">
      ${d.courbe.length > 1 ? `<section class="card tb-carte"><h2>Solde sur douze mois</h2>
        <div class="lv-graphique" id="co-graphique" role="img" aria-label="Solde du compte à la fin de chaque journée"></div></section>` : ""}
      ${formulaireSolde(c)}
      ${d.banque.soldes[c.id] ? B.carte(d.banque) : ""}
      ${carte ? "" : `<section class="card tb-carte" id="co-virements"><h2>Virements</h2><div id="co-liste">${V.liste(d.virements)}</div></section>`}
      <section class="card tb-carte"><h2>Derniers mouvements</h2>${mouvements(d)}</section>
    </div>`;
  graphique(d.courbe);
  B.brancher(conteneur, redessiner);
  if (!carte) {
    V.brancher(conteneur.querySelector("#co-liste"), redessiner);
    conteneur.querySelector("#co-virement").addEventListener("click", () => V.ouvrir(redessiner, { de: `compte:${c.id}` }));
  }
  conteneur.querySelector("#co-solde")?.addEventListener("submit", async (ev) => {
    ev.preventDefault();
    const f = ev.target.elements;
    const solde = versCentimes(f.solde.value);
    if (!Number.isInteger(solde)) { api.toast("Solde illisible : écris par exemple 1 250,40.", "erreur"); return; }
    try {
      await api.put(`/api/mes-comptes/${c.id}/solde`, { date: f.date.value, solde });
      api.toast("Solde enregistré.");
      await redessiner();
    } catch (err) { api.toast(err.message, "erreur"); }
  });
}

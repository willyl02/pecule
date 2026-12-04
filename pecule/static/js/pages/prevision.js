// Prévision : l'année mois par mois, réel pour les mois passés et simulé pour les autres (docs/reference/prevision.md).
// En simulation, une case se saisit par-dessus le réglage du poste ; changer le mode d'un mois efface ses saisies.
import * as api from "../api.js";
import { MOIS, echapper, euros, pourChamp, versCentimes } from "../format.js";
import * as G from "../graphiques.js";
import { icone } from "../icones.js";

const MOIS_COURTS = ["janv.", "févr.", "mars", "avr.", "mai", "juin", "juil.", "août", "sept.", "oct.", "nov.", "déc."];
const MODES = ["Auto", "Réel", "Simulation"];

/** Montant en euros entiers, sans le symbole (le tableau dit « en euros »). */
const entier = (v) => (v === null || v === undefined ? "" : euros(v, { centimes: false }).replace(/\s?€$/, ""));
const lire = (texte) => `<details class="tb-lire"><summary>${icone("info")}Comment lire</summary>${texte}</details>`;

function tuiles(s, annee, courante) {
  const t = (cle, titre, valeur, note = "", classe = "") => `<div class="tb-tuile" data-indicateur="${cle}">
      <span class="tb-titre">${titre}</span><b class="tb-valeur montant ${classe}">${echapper(valeur)}</b>${note ? `<small>${note}</small>` : ""}</div>`;
  return t("depart", "Solde de départ", euros(s.depart), courante ? "au 1er du mois en cours" : `au 1er janvier ${annee}`)
    + t("fin_annee", "Solde au 31 décembre", euros(s.fin_annee), "projeté")
    + t("marge_min", "Marge la plus faible", euros(s.marge_min), `en ${MOIS[s.marge_min_mois - 1]}`, s.marge_min < 0 ? "tb-moins" : "")
    + t("decouvert", "Découvert autorisé", euros(s.decouvert))
    + t("reste", "Reste avant le découvert", euros(s.reste_avant_decouvert), s.reste_avant_decouvert < 0 ? "découvert dépassé" : "",
      s.reste_avant_decouvert < 0 ? "tb-moins" : "");
}

// ------------------------------------------------------------------ tableau
function tableau(d) {
  const sim = d.mois.map((m) => m.mode_applique === "Simulation");
  const colonne = (i) => `${sim[i] ? "pv-sim" : ""} ${d.mois[i].statut === "En cours" ? "pv-courant" : ""}`;
  const vide = '<td></td><td></td><td></td>';
  const etat = (titre, cellule) => `<tr class="pv-etat"><th scope="row">${titre}</th>${d.mois.map((m, i) => `<td class="${colonne(i)}">${
    cellule(m, i)}</td>`).join("")}${vide}</tr>`;
  // le titre reste dans la première colonne (figée à gauche) : une cellule sur toute la ligne défilerait avec le tableau
  const groupe = (titre) => `<tr class="pv-groupe"><th scope="rowgroup">${titre}</th><td colspan="15"></td></tr>`;
  const somme = (titre, valeurs, { total = true, classe = "" } = {}) => {
    const t = valeurs.reduce((a, b) => a + b, 0);
    return `<tr class="pv-total ${classe}"><th scope="row">${titre}</th>${valeurs.map((v, i) => `<td class="num ${colonne(i)} ${
      v < 0 ? "tb-moins" : ""}">${entier(v)}</td>`).join("")}<td class="num" ${total ? `data-total data-valeur="${t}"` : ""}>${
      total ? entier(t) : ""}</td><td></td><td></td></tr>`;
  };
  const poste = (l) => {
    const cases = l.valeurs.map((v, i) => {
      if (!sim[i]) return `<td class="num ${colonne(i)}">${entier(v)}</td>`;
      const saisie = l.saisies[i];
      return `<td class="num ${colonne(i)}"><button type="button" class="pv-case ${saisie ? "pv-saisie" : ""}" data-case data-poste="${l.poste}"
        data-categorie="${echapper(l.categorie)}" data-mois="${i + 1}" data-valeur="${v}"
        title="${saisie ? "Saisi par-dessus le réglage" : "Saisir par-dessus le réglage"}">${entier(v)}</button>${saisie
  ? `<button type="button" class="pv-effacer" data-effacer data-poste="${l.poste}" data-categorie="${echapper(l.categorie)}" data-mois="${i + 1}"
        title="Effacer la saisie : revenir au réglage" aria-label="Effacer la saisie de ${MOIS[i]}">${icone("close")}</button>` : ""}</td>`;
    }).join("");
    const reglage = l.poste === "charges"
      ? '<td class="pv-reglage-cell"><small>échéancier</small></td>'
      : `<td class="pv-reglage-cell"><input type="text" inputmode="decimal" data-reglage data-poste="${l.poste}" data-categorie="${
        echapper(l.categorie)}" value="${pourChamp(l.reglage)}" placeholder="0" aria-label="Réglage de simulation : ${echapper(l.libelle)}"></td>`;
    return `<tr data-poste="${l.poste}" data-categorie="${echapper(l.categorie)}"><th scope="row">${echapper(l.libelle)}</th>${cases}
      <td class="num" data-total data-valeur="${l.total}">${entier(l.total)}</td>${reglage}<td class="num pv-moyenne">${entier(l.moyenne)}</td></tr>`;
  };
  const de = (g) => d.lignes.filter((l) => l.groupe === g).map(poste).join("");
  const t = d.totaux;
  const controle = (m) => {
    if (m.controle_ok === null || m.controle_ok === undefined) return "";
    return m.controle_ok ? `<span class="pv-ok" title="Conforme au journal">${icone("check", "Conforme au journal")}</span>`
      : '<span class="pv-ecart" title="Les revenus ou les sorties ne correspondent plus au journal">Écart</span>';
  };
  return `<div class="cp-defile pv-defile"><table class="table pv-table" id="pv-table">
    <thead><tr><th>En euros</th>${MOIS_COURTS.map((m, i) => `<th class="num ${colonne(i)}" title="${MOIS[i]}">${m}</th>`).join("")}
      <th class="num">Total</th><th>Réglage</th><th class="num" title="Moyenne des mois en réel">Moy. réels</th></tr></thead>
    <tbody>
      ${etat("Statut", (m) => `<span class="pv-statut">${m.statut}</span>`)}
      ${etat("Mode", (m) => `<select data-mode="${m.mois}" aria-label="Mode de ${MOIS[m.mois - 1]}">${MODES.map((x) => `<option ${
    x === m.mode ? "selected" : ""}>${x}</option>`).join("")}</select>`)}
      ${etat("Mode appliqué", (m) => `<span class="pv-applique">${m.mode_applique}</span>`)}
      ${etat("Contrôle", controle)}
      ${groupe("Revenus")}${de("Revenus")}${somme("Total des revenus", t.revenus)}
      ${groupe("Charges")}${de("Charges")}
      ${groupe("Budgets variables")}${de("Budgets variables")}${somme("Total des budgets", t.budgets)}
      ${groupe("Résultat")}${somme("Total des sorties", t.sorties)}${somme("Solde du mois", t.solde, { classe: "pv-fort" })}
      ${somme("Solde cumulé", t.solde_cumule, { total: false, classe: "pv-fort" })}
      ${de("Trésorerie")}
      ${somme("Marge de manœuvre", t.marge, { total: false, classe: "pv-fort" })}
      ${somme("Découvert autorisé", t.decouvert, { total: false })}
    </tbody></table></div>`;
}

function graphique(d) {
  const p = G.palette();
  const t = d.totaux;
  G.monter(document.getElementById("pv-g"), {
    ...G.base(p),
    xAxis: G.axeCategories(p, MOIS_COURTS),
    yAxis: G.axeEuros(p),
    tooltip: G.bulleEuros(p, { titre: (c) => MOIS[MOIS_COURTS.indexOf(c)] || c }),
    series: [G.courbe(p.accent, t.solde_cumule, { nom: "Solde cumulé", aire: true }),
      G.courbe(p.ink2, t.marge, { nom: "Marge de manœuvre", pointille: true }),
      { ...G.courbe(p.bad, t.decouvert, { nom: "Découvert autorisé", pointille: true }), lineStyle: { width: 1, color: p.bad, type: [3, 4] } }],
  });
}

// ------------------------------------------------------------------ page
export async function afficher(conteneur, parametres) {
  const annee = parametres.annee;
  const courante = annee === new Date().getFullYear();
  conteneur.innerHTML = `<div class="pv" id="pv"><div class="head"><div><h1>Prévision</h1>
      <div class="head-sub" id="pv-sous-titre"></div></div></div><div id="pv-corps"><p class="msg">Chargement…</p></div></div>`;
  const racine = conteneur.querySelector("#pv");
  const corps = racine.querySelector("#pv-corps");
  let d = null;

  async function recharger() {
    const defile = corps.querySelector(".pv-defile")?.scrollLeft || 0;
    d = await api.get(`/api/prevision?annee=${annee}`);
    racine.querySelector("#pv-sous-titre").innerHTML = `L'année ${annee} mois par mois : le réel pour les mois passés, une
      simulation pour les autres.${d.compte ? ` Compte suivi : <b>${echapper(d.compte)}</b>.` : ""}`;
    corps.innerHTML = `<section class="tb-tuiles" aria-label="Synthèse de l'année">${tuiles(d.synthese, annee, courante)}</section>
      ${lire(`<p>Le <b>solde de départ</b> est celui du compte suivi au 1<sup>er</sup> du mois en cours. La <b>marge de manœuvre</b>
        d'un mois est le solde cumulé, moins les débits différés des cartes pas encore prélevés, moins les charges
        du mois suivant. Le <b>reste avant le découvert</b> part de la marge la plus faible : négatif, le découvert
        autorisé serait dépassé.</p>`)}
      <section class="card tb-carte"><h2>Mois par mois</h2>${tableau(d)}
        ${lire(`<p><b>Auto</b> prend le réel pour les mois terminés et simule le mois en cours et les suivants ; <b>Réel</b>
          et <b>Simulation</b> forcent l'un ou l'autre. En simulation, un poste vaut son <b>réglage</b> (les charges
          suivent leur échéancier) ; clique une case pour saisir un autre montant par-dessus, la croix la rend au
          réglage. Changer le mode d'un mois efface ses saisies. Le <b>contrôle</b> signale un mois réel dont les
          revenus ou les sorties ne correspondent plus au journal.</p>`)}</section>
      <section class="card tb-carte pv-graphique-carte"><h2>Solde cumulé et marge de manœuvre</h2>
        <div class="tb-graphique" id="pv-g" role="img" aria-label="Solde cumulé, marge de manœuvre et découvert, mois par mois"></div>
        ${lire(`<p>La courbe pleine suit le solde du compte en fin de mois, réel puis simulé ; la courbe en pointillés,
          la marge de manœuvre. Tant qu'elle reste au-dessus de la ligne rouge du découvert, le mois passe.</p>`)}</section>`;
    const nouveau = corps.querySelector(".pv-defile");
    if (nouveau) nouveau.scrollLeft = defile;
    graphique(d);
  }

  async function envoyer(url, corpsRequete) {
    try {
      return await api.put(url, corpsRequete);
    } catch (err) {
      api.toast(err.message, "erreur");
      return null;
    } finally {
      await recharger();
    }
  }

  function editer(bouton) {
    const td = bouton.closest("td");
    const avant = td.innerHTML;
    const { poste, categorie, mois } = bouton.dataset;
    const valeur = Number(bouton.dataset.valeur);
    td.innerHTML = `<input type="text" inputmode="decimal" class="pv-champ" data-saisie value="${pourChamp(valeur)}"
      aria-label="Montant de ${MOIS[mois - 1]}">`;
    const champ = td.querySelector("input");
    champ.focus();
    champ.select();
    let fini = false;
    const terminer = async (garder) => {
      if (fini) return;
      fini = true;
      if (!garder || champ.value.trim() === pourChamp(valeur)) { td.innerHTML = avant; return; }
      const v = versCentimes(champ.value);
      if (Number.isNaN(v)) {
        api.toast("Montant illisible : écris par exemple 1 234,56.", "erreur");
        td.innerHTML = avant;
        return;
      }
      await envoyer("/api/prevision/saisie", { annee, poste, categorie, mois: Number(mois), valeur: v });
    };
    champ.addEventListener("keydown", (e) => {
      if (e.key === "Enter") { e.preventDefault(); terminer(true); }
      if (e.key === "Escape") { e.preventDefault(); terminer(false); }
    });
    champ.addEventListener("blur", () => terminer(true));
  }

  racine.addEventListener("click", (e) => {
    const effacer = e.target.closest("[data-effacer]");
    if (effacer) {
      const { poste, categorie, mois } = effacer.dataset;
      envoyer("/api/prevision/saisie", { annee, poste, categorie, mois: Number(mois), valeur: null });
      return;
    }
    const caseMois = e.target.closest("[data-case]");
    if (caseMois) editer(caseMois);
  });

  racine.addEventListener("change", async (e) => {
    const choix = e.target.closest("select[data-mode]");
    if (choix) {
      const i = Number(choix.dataset.mode) - 1;
      const n = d.lignes.filter((l) => l.saisies[i]).length;
      if (n && !confirm(n === 1 ? "La saisie de ce mois sera effacée." : `Les ${n} saisies de ce mois seront effacées.`)) {
        choix.value = d.mois[i].mode;
        return;
      }
      const r = await envoyer("/api/prevision/mode", { annee, mois: i + 1, mode: choix.value });
      if (r?.saisies_effacees) api.toast(`${r.saisies_effacees} saisie${r.saisies_effacees > 1 ? "s" : ""} effacée${r.saisies_effacees > 1 ? "s" : ""}.`, "ok");
      return;
    }
    const reglage = e.target.closest("input[data-reglage]");
    if (reglage) {
      const v = versCentimes(reglage.value);
      if (Number.isNaN(v)) { api.toast("Montant illisible : écris par exemple 1 234,56.", "erreur"); return; }
      const { poste, categorie } = reglage.dataset;
      await envoyer("/api/prevision/reglage", { annee, poste, categorie, valeur: v });
    }
  });

  await recharger();
}

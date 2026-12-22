// Prévision : l'année mois par mois, réel pour les mois passés et simulé pour les autres (docs/reference/prevision.md).
// En simulation, une case se saisit par-dessus le réglage du poste ; changer le mode d'un mois efface ses saisies.
import * as api from "../api.js";
import { MOIS, echapper, euros, pourChamp, versCentimes } from "../format.js";
import { icone } from "../icones.js";
import { contexte } from "../cartes/index.js";
import { afficherZone, outilsVue } from "../cartes/vue.js";
import "../cartes/prevision.js";

const MOIS_COURTS = ["janv.", "févr.", "mars", "avr.", "mai", "juin", "juil.", "août", "sept.", "oct.", "nov.", "déc."];
const MODES = ["Auto", "Réel", "Simulation"];

/** Montant en euros entiers, sans le symbole (le tableau dit « en euros »). */
const entier = (v) => (v === null || v === undefined ? "" : euros(v, { centimes: false }).replace(/\s?€$/, ""));
const lire = (texte) => `<details class="tb-lire"><summary>${icone("info")}Comment lire</summary>${texte}</details>`;

function tuiles(s, annee, courante) {
  const t = (cle, titre, valeur, note = "", classe = "") => `<div class="tb-tuile" data-indicateur="${cle}">
      <span class="tb-titre">${titre}</span><b class="tb-valeur montant ${classe}">${echapper(valeur)}</b>${note ? `<small>${note}</small>` : ""}</div>`;
  const aVenir = annee > new Date().getFullYear();
  return t("depart", "Solde de départ", euros(s.depart), courante ? "au 1er du mois en cours" : `${aVenir ? "prévu " : ""}au 1er janvier ${annee}`)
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
      : l.suit_revenus
        ? '<td class="pv-reglage-cell"><a href="#/revenus" title="Suit les montants du mois des revenus irréguliers"><small>revenus</small></a></td>'
        : `<td class="pv-reglage-cell"><input type="text" inputmode="decimal" data-reglage data-poste="${l.poste}" data-categorie="${
        echapper(l.categorie)}" value="${pourChamp(l.reglage)}" placeholder="0" aria-label="Réglage de simulation : ${echapper(l.libelle)}">${
        l.repris_de ? `<small data-repris title="Pas encore réglé pour cette année : le montant de ${l.repris_de} s'applique">de ${l.repris_de}</small>` : ""}</td>`;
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

// ------------------------------------------------------------------ l'année emprunte encore ses budgets à celle d'avant
function preparer(d) {
  const a = d.a_preparer;
  if (!a) return "";
  const quoi = [a.budgets ? `${a.budgets} réglage${a.budgets > 1 ? "s" : ""}` : "",
    a.revenus ? `les montants du mois de ${a.revenus} revenu${a.revenus > 1 ? "s" : ""}` : ""].filter(Boolean).join(" et ");
  return `<section class="card pv-preparer" id="pv-preparer">${icone("info")}
      <p>${d.annee} reprend ${quoi} de ${a.depuis}. « Préparer ${d.annee} » les copie pour de bon : tu peux ensuite les ajuster
        ici${a.revenus ? ' et dans <a href="#/revenus">Revenus</a>' : ""}, sans toucher à ${a.depuis}.</p>
      <button type="button" class="btn btn-primary" data-preparer>Préparer ${d.annee}</button></section>`;
}

// ------------------------------------------------------------------ « Et si… » (lot 10)
const periode = (h) => (h.du === h.au ? `en ${MOIS[h.du - 1]}` : `de ${MOIS[h.du - 1]} à ${MOIS[h.au - 1]}`);

function comparaison(d) {
  const p = d.et_si.prevision;
  if (!p) return "";
  const s = d.synthese;
  const e = p.synthese;
  const t = (cle, titre, avant, apres, note = "") => `<div class="tb-tuile" data-et-si="${cle}"><span class="tb-titre">${titre}</span>
      <b class="tb-valeur montant ${apres < 0 ? "tb-moins" : ""}">${euros(apres)}</b><small>au lieu de <span class="montant">${euros(avant)}</span>${note}</small></div>`;
  return `<div class="tb-tuiles" id="es-comparaison">
      ${t("fin_annee", "Solde au 31 décembre", s.fin_annee, e.fin_annee,
    ` : <span class="montant es-ecart ${e.ecart_fin < 0 ? "tb-moins" : ""}">${euros(e.ecart_fin, { signe: true })}</span>`)}
      ${t("marge_min", "Marge la plus faible", s.marge_min, e.marge_min, `, en ${MOIS[e.marge_min_mois - 1]}`)}
      ${t("reste", "Reste avant le découvert", s.reste_avant_decouvert, e.reste_avant_decouvert,
    e.reste_avant_decouvert < 0 ? " : découvert dépassé" : "")}</div>`;
}

function hypotheses(d) {
  const liste = d.et_si.hypotheses;
  if (!liste.length) return '<p class="tb-vide" id="es-liste">Aucune hypothèse pour cette année.</p>';
  return `<div class="cp-defile"><table class="table es-liste" id="es-liste"><thead><tr><th scope="col">Active</th>
      <th scope="col">Hypothèse</th><th scope="col" class="num">Par mois</th><th scope="col">Quand</th>
      <th scope="col" class="num">Effet sur l'année</th><th scope="col"></th></tr></thead><tbody>${liste.map((h) => `
    <tr data-id="${h.id}" class="${h.actif ? "" : "es-inactif"}">
      <td><input type="checkbox" data-es-actif="${h.id}" ${h.actif ? "checked" : ""} aria-label="Compter « ${echapper(h.libelle)} »"></td>
      <th scope="row">${echapper(h.libelle)}</th>
      <td class="num"><span class="montant ${h.montant < 0 ? "tb-moins" : ""}">${euros(h.montant, { signe: true })}</span></td>
      <td>${periode(h)}</td>
      <td class="num"><span class="montant">${euros(h.effet, { signe: true })}</span>${h.effet ? "" : '<small class="es-nul">mois déjà passés</small>'}</td>
      <td class="ep-actions"><button type="button" class="btn btn-ghost btn-icone" data-es-modifier="${h.id}" title="Modifier">${icone("pencil", "Modifier")}</button>
        <button type="button" class="btn btn-ghost btn-icone btn-danger" data-es-supprimer="${h.id}" title="Supprimer">${icone("trash", "Supprimer")}</button></td>
    </tr>`).join("")}</tbody></table></div>`;
}

function formulaireEtSi(d, premier) {
  const mois = (nom, choisi, extra = "") => `<select name="${nom}">${extra}${MOIS.map((m, i) => `<option value="${i + 1}"${
    i + 1 === choisi ? " selected" : ""}>${m}</option>`).join("")}</select>`;
  return `<form class="es-form" id="es-form" autocomplete="off">
      <label class="field field-large"><span>Hypothèse</span><input type="text" name="libelle" required maxlength="80"
        placeholder="ex. Fin du crédit auto, Prime, Nouvelle voiture"></label>
      <label class="field"><span>Sens</span><select name="sens"><option value="-1">Sortie</option><option value="1">Rentrée</option></select></label>
      <label class="field"><span>Montant (€)</span><input type="text" name="montant" inputmode="decimal" required placeholder="ex. 250"></label>
      <label class="field"><span>À partir de</span>${mois("du", premier)}</label>
      <label class="field"><span>Jusqu'à</span>${mois("au", 0, '<option value="">une seule fois</option>')}</label>
      <div class="inline-actions"><button class="btn btn-primary" type="submit" data-es-valider>${icone("plus")}Ajouter</button>
        <button class="btn btn-ghost" type="button" data-es-annuler hidden>Annuler</button></div>
      <p class="ma-erreur" role="alert"></p></form>`;
}

function sectionEtSi(d, premier) {
  return `<section class="card tb-carte" id="pv-et-si"><h2>Et si…</h2>
    ${lire(`<p>Essaie une hypothèse sans rien toucher à la prévision : une charge qui s'arrête, une hausse de salaire,
      une grosse dépense, ce que tu veux verser pour un projet… Chaque hypothèse ajoute (rentrée) ou retire (sortie) un
      montant chaque mois, de « à partir de » à « jusqu'à », ou une seule fois. Elle ne touche que les mois pas encore
      terminés : le passé est au journal.</p>
      <p>Les tuiles comparent la prévision avec les hypothèses cochées à la prévision seule ; la courbe « Et si »
      s'ajoute au graphique du solde cumulé. Décoche une hypothèse pour l'écarter sans la perdre. Les hypothèses sont
      gardées pour l'année, pour tout le foyer.</p>`)}
    ${comparaison(d)}
    ${hypotheses(d)}
    ${formulaireEtSi(d, premier)}</section>`;
}

// ------------------------------------------------------------------ page
export async function afficher(conteneur, parametres) {
  const annee = parametres.annee;
  const courante = annee === new Date().getFullYear();
  conteneur.innerHTML = `<div class="pv" id="pv"><div class="head"><div><h1>Prévision</h1>
      <div class="head-sub" id="pv-sous-titre"></div></div></div><div id="pv-corps"><p class="msg">Chargement…</p></div></div>`;
  outilsVue(conteneur, "prevision", () => afficher(conteneur, parametres));
  const racine = conteneur.querySelector("#pv");
  const corps = racine.querySelector("#pv-corps");
  let d = null;

  async function recharger() {
    const defile = corps.querySelector(".pv-defile")?.scrollLeft || 0;
    const ctx = contexte({ annee, page: "prevision" });
    d = await ctx.charger(`/api/prevision?annee=${annee}`);
    racine.querySelector("#pv-sous-titre").innerHTML = `L'année ${annee} mois par mois : le réel pour les mois passés, une
      simulation pour les autres.${d.compte ? ` Compte suivi : <b>${echapper(d.compte)}</b>.` : ""}`;
    corps.innerHTML = `${preparer(d)}<section class="tb-tuiles" aria-label="Synthèse de l'année">${tuiles(d.synthese, annee, courante)}</section>
      ${lire(`<p>Le <b>solde de départ</b> est celui du compte suivi au 1<sup>er</sup> du mois en cours ; une année à venir part
        du solde prévu à la fin de l'année d'avant. Le mois en cours finit au même solde que la <b>Projection du mois</b> :
        ce que le compte a déjà, plus ce qu'il reste à recevoir et à payer (sauf un revenu réglé ici à la main mais absent
        de Revenus : la Projection ne le connaît pas). La <b>marge de manœuvre</b>
        d'un mois est le solde cumulé, moins les débits différés des cartes pas encore prélevés, moins les charges
        du mois suivant. Le <b>reste avant le découvert</b> part de la marge la plus faible : négatif, le découvert
        autorisé serait dépassé.</p>`)}
      <section class="card tb-carte"><h2>Mois par mois</h2>${tableau(d)}
        ${lire(`<p><b>Auto</b> prend le réel pour les mois terminés et simule le mois en cours et les suivants ; <b>Réel</b>
          et <b>Simulation</b> forcent l'un ou l'autre. En simulation, un poste vaut son <b>réglage</b> (les charges
          suivent leur échéancier) ; clique une case pour saisir un autre montant par-dessus, la croix la rend au
          réglage. Changer le mode d'un mois efface ses saisies. Un réglage marqué « de ${annee - 1} » vient de l'année
          d'avant : il s'applique tant que tu ne l'as pas changé pour ${annee}. Le <b>contrôle</b> signale un mois réel dont les
          revenus ou les sorties ne correspondent plus au journal.</p>`)}</section>
      ${sectionEtSi(d, courante ? new Date().getMonth() + 1 : 1)}
      <div class="carte-grille" id="pv-cartes"></div>`;
    const nouveau = corps.querySelector(".pv-defile");
    if (nouveau) nouveau.scrollLeft = defile;
    await afficherZone(corps.querySelector("#pv-cartes"), "prevision", ctx);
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

  let enEdition = null;     // l'hypothèse que le formulaire modifie (null : il en ajoute une)

  function remplir(h) {
    const f = racine.querySelector("#es-form");
    enEdition = h.id;
    f.elements.libelle.value = h.libelle;
    f.elements.sens.value = h.montant < 0 ? "-1" : "1";
    f.elements.montant.value = pourChamp(Math.abs(h.montant));
    f.elements.du.value = String(h.du);
    f.elements.au.value = h.au === h.du ? "" : String(h.au);
    f.querySelector("[data-es-valider]").innerHTML = "Enregistrer";
    f.querySelector("[data-es-annuler]").hidden = false;
    f.elements.libelle.focus();
  }

  async function ecrireEtSi(appel) {
    try {
      await appel();
      return true;
    } catch (err) {
      api.toast(err.message, "erreur");
      return false;
    }
  }

  racine.addEventListener("submit", async (e) => {
    const f = e.target.closest("#es-form");
    if (!f) return;
    e.preventDefault();
    const montant = versCentimes(f.elements.montant.value);
    const erreur = f.querySelector(".ma-erreur");
    if (montant === null || Number.isNaN(montant) || montant <= 0) {
      erreur.textContent = "Montant illisible : écris par exemple 250 (le sens dit si c'est une rentrée ou une sortie).";
      return;
    }
    const du = Number(f.elements.du.value);
    const au = f.elements.au.value ? Number(f.elements.au.value) : null;
    if (au !== null && au < du) { erreur.textContent = "Le dernier mois vient après le premier."; return; }
    const h = enEdition === null ? null : d.et_si.hypotheses.find((x) => x.id === enEdition);
    const corpsRequete = { annee, libelle: f.elements.libelle.value, montant: montant * Number(f.elements.sens.value), du, au,
      actif: h ? h.actif : true };
    try {
      if (h) await api.put(`/api/prevision/et-si/${h.id}`, corpsRequete);
      else await api.post("/api/prevision/et-si", corpsRequete);
    } catch (err) { erreur.textContent = err.message; return; }
    enEdition = null;
    await recharger();
    racine.querySelector("#pv-et-si")?.scrollIntoView({ block: "nearest" });
  });

  racine.addEventListener("click", async (e) => {
    const modifier = e.target.closest("[data-es-modifier]");
    if (modifier) {
      const h = d.et_si.hypotheses.find((x) => String(x.id) === modifier.dataset.esModifier);
      if (h) remplir(h);
      return;
    }
    if (e.target.closest("[data-es-annuler]")) { enEdition = null; await recharger(); return; }
    const supprimer = e.target.closest("[data-es-supprimer]");
    if (supprimer) {
      const h = d.et_si.hypotheses.find((x) => String(x.id) === supprimer.dataset.esSupprimer);
      if (!h || !confirm(`Supprimer l'hypothèse « ${h.libelle} » ?`)) return;
      if (await ecrireEtSi(() => api.del(`/api/prevision/et-si/${h.id}`))) { enEdition = null; await recharger(); }
    }
  });

  racine.addEventListener("click", async (e) => {
    const bouton = e.target.closest("[data-preparer]");
    if (!bouton) return;
    bouton.disabled = true;
    try {
      await api.post("/api/prevision/preparer", { annee });
      api.toast(`${annee} a maintenant ses propres réglages.`, "ok");
    } catch (err) { api.toast(err.message, "erreur"); }
    await recharger();
  });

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
    const actif = e.target.closest("input[data-es-actif]");
    if (actif) {
      const h = d.et_si.hypotheses.find((x) => String(x.id) === actif.dataset.esActif);
      if (h && await ecrireEtSi(() => api.put(`/api/prevision/et-si/${h.id}`, { annee, libelle: h.libelle, montant: h.montant,
        du: h.du, au: h.au, actif: actif.checked }))) await recharger();
      return;
    }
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

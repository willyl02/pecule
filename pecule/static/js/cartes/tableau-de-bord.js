// Les cartes du Tableau de bord (spec lot 7 § 6.1) : le reste à vivre, les indicateurs de l'année (vision budget),
// les douze mois et leurs trois graphiques, le rapprochement bancaire et la projection du mois en cours
// (docs/reference/tableau-de-bord.md). Toutes viennent d'une seule requête, gardée par le contexte.
import * as api from "../api.js";
import { EDITEURS_REGLAGES, enregistrer } from "./index.js";
import { MOIS, dateCourte, echapper, euros, pourChamp, versCentimes } from "../format.js";
import * as G from "../graphiques.js";
import { icone } from "../icones.js";

const MOIS_COURTS = ["janv.", "févr.", "mars", "avr.", "mai", "juin", "juil.", "août", "sept.", "oct.", "nov.", "déc."];
const POURCENT = new Intl.NumberFormat("fr-FR", { style: "percent", minimumFractionDigits: 1, maximumFractionDigits: 1 });

const pourcent = (x) => (x === null || x === undefined ? "–" : POURCENT.format(x).replace(/\s/g, " "));
const jourLong = (iso) => (iso ? `${Number(iso.slice(8, 10))} ${MOIS[Number(iso.slice(5, 7)) - 1]}` : "");
const signeClasse = (v) => (v > 0 ? "tb-plus" : v < 0 ? "tb-moins" : "");

function lire(texte) {
  return `<details class="tb-lire"><summary>${icone("info")}Comment lire</summary>${texte}</details>`;
}

// ------------------------------------------------------------------ indicateurs
const TUILES = [
  ["revenus", "Revenus", (v) => euros(v), "revenu"],
  ["depenses", "Dépenses", (v) => euros(v), "depense"],
  ["solde", "Solde", (v) => euros(v, { signe: true }), null],
  ["taux_epargne", "Taux d'épargne", pourcent, null],
  ["charges_fixes", "Charges fixes (annuel)", (v) => euros(v), null],
  ["part_charges_fixes", "Part des charges fixes", pourcent, null],
  ["reste_a_vivre", "Reste à vivre moyen / mois", (v) => euros(v), null],
  ["epargne_estimee", "Épargne estimée", (v) => euros(v), null],
  ["verse_epargne", "Versé sur l'épargne", (v) => euros(v), null],
];
const NOTES = {
  part_charges_fixes: "des dépenses",
  reste_a_vivre: "revenus moins charges fixes, sur 12 mois",
  epargne_estimee: (v) => (v === null || v === undefined ? '<a href="#/epargne">déclare tes livrets dans Épargne</a>'
    : '<a href="#/epargne">livrets et reste à reclasser</a>'),
  verse_epargne: "virements vers l'épargne cette année",
};

// La roue crantée des Indicateurs : une ligne par chiffre (coché : affiché), dans l'ordre d'affichage, ↑ ↓ pour le changer.
EDITEURS_REGLAGES.chiffres = (bloc, r, valeur) => {
  const choisis = Array.isArray(valeur) ? valeur : [];
  const ordre = [...choisis, ...TUILES.map((t) => t[0]).filter((c) => !choisis.includes(c))];
  const ligne = (cle) => `<li data-chiffre="${cle}"><label><input type="checkbox" name="chiffre" value="${cle}"${
    choisis.includes(cle) ? " checked" : ""}> ${echapper(TUILES.find((t) => t[0] === cle)[1])}</label>
    <span class="tb-chiffre-ordre"><button type="button" class="btn btn-ghost" data-monter aria-label="Monter">↑</button>
    <button type="button" class="btn btn-ghost" data-descendre aria-label="Descendre">↓</button></span></li>`;
  bloc.innerHTML = `<fieldset class="tb-chiffres"><legend>${echapper(r.libelle)}</legend><ol>${ordre.map(ligne).join("")}</ol></fieldset>`;
  const liste = bloc.querySelector("ol");
  liste.addEventListener("click", (ev) => {
    const b = ev.target.closest("[data-monter], [data-descendre]");
    if (!b) return;
    const li = b.closest("li");
    if (b.hasAttribute("data-monter") && li.previousElementSibling) li.previousElementSibling.before(li);
    if (b.hasAttribute("data-descendre") && li.nextElementSibling) li.nextElementSibling.after(li);
  });
  return { valeur: () => [...liste.querySelectorAll("input[name=chiffre]:checked")].map((x) => x.value) };
};

/** Les chiffres choisis (réglage « chiffres » de la tuile, dans son ordre), tous par défaut. */
function tuiles(ind, chiffres) {
  const choisis = Array.isArray(chiffres) && chiffres.length
    ? chiffres.map((c) => TUILES.find((t) => t[0] === c)).filter(Boolean) : TUILES;
  return choisis.map(([cle, titre, format, genre]) => {
    const v = ind[cle];
    const classe = genre === "revenu" ? "revenu" : genre === "depense" ? "" : (cle === "solde" ? signeClasse(v) : "");
    return `<div class="tb-tuile" data-indicateur="${cle}">
      <span class="tb-titre">${titre}</span>
      <b class="tb-valeur montant ${classe}">${echapper(v === null || v === undefined ? "–" : format(v))}</b>
      ${NOTES[cle] ? `<small>${typeof NOTES[cle] === "function" ? NOTES[cle](v) : NOTES[cle]}</small>` : ""}
    </div>`;
  }).join("");
}

// ------------------------------------------------------------------ douze mois
function tableauMois(dm, compte, { aVenir = true } = {}) {
  const attendus = (m) => (aVenir && m.revenus_a_venir > 0
    ? `<small class="tb-attendu" title="${echapper(m.a_venir.map((a) => `${a.libelle} : ${euros(a.montant)} le ${dateCourte(a.date)}`).join("\n"))}">+ ${
      euros(m.revenus_a_venir)} à venir</small>` : "");
  const ligne = (m) => `<tr>
      <td>${MOIS[m.mois - 1]}</td>
      <td class="num montant revenu" data-col="revenus">${euros(m.revenus)}${attendus(m)}</td>
      <td class="num montant" data-col="depenses">${euros(m.depenses)}</td>
      <td class="num montant ${signeClasse(m.solde)}" data-col="solde">${euros(m.solde, { signe: true })}</td>
      <td class="num" data-col="taux">${pourcent(m.taux)}</td>
      <td class="num montant" data-col="solde_compte">${euros(m.solde_compte)}</td>
    </tr>`;
  const t = dm.total;
  return `<div class="tb-defile"><table class="table tb-mois" id="tb-mois">
    <thead><tr><th>Mois</th><th class="num">Revenus</th><th class="num">Dépenses</th><th class="num">Solde</th>
      <th class="num">Taux d'épargne</th><th class="num" title="${echapper(compte || "")}">Solde du compte</th></tr></thead>
    <tbody>${dm.mois.map(ligne).join("")}</tbody>
    <tfoot><tr><td>Total</td>
      <td class="num montant revenu" data-col="revenus">${euros(t.revenus)}</td>
      <td class="num montant" data-col="depenses">${euros(t.depenses)}</td>
      <td class="num montant ${signeClasse(t.solde)}" data-col="solde">${euros(t.solde, { signe: true })}</td>
      <td class="num" data-col="taux">${pourcent(t.taux)}</td><td></td></tr></tfoot>
  </table></div>`;
}

function axesMois(dm) {
  const p = G.palette();
  const mois = dm.mois.map((m) => MOIS_COURTS[m.mois - 1]);
  const titre = (court) => MOIS[MOIS_COURTS.indexOf(court)] || court;
  return { p, mois, titre, axes: { xAxis: G.axeCategories(p, mois), yAxis: G.axeEuros(p), tooltip: G.bulleEuros(p, { titre }) } };
}

// Deux panneaux sur le même axe des mois : le solde du compte (des milliers d'euros) en haut, les flux du mois en
// bas. Une seule échelle par panneau : un second axe inventerait une corrélation entre les deux.
function graphiqueFlux(el, dm, { aVenir = true } = {}) {
  const { p, mois, titre } = axesMois(dm);
  const projete = G.soldeProjete(p, dm.mois, p.accent, { aVenir });
  G.monter(el, {
    ...G.base(p),
    axisPointer: { link: [{ xAxisIndex: "all" }] },
    grid: [{ left: 6, right: 14, top: 30, height: "30%", containLabel: true },
      { left: 6, right: 14, top: "50%", bottom: 4, containLabel: true }],
    xAxis: [{ ...G.axeCategories(p, mois), gridIndex: 0, axisLabel: { show: false } }, { ...G.axeCategories(p, mois), gridIndex: 1 }],
    yAxis: [{ ...G.axeEuros(p), gridIndex: 0, splitNumber: 2, scale: true }, { ...G.axeEuros(p), gridIndex: 1, splitNumber: 3 }],
    tooltip: G.bulleEuros(p, { titre }),
    series: [{ ...G.courbe(p.accent, dm.mois.map((m) => m.solde_compte), { nom: "Solde du compte" }), xAxisIndex: 0, yAxisIndex: 0 },
      ...(projete ? [{ ...projete, xAxisIndex: 0, yAxisIndex: 0 }] : []),
      ...G.revenusEtAVenir(p, dm.mois, { aVenir }).map((s) => ({ ...s, xAxisIndex: 1, yAxisIndex: 1 })),
      { ...G.barres(p.sortie, dm.mois.map((m) => m.depenses), { nom: "Dépenses" }), xAxisIndex: 1, yAxisIndex: 1 }],
  });
}

function graphiqueExcedent(el, dm, { aVenir = true } = {}) {
  const { p, axes } = axesMois(dm);
  // Avec les revenus à venir : une barre d'une couleur à part, derrière celle du mois, jusqu'où irait le solde.
  const avec = dm.mois.map((m) => (aVenir && m.revenus_a_venir > 0 ? m.solde + m.revenus_a_venir : null));
  const series = [{ ...G.barres(p.entree, dm.mois.map((m) => ({ value: m.solde, itemStyle: { color: m.solde < 0 ? p.sortie : p.entree,
    borderRadius: m.solde < 0 ? [0, 0, 4, 4] : [4, 4, 0, 0] } })), { nom: "Excédent ou déficit" }), z: 3 }];
  if (avec.some((x) => x !== null)) {
    series.push({ ...G.barres(p.series[2], avec.map((v) => (v === null ? null : { value: v, itemStyle: { color: p.series[2], opacity: 0.55,
      borderRadius: v < 0 ? [0, 0, 4, 4] : [4, 4, 0, 0] } })), { nom: "Avec les revenus à venir" }), barGap: "-100%", z: 2 });
  }
  G.monter(el, { ...G.base(p), ...axes, legend: { show: avec.some((x) => x !== null) }, series });
}

function graphiqueSocle(el, dm, ind) {
  const { p, axes } = axesMois(dm);
  const socle = Math.round((ind.charges_fixes || 0) / 12);
  G.monter(el, {
    ...G.base(p), ...axes,
    series: [G.barres(p.sortie, dm.mois.map((m) => m.depenses), { nom: "Dépenses" }),
      G.courbe(p.ink2, dm.mois.map(() => socle), { nom: "Charges fixes / mois", pointille: true })],
  });
}

// ------------------------------------------------------------------ rapprochement
function carteRapprochement(r, comptes) {
  let ecart = '<span class="tb-ecart tb-ecart-vide">saisis le solde du relevé</span>';
  if (r.ecart !== null && r.ecart !== undefined) {
    ecart = r.ecart === 0
      ? `<span class="tb-ecart tb-ecart-nul">${icone("check")}${euros(0)}</span>`
      : `<span class="tb-ecart tb-ecart-faux">${icone("warning")}${euros(r.ecart, { signe: true })}</span>`;
  }
  const lien = `#/journal?compte=${encodeURIComponent(r.compte || "")}&pointee=false&annee=toutes`;
  const n = r.non_pointees;
  return `<form id="tb-rapprochement" class="tb-rapp" autocomplete="off">
    <div class="tb-rapp-champs">
      <label class="field"><span>Compte</span><select name="compte">${comptes.map((c) => `<option ${c === r.compte ? "selected" : ""}>${
  echapper(c)}</option>`).join("")}</select></label>
      <label class="field"><span>Solde de départ</span><input type="text" inputmode="decimal" name="solde_depart" value="${pourChamp(r.solde_depart)}">
        <small>avant la première ligne du journal</small></label>
      <label class="field"><span>Solde du relevé</span><input type="text" inputmode="decimal" name="solde_releve" value="${pourChamp(r.solde_releve)}"
        placeholder="d'après la banque"></label>
    </div>
    <dl class="tb-chiffres">
      <div><dt>Revenus pointés</dt><dd class="montant revenu">${euros(r.revenus_pointes)}</dd></div>
      <div><dt>Dépenses pointées</dt><dd class="montant">${euros(r.depenses_pointees)}</dd></div>
      <div><dt>Solde théorique</dt><dd class="montant">${euros(r.solde_theorique)}</dd></div>
      <div class="tb-fort"><dt>Écart</dt><dd>${ecart}</dd></div>
    </dl>
    <div class="inline-actions">
      <button class="btn btn-primary" type="submit">Enregistrer</button>
      ${n ? `<a class="tb-non-pointees" href="${lien}">${n} ligne${n > 1 ? "s" : ""} non pointée${n > 1 ? "s" : ""}</a>`
    : '<span class="tb-tout-pointe">Toutes les lignes sont pointées.</span>'}
    </div>
  </form>`;
}

// ------------------------------------------------------------------ reste à vivre du mois
// Daté du dernier relevé : jamais un chiffre « en temps réel » (spec lot 6 § 6.1).
function bandeauReste(pr, plancherLibre = false) {
  const r = pr?.reste_a_vivre;
  if (!r) return "";
  let ligne;
  if (r.montant < 0) {
    ligne = `<p class="tb-attention">${icone("warning")}<span>Le mois finirait à <b class="montant">${euros(-r.montant)}</b> sous ce que tu veux garder.</span></p>`;
  } else if (r.jours === 0) {
    ligne = `<p class="tb-reste-ligne">Le mois est entièrement relevé : il finit à <b class="montant">${euros(r.fin_de_mois)}</b>.</p>`;
  } else {
    ligne = `<p class="tb-reste-ligne">à dépenser d'ici le ${jourLong(r.jusqu_au)}${r.par_jour !== null && r.par_jour !== undefined
      ? ` · soit <b class="montant">${euros(r.par_jour)}</b> par jour` : ""}</p>`;
  }
  const au = r.au ? `Au relevé du ${jourLong(r.au)}` : "Sans relevé importé";
  const garde = r.plancher ? `en gardant <b class="montant">${euros(r.plancher)}</b> sur le compte` : "sans rien garder de côté";
  return `<section class="card tb-reste${r.montant < 0 ? " tb-reste-negatif" : ""}" id="tb-reste" aria-label="Reste à vivre ce mois-ci">
      <h2>Reste à vivre ce mois-ci</h2>
      <b class="tb-reste-montant montant">${euros(r.montant)}</b>
      ${ligne}
      <p class="tb-reste-note">${au}, une fois passés les charges, les revenus et les cartes attendus, ${garde}.
        <button type="button" class="btn-lien" data-action="plancher">Modifier</button></p>
      ${plancherLibre ? `<form class="tb-plancher" id="tb-plancher">
        <label class="field"><span>Solde à garder en fin de mois (€)</span><input type="text" name="valeur" inputmode="decimal"
          autocomplete="off" value="${pourChamp(r.plancher)}"></label>
        <div class="inline-actions"><button class="btn btn-primary" type="submit">Enregistrer</button>
          <button class="btn btn-ghost" type="button" data-action="annuler">Annuler</button></div></form>` : ""}
    </section>`;
}

function brancherReste(conteneur, pr, recharger) {
  const zone = conteneur.querySelector("#tb-reste");
  if (!zone) return;
  const dessiner = (ouvert) => {
    zone.outerHTML = bandeauReste(pr, ouvert);
    brancherReste(conteneur, pr, recharger);
    if (ouvert) conteneur.querySelector("#tb-plancher [name=valeur]").focus();
  };
  zone.querySelector("[data-action=plancher]").addEventListener("click", () => dessiner(true));
  const f = zone.querySelector("#tb-plancher");
  if (!f) return;
  f.querySelector("[data-action=annuler]").addEventListener("click", () => dessiner(false));
  f.addEventListener("submit", async (ev) => {
    ev.preventDefault();
    const centimes = versCentimes(f.elements.valeur.value);
    if (Number.isNaN(centimes) || (centimes ?? 0) < 0) { api.toast("Montant illisible : écris par exemple 200.", "erreur"); return; }
    try {
      const existante = (await api.get("/api/hypotheses")).find((h) => h.cle === "solde_plancher");
      await api.post("/api/hypotheses", { cle: "solde_plancher", libelle: "Solde à garder en fin de mois (€)",
        valeur: (centimes ?? 0) / 100, commentaire: existante?.commentaire || "" });
      api.toast("Solde à garder enregistré.", "ok");
      await recharger();
    } catch (err) { api.toast(err.message, "erreur"); }
  });
}

// ------------------------------------------------------------------ projection
function carteProjection(pr) {
  if (!pr) return '<p class="tb-vide">Aucun compte à suivre : ajoute un compte dans Réglages → Référentiels.</p>';
  const debut = pr.debut;
  const sousDecouvert = pr.point_bas < -pr.decouvert;
  const genre = { revenu: "Revenu", charge: "Charge", debit_differe: "Débit carte" };
  const aVenir = pr.a_venir.length
    ? `<ul class="tb-a-venir" id="tb-a-venir">${pr.a_venir.map((a) => `<li>
        <span class="tb-date">${jourLong(a.date)}</span>
        <span class="tb-lib">${echapper(a.libelle)}<small>${genre[a.genre]}</small></span>
        <b class="montant ${a.genre === "revenu" ? "revenu" : ""}">${euros(a.genre === "revenu" ? a.montant : -a.montant, { signe: true })}</b>
      </li>`).join("")}</ul>`
    : '<p class="tb-vide" id="tb-a-venir">Rien d\'autre n\'est prévu d\'ici la fin du mois.</p>';
  return `<p class="tb-intro">${pr.frontiere
    ? `Réel jusqu'au ${dateCourte(pr.frontiere)} (la dernière date du journal), projeté ensuite.`
    : "Le journal est vide : tout le mois est projeté."} Compte suivi : <b>${echapper(pr.compte)}</b>.</p>
    <div class="tb-proj">
      <div class="tb-graphique tb-g-projection" id="tb-g-projection" role="img" aria-label="Solde du compte jour par jour"></div>
      <dl class="tb-chiffres">
        <div><dt>Solde au 1<sup>er</sup> ${MOIS[Number(debut.slice(5, 7)) - 1]}</dt><dd class="montant">${euros(pr.solde_debut)}</dd></div>
        <div><dt>Mouvements enregistrés</dt><dd class="montant ${signeClasse(pr.enregistre)}">${euros(pr.enregistre, { signe: true })}</dd></div>
        <div><dt>Revenus à venir</dt><dd class="montant revenu">${euros(pr.revenus_a_venir, { signe: true })}</dd></div>
        <div><dt>Charges à prélever</dt><dd class="montant">${euros(-pr.charges_a_venir, { signe: true })}</dd></div>
        <div><dt>Débits différés des cartes</dt><dd class="montant">${euros(-pr.debits_a_venir, { signe: true })}</dd></div>
        <div class="tb-fort"><dt>Solde en fin de mois</dt><dd class="montant ${signeClasse(pr.fin_de_mois)}">${euros(pr.fin_de_mois)}</dd></div>
        <div class="tb-fort ${sousDecouvert ? "tb-alerte" : ""}"><dt>Point bas</dt>
          <dd><span class="montant">${euros(pr.point_bas)}</span> <small>le ${jourLong(pr.point_bas_le)}</small></dd></div>
      </dl>
    </div>
    ${sousDecouvert ? `<p class="tb-attention">${icone("warning")}Le solde passerait sous le découvert autorisé (${euros(-pr.decouvert)}).</p>` : ""}
    ${pr.sans_jour.length ? `<p class="tb-attention">${icone("warning")}Sans jour de prélèvement, donc hors de la courbe : ${
  pr.sans_jour.map(echapper).join(", ")}.</p>` : ""}
    <h3 class="tb-h3">À venir</h3>
    ${aVenir}`;
}

function graphiqueProjection(pr) {
  const el = document.getElementById("tb-g-projection");
  if (!pr || !el) return;
  const p = G.palette();
  const jours = pr.jours.map((j) => j.jour);
  const dernierReel = pr.frontiere ? pr.jours.filter((j) => j.date <= pr.frontiere).length : 0;  // nombre de jours réels
  const reel = pr.jours.map((j, i) => (i < dernierReel ? j.solde : null));
  // le projeté repart du dernier jour réel, pour que les deux traits se touchent
  const projete = pr.jours.map((j, i) => (i >= Math.max(0, dernierReel - 1) ? j.solde : null));
  const mois = MOIS[Number(pr.debut.slice(5, 7)) - 1];
  const bas = pr.jours.findIndex((j) => j.date === pr.point_bas_le);
  const lignes = [{ yAxis: -pr.decouvert, name: "Découvert", lineStyle: { color: p.bad, type: [4, 4], width: 1 },
    label: { formatter: pr.decouvert ? "Découvert autorisé" : "Zéro", color: p.bad, position: "insideEndTop", fontSize: 11.5 } }];
  if (dernierReel > 0 && dernierReel < jours.length) {
    lignes.push({ xAxis: dernierReel - 1, lineStyle: { color: p.base, type: "solid", width: 1 },
      label: { formatter: "Journal à jour", color: p.muted, position: "insideEndTop", fontSize: 11.5 } });
  }
  G.monter(el, {
    ...G.base(p),
    xAxis: G.axeCategories(p, jours),
    yAxis: G.axeEuros(p),
    tooltip: G.bulleEuros(p, { titre: (j) => `${j} ${mois}` }),
    series: [
      { ...G.courbe(p.accent, reel, { nom: "Réel" }),
        markLine: { silent: true, symbol: "none", data: lignes } },
      { ...G.courbe(p.accent, projete, { nom: "Projeté", pointille: true }),
        markPoint: bas < 0 ? undefined : { symbol: "circle", symbolSize: 9, itemStyle: { color: p.surface, borderColor: p.bad, borderWidth: 2 },
          label: { show: false }, data: [{ coord: [bas, pr.point_bas], name: "Point bas" }] } },
    ],
  });
}

function brancherRapprochement(conteneur, comptes, recharger) {
  const corps = conteneur.querySelector("#tb-rapp-corps");
  corps.addEventListener("change", async (e) => {
    if (e.target.name !== "compte") return;
    try {
      const r = await api.get(`/api/rapprochement?compte=${encodeURIComponent(e.target.value)}`);
      corps.innerHTML = carteRapprochement(r, comptes);
    } catch (err) {
      api.toast(err.message, "erreur");
    }
  });
  corps.addEventListener("submit", async (e) => {
    e.preventDefault();
    const f = new FormData(e.target);
    const depart = versCentimes(f.get("solde_depart"));
    const releve = versCentimes(f.get("solde_releve"));
    if (Number.isNaN(depart) || Number.isNaN(releve)) {
      api.toast("Un solde est illisible : écris par exemple 1 234,56.", "erreur");
      return;
    }
    try {
      await api.put("/api/rapprochement", { compte: f.get("compte"), solde_depart: depart ?? 0, solde_releve: releve });
      api.toast("Rapprochement enregistré.", "ok");
      await recharger();
    } catch (err) {
      api.toast(err.message, "erreur");
    }
  });
}

// ------------------------------------------------------------------ les cartes
const donnees = (ctx) => ctx.charger(`/api/tableau-de-bord?annee=${ctx.annee}`);

enregistrer({
  id: "reste-a-vivre", titre: "Reste à vivre ce mois-ci", page: "tableau-de-bord", cadre: false,
  async afficher(corps, ctx) {
    const d = await donnees(ctx);
    corps.innerHTML = bandeauReste(d.projection);
    brancherReste(corps, d.projection, ctx.recharger);
  },
});

enregistrer({
  id: "indicateurs", titre: "Indicateurs de l'année", page: "tableau-de-bord", cadre: false,
  async afficher(corps, ctx) {
    const d = await donnees(ctx);
    corps.innerHTML = `<section class="tb-tuiles" aria-label="Indicateurs de l'année">${tuiles(d.indicateurs, ctx.reglages?.chiffres)}</section>
      ${lire(`<p>Les revenus et les dépenses sont ceux des opérations comptées dans le budget, à leur date d'achat. Les
        <b>charges fixes</b> sont le coût annuel des charges récurrentes ; le <b>reste à vivre</b> divise toujours par
        douze, même en cours d'année.</p>`)}`;
  },
});

enregistrer({
  id: "douze-mois", titre: "Les douze mois", page: "tableau-de-bord", largeur: "deux-tiers",
  async afficher(corps, ctx) {
    const d = await donnees(ctx);
    corps.innerHTML = `${tableauMois(d.douze_mois, d.compte, { aVenir: ctx.reglages?.a_venir !== "masquer" })}
      ${lire(`<p>Revenus, dépenses, solde et taux d'épargne : vision budget, comme les indicateurs. Le <b>solde du compte</b>
        est la vision trésorerie : tous les mouvements du compte suivi, budget ou non, les achats carte à leur date
        de règlement. Les deux ne se recoupent pas, et c'est voulu.</p>`)}`;
  },
});

enregistrer({
  id: "rapprochement", titre: "Rapprochement bancaire", page: "tableau-de-bord", largeur: "tiers",
  async afficher(corps, ctx) {
    const d = await donnees(ctx);
    corps.innerHTML = `<div id="tb-rapp-corps">${carteRapprochement(d.rapprochement, d.comptes)}</div>
      ${lire(`<p>Il porte sur <b>tout le journal</b>, pas sur l'année. Le solde de départ, plus les revenus pointés, moins
        les dépenses pointées, doit redonner le solde affiché par la banque : l'<b>écart</b> doit être nul. Sinon, une
        ligne pointée est fausse ou manque.</p>`)}`;
    brancherRapprochement(corps, d.comptes, ctx.recharger);
  },
});

enregistrer({
  id: "flux-compte", titre: "Revenus, dépenses et solde du compte", page: "tableau-de-bord", largeur: "tiers",
  async afficher(corps, ctx) {
    const d = await donnees(ctx);
    corps.innerHTML = `<div class="tb-graphique" id="tb-g-flux" role="img" aria-label="Revenus et dépenses par mois, solde du compte"></div>
      ${lire(`<p>Ce qui entre et ce qui sort chaque mois, avec au-dessus le solde du compte en fin de mois (sa propre échelle).</p>
        <p>Les <b>revenus à venir</b> (en vert, sur les revenus) sont les revenus récurrents encore attendus : ceux qui
        tombent après la dernière date du journal, jusqu'au mois en cours, salaires irréguliers compris. En pointillé, le
        <b>solde projeté</b> en fin de mois, comme la Projection du mois. La roue crantée de la tuile les masque.</p>`)}`;
    graphiqueFlux(corps.querySelector("#tb-g-flux"), d.douze_mois, { aVenir: ctx.reglages?.a_venir !== "masquer" });
  },
});

enregistrer({
  id: "excedent", titre: "Excédent ou déficit", page: "tableau-de-bord", largeur: "tiers",
  async afficher(corps, ctx) {
    const d = await donnees(ctx);
    corps.innerHTML = `<div class="tb-graphique" id="tb-g-solde" role="img" aria-label="Solde de chaque mois"></div>
      ${lire(`<p>L'excédent (en bleu, au-dessus de zéro) ou le déficit (en orange, en dessous) de chaque mois. En vert
        derrière, le même mois avec les <b>revenus à venir</b> (revenus récurrents encore attendus).</p>`)}`;
    graphiqueExcedent(corps.querySelector("#tb-g-solde"), d.douze_mois, { aVenir: ctx.reglages?.a_venir !== "masquer" });
  },
});

enregistrer({
  id: "socle-charges", titre: "Dépenses et socle de charges fixes", page: "tableau-de-bord", largeur: "tiers",
  async afficher(corps, ctx) {
    const d = await donnees(ctx);
    corps.innerHTML = `<div class="tb-graphique" id="tb-g-socle" role="img" aria-label="Dépenses par mois face aux charges fixes mensualisées"></div>
      ${lire("<p>Les dépenses face au <b>socle</b> des charges fixes ramené au mois : ce qui dépasse est la part variable.</p>")}`;
    graphiqueSocle(corps.querySelector("#tb-g-socle"), d.douze_mois, d.indicateurs);
  },
});

enregistrer({
  id: "projection", titre: "Projection du mois", page: "tableau-de-bord",
  async afficher(corps, ctx) {
    const d = await donnees(ctx);
    const pr = d.projection;
    if (pr) corps.closest(".carte-cadre").querySelector("h2").textContent = `Projection du mois — ${MOIS[Number(pr.debut.slice(5, 7)) - 1]} ${pr.debut.slice(0, 4)}`;
    corps.closest(".carte-cadre").id = "tb-projection";
    corps.innerHTML = `${carteProjection(pr)}
      ${lire(`<p>Jour par jour, le solde du compte suivi jusqu'à la fin du mois en cours. Il est <b>réel</b> jusqu'à la
        dernière date du journal, pas jusqu'à aujourd'hui : un prélèvement déjà passé mais pas encore importé reste
        projeté. Au-delà, on ajoute les revenus récurrents attendus, les charges cochées Projection et les débits
        différés des cartes. Le <b>point bas</b> est le moment le plus serré du mois.</p>
        <p>Le <b>reste à vivre ce mois-ci</b> en découle : le solde en fin de mois moins le solde que tu veux garder sur
        le compte (« Modifier » dans sa carte, ou Réglages → Hypothèses), et par jour d'ici la fin du mois. Comme la
        projection, il est daté du dernier relevé importé.</p>`)}`;
    graphiqueProjection(pr);
  },
});

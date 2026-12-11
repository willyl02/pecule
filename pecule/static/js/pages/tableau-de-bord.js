// Tableau de bord : les indicateurs de l'année (vision budget), les douze mois et leurs trois graphiques, le
// rapprochement bancaire et la projection du mois en cours (docs/reference/tableau-de-bord.md).
import * as api from "../api.js";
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

function tuiles(ind) {
  return TUILES.map(([cle, titre, format, genre]) => {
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
function tableauMois(dm, compte) {
  const ligne = (m) => `<tr>
      <td>${MOIS[m.mois - 1]}</td>
      <td class="num montant revenu" data-col="revenus">${euros(m.revenus)}</td>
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

function graphiquesMois(dm, ind) {
  const p = G.palette();
  const mois = dm.mois.map((m) => MOIS_COURTS[m.mois - 1]);
  const titre = (court) => MOIS[MOIS_COURTS.indexOf(court)] || court;
  const axes = { xAxis: G.axeCategories(p, mois), yAxis: G.axeEuros(p), tooltip: G.bulleEuros(p, { titre }) };

  // Deux panneaux sur le même axe des mois : le solde du compte (des milliers d'euros) en haut, les flux du mois en
  // bas. Une seule échelle par panneau : un second axe inventerait une corrélation entre les deux.
  const base = G.base(p);
  G.monter(document.getElementById("tb-g-flux"), {
    ...base,
    axisPointer: { link: [{ xAxisIndex: "all" }] },
    grid: [{ left: 6, right: 14, top: 30, height: "30%", containLabel: true },
      { left: 6, right: 14, top: "50%", bottom: 4, containLabel: true }],
    xAxis: [{ ...G.axeCategories(p, mois), gridIndex: 0, axisLabel: { show: false } }, { ...G.axeCategories(p, mois), gridIndex: 1 }],
    yAxis: [{ ...G.axeEuros(p), gridIndex: 0, splitNumber: 2, scale: true }, { ...G.axeEuros(p), gridIndex: 1, splitNumber: 3 }],
    tooltip: G.bulleEuros(p, { titre }),
    series: [{ ...G.courbe(p.accent, dm.mois.map((m) => m.solde_compte), { nom: "Solde du compte" }), xAxisIndex: 0, yAxisIndex: 0 },
      { ...G.barres(p.entree, dm.mois.map((m) => m.revenus), { nom: "Revenus" }), xAxisIndex: 1, yAxisIndex: 1 },
      { ...G.barres(p.sortie, dm.mois.map((m) => m.depenses), { nom: "Dépenses" }), xAxisIndex: 1, yAxisIndex: 1 }],
  });
  G.monter(document.getElementById("tb-g-solde"), {
    ...G.base(p), ...axes, legend: { show: false },
    series: [{ ...G.barres(p.entree, dm.mois.map((m) => ({ value: m.solde, itemStyle: { color: m.solde < 0 ? p.sortie : p.entree,
      borderRadius: m.solde < 0 ? [0, 0, 4, 4] : [4, 4, 0, 0] } })), { nom: "Excédent ou déficit" }) }],
  });
  const socle = Math.round((ind.charges_fixes || 0) / 12);
  G.monter(document.getElementById("tb-g-socle"), {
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

// ------------------------------------------------------------------ page
export async function afficher(conteneur, parametres) {
  const annee = parametres.annee;
  const d = await api.get(`/api/tableau-de-bord?annee=${annee}`);
  const ind = d.indicateurs;
  const mois = d.projection ? `${MOIS[Number(d.projection.debut.slice(5, 7)) - 1]} ${d.projection.debut.slice(0, 4)}` : "";

  conteneur.innerHTML = `<div class="head"><div><h1>Tableau de bord</h1>
      <div class="head-sub">L'année ${annee} en vision budget${d.compte ? ` ; le solde du compte suit <b>${echapper(d.compte)}</b>` : ""}.</div></div></div>
    ${bandeauReste(d.projection)}
    <section class="tb-tuiles" aria-label="Indicateurs de l'année">${tuiles(ind)}</section>
    ${lire(`<p>Les revenus et les dépenses sont ceux des opérations comptées dans le budget, à leur date d'achat. Les
      <b>charges fixes</b> sont le coût annuel des charges récurrentes ; le <b>reste à vivre</b> divise toujours par
      douze, même en cours d'année.</p>`)}
    <div class="tb-grille">
      <section class="card tb-carte"><h2>Les douze mois</h2>${tableauMois(d.douze_mois, d.compte)}
        ${lire(`<p>Revenus, dépenses, solde et taux d'épargne : vision budget, comme les indicateurs. Le <b>solde du compte</b>
          est la vision trésorerie : tous les mouvements du compte suivi, budget ou non, les achats carte à leur date
          de règlement. Les deux ne se recoupent pas, et c'est voulu.</p>`)}</section>
      <section class="card tb-carte"><h2>Rapprochement bancaire</h2><div id="tb-rapp-corps">${carteRapprochement(d.rapprochement, d.comptes)}</div>
        ${lire(`<p>Il porte sur <b>tout le journal</b>, pas sur l'année. Le solde de départ, plus les revenus pointés, moins
          les dépenses pointées, doit redonner le solde affiché par la banque : l'<b>écart</b> doit être nul. Sinon, une
          ligne pointée est fausse ou manque.</p>`)}</section>
    </div>
    <div class="tb-graphiques">
      <section class="card tb-carte"><h2>Revenus, dépenses et solde du compte</h2>
        <div class="tb-graphique" id="tb-g-flux" role="img" aria-label="Revenus et dépenses par mois, solde du compte"></div></section>
      <section class="card tb-carte"><h2>Excédent ou déficit</h2>
        <div class="tb-graphique" id="tb-g-solde" role="img" aria-label="Solde de chaque mois"></div></section>
      <section class="card tb-carte"><h2>Dépenses et socle de charges fixes</h2>
        <div class="tb-graphique" id="tb-g-socle" role="img" aria-label="Dépenses par mois face aux charges fixes mensualisées"></div></section>
    </div>
    ${lire(`<p>Le premier graphique met côte à côte ce qui entre et ce qui sort, avec au-dessus le solde du compte en fin
      de mois (sa propre échelle).
      Le deuxième montre l'excédent (en bleu, au-dessus de zéro) ou le déficit (en orange, en dessous) de chaque mois. Le troisième compare les dépenses au
      <b>socle</b> des charges fixes ramené au mois : ce qui dépasse est la part variable.</p>`)}
    <section class="card tb-carte" id="tb-projection"><h2>Projection du mois${mois ? ` — ${mois}` : ""}</h2>${carteProjection(d.projection)}
      ${lire(`<p>Jour par jour, le solde du compte suivi jusqu'à la fin du mois en cours. Il est <b>réel</b> jusqu'à la
        dernière date du journal, pas jusqu'à aujourd'hui : un prélèvement déjà passé mais pas encore importé reste
        projeté. Au-delà, on ajoute les revenus récurrents attendus, les charges cochées Projection et les débits
        différés des cartes. Le <b>point bas</b> est le moment le plus serré du mois.</p>
        <p>Le <b>reste à vivre ce mois-ci</b>, en tête de page, en découle : le solde en fin de mois moins le solde que tu
        veux garder sur le compte (« Modifier » dans le bandeau, ou Réglages → Hypothèses), et par jour d'ici la fin du
        mois. Comme la projection, il est daté du dernier relevé importé.</p>`)}</section>`;

  graphiquesMois(d.douze_mois, ind);
  graphiqueProjection(d.projection);
  brancherRapprochement(conteneur, d.comptes, () => afficher(conteneur, parametres));
  brancherReste(conteneur, d.projection, () => afficher(conteneur, parametres));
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

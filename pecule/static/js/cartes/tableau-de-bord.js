// Les cartes du Tableau de bord (spec lot 7 § 6.1) : le reste à vivre, les indicateurs de l'année (vision budget),
// les douze mois et leurs trois graphiques, le rapprochement bancaire et la projection du mois en cours
// (docs/reference/tableau-de-bord.md). Toutes viennent d'une seule requête, gardée par le contexte.
import * as api from "../api.js";
import { quand } from "../banque.js";
import { EDITEURS_REGLAGES, enregistrer } from "./index.js";
import { MOIS, dateCourte, echapper, euros, pluriel, pourChamp, versCentimes } from "../format.js";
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
  taux_epargne: (v, ind) => (ind.taux_epargne_prevu === null || ind.taux_epargne_prevu === undefined ? ""
    : `prévu, avec ce qui est encore attendu ; au journal : ${pourcent(ind.taux_epargne)}`),
  part_charges_fixes: "des dépenses",
  reste_a_vivre: (v, ind) => (ind.reste_a_vivre_estime ? "revenus reçus et attendus moins charges fixes, sur 12 mois"
    : "revenus moins charges fixes, sur 12 mois"),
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
    const v = cle === "taux_epargne" ? ind.taux_epargne_prevu ?? ind.taux_epargne : ind[cle];
    const note = typeof NOTES[cle] === "function" ? NOTES[cle](v, ind) : NOTES[cle];
    const classe = genre === "revenu" ? "revenu" : genre === "depense" ? "" : (cle === "solde" ? signeClasse(v) : "");
    return `<div class="tb-tuile" data-indicateur="${cle}">
      <span class="tb-titre">${titre}</span>
      <b class="tb-valeur montant ${classe}">${echapper(v === null || v === undefined ? "–" : format(v))}</b>
      ${note ? `<small>${note}</small>` : ""}
    </div>`;
  }).join("");
}

// ------------------------------------------------------------------ douze mois
function tableauMois(dm, compte, { aVenir = true } = {}) {
  const attendus = (m) => (aVenir && m.revenus_a_venir > 0
    ? `<small class="tb-attendu" title="${echapper(m.a_venir.map((a) => `${a.libelle} : ${euros(a.montant)} le ${dateCourte(a.date)}`).join("\n"))}">+ ${
      euros(m.revenus_a_venir)} à venir</small>` : "");
  // Un mois pas encore entièrement relevé : ce qu'il lui manque, et où il finirait. Son taux d'épargne du jour ne
  // veut rien dire (le salaire n'est pas arrivé) : on montre le taux prévu.
  const prevu = (m) => aVenir && m.solde_prevu !== null && m.solde_prevu !== undefined;
  const aPayer = (m) => (aVenir && m.depenses_a_venir > 0
    ? `<small class="tb-attendu" title="Charges encore à prélever et reste des budgets">+ ${euros(m.depenses_a_venir)} à venir</small>` : "");
  const soldePrevu = (m) => (prevu(m) ? `<small class="tb-attendu">${euros(m.solde_prevu, { signe: true })} prévu</small>` : "");
  const taux = (m) => (prevu(m) ? `<span title="Au journal pour l'instant : ${pourcent(m.taux)}">${pourcent(m.taux_prevu)}<small class="tb-attendu">prévu</small></span>`
    : pourcent(m.taux));
  const ligne = (m) => `<tr>
      <td>${MOIS[m.mois - 1]}</td>
      <td class="num montant revenu" data-col="revenus">${euros(m.revenus)}${attendus(m)}</td>
      <td class="num montant" data-col="depenses">${euros(m.depenses)}${aPayer(m)}</td>
      <td class="num montant ${signeClasse(m.solde)}" data-col="solde">${euros(m.solde, { signe: true })}${soldePrevu(m)}</td>
      <td class="num" data-col="taux">${taux(m)}</td>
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
      <td class="num montant ${signeClasse(t.solde)}" data-col="solde">${euros(t.solde, { signe: true })}${soldePrevu(t)}</td>
      <td class="num" data-col="taux">${taux(t)}</td><td></td></tr></tfoot>
  </table></div>`;
}

function axesMois(dm) {
  const p = G.palette();
  // Une fenêtre glissante (mois avec leur année) : chaque mois a sa clé AAAA-MM ; l'année s'affiche sur le premier
  // mois et sur janvier.
  const glissante = dm.mois.length && dm.mois[0].cle;
  const mois = dm.mois.map((m) => (glissante ? m.cle : MOIS_COURTS[m.mois - 1]));
  const court = (v) => {
    if (!/^\d{4}-\d{2}$/.test(v)) return v;
    const m = Number(v.slice(5, 7));
    return v === mois[0] || m === 1 ? `${MOIS_COURTS[m - 1]} ${v.slice(2, 4)}` : MOIS_COURTS[m - 1];
  };
  const titre = (v) => (/^\d{4}-\d{2}$/.test(v) ? `${MOIS[Number(v.slice(5, 7)) - 1]} ${v.slice(0, 4)}`
    : MOIS[MOIS_COURTS.indexOf(v)] || v);
  const xAxis = G.axeCategories(p, mois, { libelles: court });
  return { p, mois, titre, xAxis, axes: { xAxis, yAxis: G.axeEuros(p), tooltip: G.bulleEuros(p, { titre }) } };
}

// Les mois prévus d'une fenêtre glissante : barres estompées et une bande « Prévision » derrière.
const ESTOMPE = 0.42;
function estomper(serie, dm) {
  if (!dm.mois.some((m) => m.prevu)) return serie;
  return { ...serie, data: serie.data.map((v, i) => {
    if (!dm.mois[i].prevu || v === null || v === undefined) return v;
    const objet = typeof v === "object" ? v : { value: v };
    return { ...objet, itemStyle: { ...(objet.itemStyle || {}), opacity: ESTOMPE } };
  }) };
}
function bandePrevision(p, dm, { libelle = true } = {}) {
  const prevus = dm.mois.filter((m) => m.prevu);
  if (!prevus.length) return undefined;
  return { silent: true, itemStyle: { color: p.hair, opacity: 0.35 },
    label: { show: libelle, position: "insideTop", formatter: "Prévision", color: p.muted, fontSize: 11.5 },
    data: [[{ xAxis: prevus[0].cle }, { xAxis: prevus[prevus.length - 1].cle }]] };
}
// Le solde du compte en fin des mois prévus (et du mois en cours), en pointillé depuis le dernier solde réel.
function soldeProjeteFenetre(p, dm, aVenir) {
  if (!dm.mois.some((m) => m.prevu)) return G.soldeProjete(p, dm.mois, p.accent, { aVenir });
  const projetes = dm.mois.map((m) => (m.prevu ? m.solde_compte
    : aVenir && m.solde_compte_projete !== null && m.solde_compte_projete !== undefined ? m.solde_compte_projete : null));
  const premier = projetes.findIndex((v) => v !== null);
  const donnees = projetes.map((v, j) => (v !== null ? v : j === premier - 1 ? dm.mois[j].solde_compte : null));
  return { ...G.courbe(p.accent, donnees, { nom: "Solde projeté", pointille: true }), symbol: "circle", symbolSize: 5,
    showSymbol: true, tooltip: { show: true } };
}

// Le même mois un an plus tôt : un trait gris fin, derrière, pour comparer.
const AN_DERNIER = "Il y a un an";
function courbeAnDernier(p, donnees) {
  return { ...G.courbe(p.muted, donnees, { nom: AN_DERNIER }), z: 1, lineStyle: { width: 1.5, color: p.muted, opacity: 0.7, type: "solid" },
    symbol: "circle", symbolSize: 4, showSymbol: true, itemStyle: { color: p.muted, opacity: 0.7 } };
}
const aDesValeurs = (liste) => liste.some((v) => v !== null && v !== undefined);

// Deux panneaux sur le même axe des mois : le solde du compte (des milliers d'euros) en haut, les flux du mois en
// bas. Une seule échelle par panneau : un second axe inventerait une corrélation entre les deux.
function graphiqueFlux(el, dm, { aVenir = true, anDernier = true } = {}) {
  const { p, xAxis, titre } = axesMois(dm);
  const projete = soldeProjeteFenetre(p, dm, aVenir);
  const an = dm.mois.map((m) => m.solde_compte_an_dernier ?? null);
  G.monter(el, {
    ...G.base(p),
    axisPointer: { link: [{ xAxisIndex: "all" }] },
    grid: [{ left: 6, right: 14, top: 30, height: "30%", containLabel: true },
      { left: 6, right: 14, top: "50%", bottom: 4, containLabel: true }],
    xAxis: [{ ...xAxis, gridIndex: 0, axisLabel: { show: false } }, { ...xAxis, gridIndex: 1 }],
    yAxis: [{ ...G.axeEuros(p), gridIndex: 0, splitNumber: 2, scale: true }, { ...G.axeEuros(p), gridIndex: 1, splitNumber: 3 }],
    tooltip: G.bulleEuros(p, { titre }),
    // Sur une fenêtre qui va au-delà du mois en cours, le mois en cours (pas fini) passe au pointillé du projeté.
    series: [{ ...G.courbe(p.accent, dm.mois.map((m) => (m.prevu || (dm.mois.some((x) => x.prevu) && aVenir
      && m.solde_compte_projete !== null && m.solde_compte_projete !== undefined) ? null : m.solde_compte)), { nom: "Solde du compte" }),
      xAxisIndex: 0, yAxisIndex: 0, markArea: bandePrevision(p, dm) },
      ...(projete ? [{ ...projete, xAxisIndex: 0, yAxisIndex: 0 }] : []),
      ...(anDernier && aDesValeurs(an) ? [{ ...courbeAnDernier(p, an), name: `Solde ${AN_DERNIER.toLowerCase()}`, xAxisIndex: 0, yAxisIndex: 0 }] : []),
      ...G.revenusEtAVenir(p, dm.mois, { aVenir }).map((s) => ({ ...estomper(s, dm), xAxisIndex: 1, yAxisIndex: 1 })),
      { ...estomper(G.barres(p.sortie, dm.mois.map((m) => m.depenses), { nom: "Dépenses" }), dm), xAxisIndex: 1, yAxisIndex: 1,
        markArea: bandePrevision(p, dm, { libelle: false }) }],
  });
}

function graphiqueExcedent(el, dm, { aVenir = true, anDernier = true } = {}) {
  const { p, axes } = axesMois(dm);
  // Le solde prévu du mois pas encore relevé (revenus, charges et budgets à venir) : une barre d'une couleur à part,
  // derrière celle du mois ; devant si elle est plus courte, sinon on ne la verrait pas.
  const avec = dm.mois.map((m) => (aVenir ? m.solde_prevu ?? null : null));
  const devant = dm.mois.some((m, i) => avec[i] !== null && avec[i] * m.solde > 0 && Math.abs(avec[i]) < Math.abs(m.solde));
  const series = [{ ...estomper(G.barres(p.entree, dm.mois.map((m) => ({ value: m.solde, itemStyle: { color: m.solde < 0 ? p.sortie : p.entree,
    borderRadius: m.solde < 0 ? [0, 0, 4, 4] : [4, 4, 0, 0] } })), { nom: "Excédent ou déficit" }), dm), z: 3,
    markArea: bandePrevision(p, dm) }];
  if (avec.some((x) => x !== null)) {
    series.push({ ...G.barres(p.series[2], avec.map((v) => (v === null ? null : { value: v, itemStyle: { color: p.series[2], opacity: devant ? 0.9 : 0.55,
      borderRadius: v < 0 ? [0, 0, 4, 4] : [4, 4, 0, 0] } })), { nom: "Prévu en fin de mois" }), barGap: "-100%", z: devant ? 4 : 2 });
  }
  const an = dm.mois.map((m) => m.solde_an_dernier ?? null);
  if (anDernier && aDesValeurs(an)) series.push({ ...courbeAnDernier(p, an), z: 4, lineStyle: { width: 0 } });
  G.monter(el, { ...G.base(p), ...axes, legend: { ...G.base(p).legend, show: series.length > 1 }, series });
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
// Le site s'ouvre dans le navigateur, jamais dans Pécule : son adresse reste visible avant de taper un code
function boutonBanque(adresse) {
  return adresse
    ? `<a class="btn" data-ma-banque href="${echapper(adresse)}" target="_blank" rel="noopener noreferrer"
        title="Ouvre le site de ta banque dans ton navigateur">${icone("bank")}Ma banque</a>`
    : `<a class="btn" data-ma-banque href="#/reglages?section=logo" title="Donne d'abord l'adresse du site de ta banque">${icone("bank")}Ma banque</a>`;
}

const choixCompte = (r, comptes) => `<label class="field"><span>Compte</span><select name="compte">${comptes.map((c) => `<option ${
  c === r.compte ? "selected" : ""}>${echapper(c)}</option>`).join("")}</select></label>`;

// La banque est lue toute seule : son solde fait foi, il n'y a rien à saisir, à pointer ni à valider
function carteVerification(r, comptes, adresse) {
  const b = r.banque;
  const ecart = b.ecart === 0 ? `<span class="tb-ecart tb-ecart-nul">${icone("check")}${euros(0)}</span>`
    : b.ecart === null ? `<span class="tb-ecart tb-ecart-vide">${b.cartes_en_attente ? "attend le relevé de ta carte" : "pas encore calé"}</span>`
      : `<span class="tb-ecart tb-ecart-faux">${icone("warning")}${euros(b.ecart, { signe: true })}</span>`;
  const note = b.ecart === 0 ? "Tout concorde : rien à valider."
    : b.cartes_en_attente ? "Des achats par carte sont connus, mais pas encore leur carte : importe son relevé."
      : b.ecart === null ? "Cale une fois le journal sur la banque : Pécule surveillera ensuite l'écart."
        : "Une ligne manque au journal, ou y est en trop. Si tout y est, c'est le point de départ qui était faux : cale-le sur la banque.";
  return `<form id="tb-rapprochement" class="tb-rapp" autocomplete="off">
    <div class="tb-rapp-champs">${choixCompte(r, comptes)}</div>
    <dl class="tb-chiffres" data-verification>
      <div><dt>Solde à la banque <small>lu le ${quand(b.lu_le)}</small></dt><dd class="montant">${euros(b.solde)}</dd></div>
      <div><dt>Solde d'après le journal</dt><dd class="montant">${b.journal === null ? "–" : euros(b.journal)}</dd></div>
      <div class="tb-fort"><dt>Écart</dt><dd>${ecart}</dd></div>
    </dl>
    <p class="tb-reste-note">${note}</p>
    <div class="inline-actions">
      ${b.ecart === 0 || b.cartes_en_attente ? "" : `<button class="btn" type="button" data-caler="${b.depart}" data-releve="${r.solde_releve ?? ""}">${icone("check")}Caler sur la banque</button>`}
      ${boutonBanque(adresse)}
    </div></form>`;
}

function carteRapprochement(r, comptes, adresse, lus) {
  if (r.banque) return carteVerification(r, comptes, adresse);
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
      ${choixCompte(r, comptes)}
      <label class="field"><span>Solde de départ</span><input type="text" inputmode="decimal" name="solde_depart" value="${pourChamp(r.solde_depart)}">
        <small>avant la première ligne du journal</small></label>
      <label class="field"><span>Solde du relevé</span><input type="text" inputmode="decimal" name="solde_releve" value="${pourChamp(r.solde_releve)}"
        placeholder="d'après la banque"></label>
    </div>
    ${lus[r.compte] ? `<p class="tb-lu-banque">${icone("bank")}<span>À la banque le ${dateCourte(lus[r.compte].au)} : <b class="montant">${
  euros(lus[r.compte].solde)}</b> · <a href="#/comptes">ce qui n'est pas encore relevé</a></span></p>` : ""}
    <dl class="tb-chiffres">
      <div><dt>Revenus pointés</dt><dd class="montant revenu">${euros(r.revenus_pointes)}</dd></div>
      <div><dt>Dépenses pointées</dt><dd class="montant">${euros(r.depenses_pointees)}</dd></div>
      <div><dt>Solde théorique</dt><dd><button class="btn tb-valider" type="button" data-valider="${r.solde_theorique}" ${r.ecart === 0 ? "disabled" : ""}
        title="Oui, c'est bien le solde de mon relevé">${icone("check")}${r.ecart === 0 ? "Validé" : "Valider"}</button>
        <span class="montant">${euros(r.solde_theorique)}</span></dd></div>
      <div class="tb-fort"><dt>Écart</dt><dd>${ecart}</dd></div>
    </dl>
    <div class="inline-actions">
      <button class="btn btn-primary" type="submit">Enregistrer</button>
      ${boutonBanque(adresse)}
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
      ${pr.budgets_a_venir && r.jours ? `<p class="tb-reste-note" data-budgets>Tes budgets de la Prévision en prévoient encore
        <b class="montant">${euros(pr.budgets_a_venir)}</b> d'ici là.</p>` : ""}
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

/** Remplace l'élément d'un graphique par un neuf (ECharts garde sinon l'ancien dessin). */
function remplacer(corps, selecteur) {
  const ancien = corps.querySelector(selecteur);
  const neuf = ancien.cloneNode(false);
  ancien.replaceWith(neuf);
  return neuf;
}

// ------------------------------------------------------------------ projection
function carteProjection(pr) {
  if (!pr) return '<p class="tb-vide">Aucun compte à suivre : ajoute un compte dans Réglages → Référentiels.</p>';
  const debut = pr.debut;
  const sousDecouvert = pr.point_bas < -pr.decouvert;
  const passe = pr.statut === "réalisé", prevu = pr.statut === "prévu";
  const aVenir = pr.a_venir.length
    ? `<details class="tb-volet" id="tb-volet-a-venir"${ouvertAVenir() ? " open" : ""}>
        <summary>${icone("right")}<b>À venir</b><span>${pluriel(pr.a_venir.length, "ligne")}</span></summary></details>`
    : `<h3 class="tb-h3">À venir</h3><p class="tb-vide" id="tb-a-venir">${passe ? "Mois terminé : tout est au journal." : "Rien d'autre n'est prévu d'ici la fin du mois."}</p>`;
  const intro = passe ? "Mois passé : tout vient du journal."
    : prevu ? `Mois à venir, tout projeté : il part du solde prévu fin ${MOIS[(Number(debut.slice(5, 7)) + 10) % 12]}, avec les
      revenus récurrents, les charges et les budgets de la Prévision.`
      : pr.frontiere ? `Réel jusqu'au ${dateCourte(pr.frontiere)} (dernier relevé de ce compte, ou dernière lecture de la banque), projeté ensuite.`
        : "Le journal est vide : tout le mois est projeté.";
  return `<p class="tb-intro">${intro} Compte suivi : <b>${echapper(pr.compte)}</b>.</p>
    <div class="tb-proj">
      <div class="tb-graphique tb-g-projection" id="tb-g-projection" role="img" aria-label="Solde du compte jour par jour"></div>
      <dl class="tb-chiffres">
        <div><dt>Solde au 1<sup>er</sup> ${MOIS[Number(debut.slice(5, 7)) - 1]}</dt><dd class="montant">${euros(pr.solde_debut)}</dd></div>
        ${prevu ? "" : `<div><dt>Mouvements enregistrés</dt><dd class="montant ${signeClasse(pr.enregistre)}">${euros(pr.enregistre, { signe: true })}</dd></div>`}
        <div><dt>Revenus à venir</dt><dd class="montant revenu">${euros(pr.revenus_a_venir, { signe: true })}</dd></div>
        <div><dt>Charges à prélever</dt><dd class="montant">${euros(-pr.charges_a_venir, { signe: true })}</dd></div>
        <div><dt>Débits différés des cartes</dt><dd class="montant">${euros(-pr.debits_a_venir, { signe: true })}</dd></div>
        ${pr.budgets_a_venir ? `<div><dt>${prevu ? "Dépenses courantes prévues" : "Reste des budgets du mois"}</dt><dd class="montant">${euros(-pr.budgets_a_venir, { signe: true })}</dd></div>` : ""}
        <div class="tb-fort"><dt>Solde en fin de mois</dt><dd class="montant ${signeClasse(pr.fin_de_mois)}">${euros(pr.fin_de_mois)}</dd></div>
        <div class="tb-fort ${sousDecouvert ? "tb-alerte" : ""}"><dt>Point bas</dt>
          <dd><span class="montant">${euros(pr.point_bas)}</span> <small>le ${jourLong(pr.point_bas_le)}</small></dd></div>
      </dl>
    </div>
    ${sousDecouvert ? `<p class="tb-attention">${icone("warning")}Le solde passerait sous le découvert autorisé (${euros(-pr.decouvert)}).</p>` : ""}
    ${pr.sans_jour.length ? `<p class="tb-attention">${icone("warning")}Sans jour de prélèvement, donc comptées au dernier jour du mois : ${
  pr.sans_jour.map(echapper).join(", ")}.</p>` : ""}
    ${aVenir}`;
}

// « À venir » : replié d'origine (le Calendrier montre la même chose), et sa liste n'est écrite qu'à l'ouverture. Ouvert ou fermé
// se retient dans ce navigateur.
const A_VENIR = "pecule-tb-a-venir";
const ouvertAVenir = () => { try { return localStorage.getItem(A_VENIR) === "1"; } catch { return false; } };
const GENRES_A_VENIR = { revenu: "Revenu", charge: "Charge", debit_differe: "Débit carte" };
function brancherAVenir(corps, pr) {
  const volet = corps.querySelector("#tb-volet-a-venir");
  if (!volet) return;
  const remplir = () => {
    if (!volet.open || volet.querySelector("ul")) return;
    volet.insertAdjacentHTML("beforeend", `<ul class="tb-a-venir" id="tb-a-venir">${pr.a_venir.map((a) => `<li>
        <span class="tb-date">${jourLong(a.date)}</span>
        <span class="tb-lib">${echapper(a.libelle)}<small>${GENRES_A_VENIR[a.genre]}</small></span>
        <b class="montant ${a.genre === "revenu" ? "revenu" : ""}">${euros(a.genre === "revenu" ? a.montant : -a.montant, { signe: true })}</b>
      </li>`).join("")}</ul>`);
  };
  remplir();
  volet.addEventListener("toggle", () => {
    remplir();
    try { localStorage.setItem(A_VENIR, volet.open ? "1" : "0"); } catch { /* sans stockage : replié à chaque fois */ }
  });
}

function graphiqueProjection(pr, { anDernier = true } = {}) {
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
  const base = G.base(p);
  const an = anDernier && pr.an_dernier ? pr.jours.map((j, i) => pr.an_dernier.soldes[i] ?? null) : null;
  const noms = [...(dernierReel > 0 ? ["Réel"] : []), ...(pr.statut === "réalisé" ? [] : ["Projeté"]), ...(an ? [AN_DERNIER] : [])];
  G.monter(el, {
    ...base,
    legend: { ...(base.legend || {}), data: noms },
    xAxis: G.axeCategories(p, jours),
    yAxis: G.axeEuros(p),
    tooltip: G.bulleEuros(p, { titre: (j) => `${j} ${mois}` }),
    // Un mois passé n'a que du réel, un mois à venir que du projeté : la légende ne garde que ce qui est tracé.
    series: [
      { ...G.courbe(p.accent, reel, { nom: "Réel" }),
        markLine: { silent: true, symbol: "none", data: lignes } },
      { ...G.courbe(p.accent, projete, { nom: "Projeté", pointille: true }),
        markPoint: bas < 0 ? undefined : { symbol: "circle", symbolSize: 9, itemStyle: { color: p.surface, borderColor: p.bad, borderWidth: 2 },
          label: { show: false }, data: [{ coord: [bas, pr.point_bas], name: "Point bas" }] } },
      ...(an ? [{ ...courbeAnDernier(p, an), showSymbol: false }] : []),
    ],
  });
}

function brancherRapprochement(conteneur, comptes, adresse, lus, recharger) {
  const corps = conteneur.querySelector("#tb-rapp-corps");
  corps.addEventListener("change", async (e) => {
    if (e.target.name !== "compte") return;
    try {
      const r = await api.get(`/api/rapprochement?compte=${encodeURIComponent(e.target.value)}`);
      corps.innerHTML = carteRapprochement(r, comptes, adresse, lus);
    } catch (err) {
      api.toast(err.message, "erreur");
    }
  });
  // « Valider » : le solde théorique affiché (calculé avec le solde de départ enregistré) devient celui du relevé
  corps.addEventListener("click", async (e) => {
    const caler = e.target.closest("[data-caler]");
    if (caler) {
      const { caler: depart, releve } = caler.dataset;
      try {
        await api.put("/api/rapprochement", { compte: caler.form.elements.compte.value, solde_depart: Number(depart),
          solde_releve: releve === "" ? null : Number(releve) });
        api.toast("Le journal est calé sur la banque.", "ok");
        await recharger();
      } catch (err) {
        api.toast(err.message, "erreur");
      }
      return;
    }
    const b = e.target.closest("[data-valider]");
    if (!b) return;
    const champs = b.form.elements;
    champs.solde_depart.value = champs.solde_depart.defaultValue;
    champs.solde_releve.value = pourChamp(Number(b.dataset.valider));
    b.form.requestSubmit();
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

// ------------------------------------------------------------------ flèches ‹ › des tuiles qui glissent de mois en mois
const cle = (a, m) => `${a}-${String(m).padStart(2, "0")}`;
function decaler(texte, n) {
  const total = Number(texte.slice(0, 4)) * 12 + Number(texte.slice(5, 7)) - 1 + n;
  return cle(Math.floor(total / 12), (total % 12) + 1);
}
const moisCourant = () => { const t = new Date(); return cle(t.getFullYear(), t.getMonth() + 1); };
const nomMois = (texte) => `${MOIS[Number(texte.slice(5, 7)) - 1]} ${texte.slice(0, 4)}`;

// « Tout synchroniser » : les tuiles qui glissent se suivent (une flèche, un glissement du doigt ou « Aujourd'hui »
// les fait toutes changer de mois). Retenu dans ce navigateur seulement.
const LIEES = "pecule-tb-lie";
const lie = () => { try { return localStorage.getItem(LIEES) === "1"; } catch { return false; } };
const TUILES_NAV = new Set();   // les corps des tuiles qui glissent : corps._aller(n), corps._vers(cle), corps._bornes
function vivantes() {
  for (const c of TUILES_NAV) if (!c.isConnected) TUILES_NAV.delete(c);
  return [...TUILES_NAV];
}
function piloter(corps, n) {
  const cibles = lie() ? vivantes() : [corps];
  for (const c of cibles) {
    const b = c._bornes || {};
    if (n === 0 || (n < 0 && b.precedent) || (n > 0 && b.suivant)) c._aller(n);
  }
}
function peindreLien() {
  for (const c of vivantes()) {
    const b = c.closest(".carte-cadre")?.querySelector(".tb-nav-lien");
    if (b) { b.setAttribute("aria-pressed", String(lie())); b.title = lie() ? "Tuiles synchronisées : elles changent de mois ensemble" : "Tout synchroniser"; }
  }
}
/** Envoie les tuiles au mois `cle` (AAAA-MM) : la projection seule, ou toutes si elles sont synchronisées. */
export function allerAuMois(cle) {
  const cibles = vivantes().filter((c) => lie() || c._genre === "projection");
  cibles.forEach((c) => c._vers?.(cle));
  return cibles.length > 0;
}

// Glisser du doigt sur la tuile, comme les flèches : vers la gauche, le mois suivant ; vers la droite, le précédent.
function brancherGlisser(corps) {
  if (corps._glisser) return;
  corps._glisser = true;
  let x0 = null, y0 = 0;
  corps.addEventListener("touchstart", (e) => {
    if (e.touches.length !== 1 || e.target.closest("input, select, textarea, dialog")) { x0 = null; return; }
    x0 = e.touches[0].clientX; y0 = e.touches[0].clientY;
  }, { passive: true });
  corps.addEventListener("touchend", (e) => {
    if (x0 === null) return;
    const t = e.changedTouches[0];
    const dx = t.clientX - x0, dy = t.clientY - y0;
    x0 = null;
    if (Math.abs(dx) > 50 && Math.abs(dy) < 40 && !corps.closest(".tb-edition, .vue-edition")) piloter(corps, dx < 0 ? 1 : -1);
  }, { passive: true });
}

/** Met (ou remet) les flèches dans le titre de la tuile : `aller(n)` est appelé avec -1, +1 ou 0 (aujourd'hui). */
function navigation(corps, { libelle, precedent, suivant, retour = null }, aller, { genre = "fenetre", vers = null } = {}) {
  const titre = corps.closest(".carte-cadre")?.querySelector("h2");
  if (!titre) return;
  titre.classList.add("tb-titre-nav");
  let nav = titre.querySelector(".tb-nav");
  if (!nav) {
    titre.innerHTML = `<span class="tb-titre-texte">${titre.innerHTML}</span><span class="tb-nav">
      <button type="button" class="tb-nav-btn" data-nav="-1" aria-label="Mois précédent">${icone("left")}</button>
      <span class="tb-nav-libelle" aria-live="polite"></span>
      <button type="button" class="tb-nav-btn" data-nav="1" aria-label="Mois suivant">${icone("right")}</button>
      <button type="button" class="tb-nav-lien" data-lien aria-pressed="false" aria-label="Tout synchroniser">${icone("link")}</button>
      <button type="button" class="tb-nav-retour" data-nav="0" hidden>Aujourd'hui</button></span>`;
    nav = titre.querySelector(".tb-nav");
  }
  nav.querySelector(".tb-nav-libelle").textContent = libelle;
  nav.querySelector("[data-nav='-1']").disabled = !precedent;
  nav.querySelector("[data-nav='1']").disabled = !suivant;
  nav.querySelector("[data-nav='0']").hidden = !retour;
  Object.assign(corps, { _aller: aller, _vers: vers, _genre: genre, _bornes: { precedent, suivant } });
  TUILES_NAV.add(corps);
  brancherGlisser(corps);
  peindreLien();
  nav.onclick = (e) => {
    if (e.target.closest("[data-lien]")) {
      try { localStorage.setItem(LIEES, lie() ? "0" : "1"); } catch { /* sans stockage : pas de synchronisation */ }
      peindreLien();
      return;
    }
    const b = e.target.closest("button[data-nav]");
    if (b && !b.disabled) piloter(corps, Number(b.dataset.nav));
  };
}

// Les douze mois finissant à `fin` : par défaut ceux de l'année choisie (projetés après le mois en cours).
function finParDefaut(ctx) {
  const limite = decaler(moisCourant(), 12);
  const fin = cle(ctx.annee, 12);
  return fin > limite ? limite : fin;
}
const fenetre = (ctx, fin) => ctx.charger(`/api/tableau-de-bord/fenetre?fin=${fin}`);
const libelleFenetre = (f) => {
  const a = f.mois[0], b = f.mois[f.mois.length - 1];
  return a.annee === b.annee ? `${MOIS_COURTS[a.mois - 1]} – ${MOIS_COURTS[b.mois - 1]} ${b.annee}`
    : `${MOIS_COURTS[a.mois - 1]} ${a.annee} – ${MOIS_COURTS[b.mois - 1]} ${b.annee}`;
};

/** Une tuile annuelle qui glisse : dessine la fenêtre, puis la redessine à chaque flèche. */
async function tuileGlissante(corps, ctx, dessiner) {
  const depart = finParDefaut(ctx);
  let fin = depart;
  const montrer = async () => {
    // Les flèches d'abord (désactivées le temps du chargement) : la tuile ne change plus de hauteur ensuite.
    const debut = decaler(fin, -11);
    const vers = (c) => { if (c < decaler(fin, -11) || c > fin) { fin = c; montrer(); } };
    navigation(corps, { libelle: libelleFenetre({ mois: [debut, fin].map((x) => ({ annee: Number(x.slice(0, 4)),
      mois: Number(x.slice(5, 7)) })) }), precedent: false, suivant: false, retour: fin !== depart }, () => {}, { vers });
    let f;
    try {
      f = await fenetre(ctx, fin);
    } catch {
      return;
    }
    navigation(corps, { libelle: libelleFenetre(f), precedent: f.precedent, suivant: f.suivant, retour: fin !== depart },
      (n) => { fin = n === 0 ? depart : decaler(fin, n); montrer(); }, { vers });
    dessiner(f);
  };
  await montrer();
}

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
        <b>charges fixes</b> sont le coût annuel des charges récurrentes ; le <b>reste à vivre</b> compte, pour l'année
        en cours, les revenus reçus et ceux encore attendus jusqu'en décembre, et divise par douze.</p>
        <p>Le <b>taux d'épargne</b> est la part des revenus que vous n'avez pas consommée : ce qui est resté sur le compte
        et ce que vous avez versé sur vos livrets (catégories de nature Épargne). Un retrait d'un livret n'est pas un
        revenu. Tant qu'un mois n'est pas entièrement relevé, le taux est <b>prévu</b> : il ajoute les revenus et les
        charges encore attendus et le reste des budgets.</p>`)}`;
  },
});

enregistrer({
  id: "douze-mois", titre: "Les douze mois", page: "tableau-de-bord", largeur: "deux-tiers",
  async afficher(corps, ctx) {
    const d = await donnees(ctx);
    corps.innerHTML = `${tableauMois(d.douze_mois, d.compte, { aVenir: ctx.reglages?.a_venir !== "masquer" })}
      ${lire(`<p>Revenus, dépenses, solde et taux d'épargne : vision budget, comme les indicateurs. Un mois pas encore
        entièrement relevé montre en vert ce qui est encore attendu (revenus ; charges et reste des budgets), le solde où
        il finirait et son taux d'épargne <b>prévu</b>. La roue crantée les masque. Le <b>solde du compte</b>
        est la vision trésorerie : tous les mouvements du compte suivi, budget ou non, les achats carte à leur date
        de règlement. Les deux ne se recoupent pas, et c'est voulu.</p>`)}`;
  },
});

enregistrer({
  id: "rapprochement", titre: "Rapprochement bancaire", page: "tableau-de-bord", largeur: "tiers",
  async afficher(corps, ctx) {
    const d = await donnees(ctx);
    corps.innerHTML = `<div id="tb-rapp-corps">${carteRapprochement(d.rapprochement, d.comptes, d.adresse_banque, d.soldes_banque)}</div>
      ${lire(d.rapprochement.banque ? `<p>Ta banque est reliée : son solde fait foi partout dans Pécule, et il n'y a <b>plus rien à valider</b>.
        Cette tuile vérifie seulement que le journal arrive au même chiffre, toutes ses lignes comprises, pointées ou non. Une
        opération datée de demain n'y compte pas encore, comme à la banque.</p>
        <p>Un <b>écart</b> dit qu'une ligne manque ou compte deux fois. « Caler sur la banque » corrige le point de départ du journal quand
        toutes les lignes sont bonnes. Avec « Les relevés d'abord » (<a href="#/reglages?section=banque">Réglages</a>), la saisie du
        solde du relevé revient.</p>` : `<p>Il porte sur <b>tout le journal</b>, pas sur l'année. Le solde de départ, plus les revenus pointés, moins
        les dépenses pointées, doit redonner le solde affiché par la banque : l'<b>écart</b> doit être nul. Sinon, une
        ligne pointée est fausse ou manque. Si le solde théorique est bien celui de ta banque, <b>Valider</b> le reprend
        comme solde du relevé, sans le retaper. <b>Ma banque</b> ouvre son site dans ton navigateur ; l'adresse se change dans
        <a href="#/reglages?section=logo">Réglages → Logo et site de la banque</a>.</p>`)}`;
    brancherRapprochement(corps, d.comptes, d.adresse_banque, d.soldes_banque, ctx.recharger);
  },
});

enregistrer({
  id: "flux-compte", titre: "Revenus, dépenses et solde du compte", page: "tableau-de-bord", largeur: "tiers",
  async afficher(corps, ctx) {
    const d = await donnees(ctx);
    corps.innerHTML = `<div class="tb-graphique" id="tb-g-flux" role="img" aria-label="Revenus et dépenses par mois, solde du compte"></div>
      ${lire(`<p>Ce qui entre et ce qui sort chaque mois, avec au-dessus le solde du compte en fin de mois (sa propre échelle).</p>
        <p>Les <b>revenus à venir</b> (en vert, sur les revenus) sont les revenus récurrents encore attendus : ceux qui
        tombent après le dernier relevé, jusqu'au mois en cours, salaires irréguliers compris. En pointillé, le
        <b>solde projeté</b> en fin de mois, comme la Projection du mois. La roue crantée de la tuile les masque.</p>
        <p>Les flèches ‹ › font glisser les douze mois d'un mois : vers le passé, ou jusqu'à douze mois devant. Les mois
        à venir (bande « Prévision », barres estompées) sont projetés comme la Projection du mois : revenus récurrents,
        charges et budgets de la Prévision.</p>
        <p>En gris, le <b>solde il y a un an</b> : le même mois un an plus tôt, quand le journal remonte jusque-là. Sur
        téléphone, glisse du doigt sur la tuile pour changer de mois ; le bouton ${icone("link")} synchronise les tuiles qui
        glissent (elles changent alors de mois ensemble).</p>`)}`;
    const aVenir = ctx.reglages?.a_venir !== "masquer";
    const anDernier = ctx.reglages?.an_dernier !== "masquer";
    await tuileGlissante(corps, ctx, (f) => graphiqueFlux(remplacer(corps, "#tb-g-flux"), f, { aVenir, anDernier }))
      .catch(() => graphiqueFlux(corps.querySelector("#tb-g-flux"), d.douze_mois, { aVenir }));
  },
});

enregistrer({
  id: "excedent", titre: "Excédent ou déficit", page: "tableau-de-bord", largeur: "tiers",
  async afficher(corps, ctx) {
    const d = await donnees(ctx);
    corps.innerHTML = `<div class="tb-graphique" id="tb-g-solde" role="img" aria-label="Solde de chaque mois"></div>
      ${lire(`<p>L'excédent (en bleu, au-dessus de zéro) ou le déficit (en orange, en dessous) de chaque mois. En vert
        derrière (ou devant s'il est plus petit), où le mois en cours <b>finirait</b> avec ce qui est encore attendu :
        revenus, charges et reste des budgets.</p>
        <p>Les flèches ‹ › font glisser les douze mois d'un mois ; les mois à venir (bande « Prévision ») sont projetés :
        revenus récurrents moins charges et budgets de la Prévision.</p>
        <p>Les points gris : le même mois <b>il y a un an</b>, pour comparer. Le bouton ${icone("link")} synchronise les
        tuiles qui glissent.</p>`)}`;
    const aVenir = ctx.reglages?.a_venir !== "masquer";
    const anDernier = ctx.reglages?.an_dernier !== "masquer";
    await tuileGlissante(corps, ctx, (f) => graphiqueExcedent(remplacer(corps, "#tb-g-solde"), f, { aVenir, anDernier }))
      .catch(() => graphiqueExcedent(corps.querySelector("#tb-g-solde"), d.douze_mois, { aVenir }));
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
    corps.closest(".carte-cadre").id = "tb-projection";
    const aide = lire(`<p>Jour par jour, le solde du compte suivi jusqu'à la fin du mois. Il est <b>réel</b> jusqu'au
        dernier relevé de ce compte, pas jusqu'à aujourd'hui : un prélèvement déjà passé mais pas encore importé reste
        projeté. Au-delà, on ajoute les revenus récurrents attendus, les charges cochées Projection, les crédits qu'aucune
        charge ne paie, les débits différés des cartes et ce qu'il <b>reste des budgets</b> du mois (le budget de la
        Prévision moins ce qui est déjà dépensé). Le <b>point bas</b> est le moment le plus serré du mois.</p>
        <p>Un prélèvement ou un salaire <b>en avance</b> n'est pas compté deux fois ; <b>en retard</b>, il reste attendu
        jusqu'à dix jours après sa date (Pécule le reconnaît à son libellé bancaire).</p>
        <p>Les flèches ‹ › changent de mois. Un mois passé est tout réel. Un mois à venir (jusqu'à douze mois devant)
        part du solde prévu en fin du mois d'avant et compte les budgets de la Prévision en entier, répartis jour par
        jour.</p>
        <p>En gris, le solde réel du même mois <b>il y a un an</b>, jour par jour (la roue crantée le masque). Sur
        téléphone, glisse du doigt sur la tuile pour changer de mois. Le bouton ${icone("link")} fait changer de mois
        ensemble la projection et les tuiles annuelles.</p>
        <p>Si le solde projeté passe sous zéro dans les douze mois, un bandeau le dit en haut du Tableau de bord ;
        « Voir » amène la projection sur ce mois.</p>
        <p>Le <b>reste à vivre ce mois-ci</b> en découle : le solde en fin de mois moins le solde que tu veux garder sur
        le compte (« Modifier » dans sa carte, ou Réglages → Hypothèses), et par jour d'ici la fin du mois. Comme la
        projection, il est daté du dernier relevé importé.</p>`);
    const dessiner = (pr) => {
      corps.innerHTML = `${carteProjection(pr)}${aide}`;
      if (pr) brancherAVenir(corps, pr);
      graphiqueProjection(pr, { anDernier: ctx.reglages?.an_dernier !== "masquer" });
    };
    const courant = d.projection;
    if (!courant) return dessiner(null);
    const ici = courant.debut.slice(0, 7);
    let mois = ici;
    const montrer = async () => {
      let pr = courant;
      if (mois !== ici) {
        try {
          pr = await ctx.charger(`/api/tableau-de-bord/projection?mois=${mois}`);
        } catch {
          mois = ici;
          pr = courant;
        }
      }
      navigation(corps, { libelle: nomMois(mois), precedent: pr.precedent, suivant: pr.suivant, retour: mois !== ici },
        (n) => { mois = n === 0 ? ici : decaler(mois, n); montrer(); },
        { genre: "projection", vers: (c) => { mois = c; montrer(); corps.closest(".tuile, .carte-cadre")?.scrollIntoView({ block: "start", behavior: "smooth" }); } });
      dessiner(pr);
    };
    await montrer();
  },
});

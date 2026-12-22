// Le bilan de l'année : une page à lire et à imprimer. Les barres sont en HTML (pas de graphique) pour sortir nettes sur
// le papier ; l'impression garde des couleurs claires même en thème sombre (app.css, @media print).
import * as api from "../api.js";
import { MOIS, dateCourte, echapper, euros } from "../format.js";
import { icone } from "../icones.js";

const POURCENT = new Intl.NumberFormat("fr-FR", { style: "percent", maximumFractionDigits: 1 });
const pourcent = (x) => (x === null || x === undefined ? "–" : POURCENT.format(x));
const rond = (v, options) => euros(v, { centimes: false, ...options });
const majuscule = (t) => t[0].toUpperCase() + t.slice(1);

/** L'écart avec l'année d'avant : en couleur quand il est bon (`bon` : 1 si une hausse est une
 * bonne nouvelle, -1 si c'en est une mauvaise, 0 si elle n'est ni l'un ni l'autre). */
function ecart(v, bon) {
  if (v === null || v === undefined) return "–";
  const classe = v * bon === 0 ? "" : v * bon > 0 ? "ba-bon" : "ba-mauvais";
  return `<span class="montant ${classe}">${rond(v, { signe: true })}</span>`;
}

function phrase(b) {
  const c = b.chiffres;
  const quand = b.complet ? `En ${b.annee}` : `De janvier à ${MOIS[Number(b.au.slice(5, 7)) - 1]} ${b.annee}`;
  const garde = c.revenus - c.retire - (c.depenses - c.verse);
  const fin = garde >= 0 ? `et mis de côté <b class="montant">${rond(garde)}</b>${c.taux_epargne === null ? "" : `, soit ${pourcent(c.taux_epargne)} de vos revenus`}`
    : `soit <b class="montant">${rond(-garde)}</b> de plus que vos revenus`;
  return `<p class="ba-phrase">${quand}, vous avez reçu <b class="montant">${rond(c.revenus - c.retire)}</b>, dépensé
    <b class="montant">${rond(c.depenses - c.verse)}</b> ${fin}.</p>`;
}

function tuiles(b) {
  const c = b.chiffres;
  const a = b.avant;
  const note = (cle, texte) => (a ? `${b.annee - 1} : ${texte(a[cle])}` : "");
  const tuile = (titre, valeur, ...notes) => `<div class="tb-tuile"><span class="tb-titre">${titre}</span><b class="tb-valeur">${valeur}</b>
    ${notes.filter(Boolean).map((n) => `<small>${n}</small>`).join("")}</div>`;
  return `<section class="tb-tuiles" id="ba-tuiles" aria-label="Les chiffres de l'année">
    ${tuile("Revenus", `<span class="montant">${rond(c.revenus)}</span>`, `${rond(c.revenus_par_mois)} par mois`, note("revenus", rond))}
    ${tuile("Dépenses", `<span class="montant">${rond(c.depenses)}</span>`, `${rond(c.depenses_par_mois)} par mois`, c.verse ? `dont ${rond(c.verse)} versés sur l'épargne` : "", note("depenses", rond))}
    ${tuile("Solde", `<span class="montant">${rond(c.solde, { signe: true })}</span>`, "revenus moins dépenses", note("solde", (v) => rond(v, { signe: true })))}
    ${tuile("Taux d'épargne", pourcent(c.taux_epargne), "ce qui n'a pas été dépensé", note("taux_epargne", pourcent))}</section>`;
}

function lesMois(b) {
  const plus = Math.max(...b.mois.map((m) => Math.max(m.revenus, m.depenses)), 1);
  const barre = (v, classe) => `<i class="${classe}" style="width:${(100 * v / plus).toFixed(1)}%"></i>`;
  const repere = (m) => (m.mois === b.meilleur ? '<span class="tag">le meilleur</span>' : m.mois === b.pire ? '<span class="tag">le plus serré</span>'
    : m.complet ? "" : '<span class="tag">en cours</span>');
  return `<section class="card tb-carte ba-carte ba-large"><h2>Mois par mois</h2>
    <ul class="lg-legende"><li><span class="lg-pastille ba-revenus"></span>Revenus</li><li><span class="lg-pastille ba-depenses"></span>Dépenses</li></ul>
    <div class="cp-defile"><table class="table ba-table" id="ba-mois"><thead><tr><th scope="col">Mois</th><th scope="col" class="ba-col-barres"></th>
      <th scope="col" class="num">Revenus</th><th scope="col" class="num">Dépenses</th><th scope="col" class="num">Solde</th></tr></thead><tbody>
      ${b.mois.map((m) => `<tr><th scope="row">${majuscule(MOIS[Number(m.mois.slice(5, 7)) - 1])} ${repere(m)}</th>
        <td class="ba-col-barres"><span class="ba-barres" aria-hidden="true">${barre(m.revenus, "ba-revenus")}${barre(m.depenses, "ba-depenses")}</span></td>
        <td class="num montant">${rond(m.revenus)}</td><td class="num montant">${rond(m.depenses)}</td>
        <td class="num montant">${rond(m.solde, { signe: true })}</td></tr>`).join("")}</tbody></table></div></section>`;
}

function categories(titre, lignes, b, bon, id) {
  if (!lignes.length) return "";
  const plus = Math.max(...lignes.map((l) => l.montant), 1);
  return `<section class="card tb-carte ba-carte"><h2>${titre}</h2><div class="cp-defile"><table class="table ba-table" id="${id}"><thead><tr>
      <th scope="col">Catégorie</th><th scope="col" class="num">Montant</th><th scope="col" class="num ba-part">Part</th>
      <th scope="col" class="num ba-part">Par mois</th>${b.avant ? `<th scope="col" class="num">Face à ${b.annee - 1}</th>` : ""}</tr></thead><tbody>
    ${lignes.map((l) => `<tr><th scope="row">${echapper(l.categorie)}<span class="ba-trait" aria-hidden="true"><i class="${bon > 0 ? "ba-revenus" : "ba-depenses"}" style="width:${(100 * l.montant / plus).toFixed(1)}%"></i></span></th>
      <td class="num montant">${rond(l.montant)}</td><td class="num ba-part">${pourcent(l.part)}</td><td class="num montant ba-part">${rond(l.par_mois)}</td>
      ${b.avant ? `<td class="num">${ecart(l.ecart, l.epargne ? 0 : bon)}</td>` : ""}</tr>`).join("")}</tbody></table></div></section>`;
}

function natures(b) {
  return `<section class="card tb-carte ba-carte"><h2>Besoins, envies, épargne</h2><table class="table ba-table" id="ba-natures"><thead><tr><th scope="col">Nature</th>
      <th scope="col" class="num">Montant</th><th scope="col" class="num">Part</th><th scope="col" class="num">Repère</th></tr></thead><tbody>
    ${b.natures.filter((n) => n.cible !== null || n.montant).map((n) => `<tr><th scope="row">${echapper(n.nature)}</th><td class="num montant">${rond(n.montant)}</td>
      <td class="num">${pourcent(n.part)}</td><td class="num">${n.cible === null ? "–" : pourcent(n.cible)}</td></tr>`).join("")}</tbody></table></section>`;
}

function grosses(b) {
  if (!b.plus_grosses.length) return "";
  return `<section class="card tb-carte ba-carte"><h2>Les plus gros achats</h2><p class="ba-note">Sans les charges ni l'épargne.</p>
    <table class="table ba-table" id="ba-grosses"><tbody>${b.plus_grosses.map((o) => `<tr><td>${dateCourte(o.date).slice(0, 5)}</td>
      <th scope="row">${echapper(o.libelle)}<small>${echapper(o.categorie)}${o.fois > 1 ? `, en ${o.fois} fois` : ""}</small></th><td class="num montant">${rond(o.montant)}</td></tr>`).join("")}</tbody></table></section>`;
}

function prelevements(b) {
  if (!b.prelevements.length) return "";
  return `<section class="card tb-carte ba-carte"><h2>Les prélèvements qui ont bougé</h2><table class="table ba-table" id="ba-prelevements"><thead><tr>
      <th scope="col">Charge</th><th scope="col" class="num">Avant</th><th scope="col" class="num">Maintenant</th><th scope="col" class="num">Écart</th></tr></thead><tbody>
    ${b.prelevements.map((p) => `<tr><th scope="row">${echapper(p.libelle)}<small>depuis le ${dateCourte(p.depuis)}</small></th>
      <td class="num montant">${euros(p.avant)}</td><td class="num montant">${euros(p.apres)}</td>
      <td class="num"><span class="montant ${p.ecart > 0 ? "ba-mauvais" : "ba-bon"}">${euros(p.ecart, { signe: true })}</span></td></tr>`).join("")}</tbody></table></section>`;
}

function patrimoine(b) {
  const p = b.patrimoine;
  if (!p) return "";
  const lignes = [["comptes", "Comptes"], ["livrets", "Livrets"], ["biens", "Biens"], ["dettes", "Dettes"], ["net", "Patrimoine net"]]
    .filter(([cle]) => cle === "net" || p.debut[cle] || p.fin[cle]);
  return `<section class="card tb-carte ba-carte"><h2>Le patrimoine</h2><table class="table ba-table" id="ba-patrimoine"><thead><tr><th scope="col"></th>
      <th scope="col" class="num">${dateCourte(p.debut.date)}</th><th scope="col" class="num">${dateCourte(p.fin.date)}</th><th scope="col" class="num">Écart</th></tr></thead><tbody>
    ${lignes.map(([cle, nom]) => `<tr${cle === "net" ? ' class="ba-total"' : ""}><th scope="row">${nom}</th><td class="num montant">${rond(p.debut[cle])}</td>
      <td class="num montant">${rond(p.fin[cle])}</td><td class="num">${ecart(p.fin[cle] - p.debut[cle], cle === "dettes" ? -1 : 1)}</td></tr>`).join("")}</tbody></table></section>`;
}

function credits(b) {
  const c = b.credits;
  if (!c || !c.lignes.length) return "";
  return `<section class="card tb-carte ba-carte"><h2>Les crédits</h2><table class="table ba-table" id="ba-credits"><thead><tr><th scope="col">Crédit</th>
      <th scope="col" class="num">Payé en ${b.annee}</th><th scope="col" class="num">Reste aujourd'hui</th></tr></thead><tbody>
    ${c.lignes.map((l) => `<tr><th scope="row">${echapper(l.nom)}<small>${l.echeances ? `${l.echeances} échéance${l.echeances > 1 ? "s" : ""}` : "aucune échéance retrouvée au journal"}${l.anticipe ? `, dont ${rond(l.anticipe)} en avance` : ""}</small></th>
      <td class="num montant">${rond(l.paye)}</td><td class="num montant">${rond(l.restant)}</td></tr>`).join("")}
    <tr class="ba-total"><th scope="row">Tous les crédits</th><td class="num montant">${rond(c.paye)}</td><td class="num montant">${rond(c.restant)}</td></tr></tbody></table></section>`;
}

export async function afficher(conteneur, parametres) {
  const demandee = Number(parametres.query.get("annee")) || parametres.annee;
  const b = await api.get(`/api/bilan-annuel?annee=${demandee}`);
  const aller = (cible, nom, titre) => (b.annees.includes(cible)
    ? `<a class="btn btn-ghost btn-icone" href="#/bilan-annee?annee=${cible}" title="${titre}">${icone(nom, titre)}</a>`
    : `<button type="button" class="btn btn-ghost btn-icone" disabled title="${titre}">${icone(nom, titre)}</button>`);
  const tete = (sous) => `<div class="head"><div><h1>Bilan de l'année ${b.annee}</h1><div class="head-sub">${sous}</div></div>
      <div class="head-tools ba-outils">${aller(b.annee - 1, "left", "Année précédente")}${aller(b.annee + 1, "right", "Année suivante")}
        <a class="btn" href="#/bilan">Bilan du mois</a>
        ${b.mois.length ? `<button type="button" class="btn btn-primary" id="ba-imprimer">${icone("print")}Imprimer</button>` : ""}</div></div>`;
  if (!b.mois.length) {
    conteneur.innerHTML = `<div class="ba-page">${tete("")}<p class="msg">Aucune opération en ${b.annee}.</p></div>`;
    return;
  }
  const sous = [b.complet ? "L'année entière" : `Au relevé du ${dateCourte(b.au)}`,
    b.comparaison ? `comparée à ${b.comparaison.annee}${b.complet ? "" : ` à la même date (${dateCourte(b.comparaison.au)})`}`
      : `pas de comparaison : le journal n'a pas ${b.annee - 1} en entier`].join(", ");
  conteneur.innerHTML = `<div class="ba-page">${tete(`${sous}.`)}${phrase(b)}${tuiles(b)}
    <div class="ba-grille">${lesMois(b)}${categories("Où est parti l'argent", b.depenses, b, -1, "ba-depenses")}
      ${categories("D'où il est venu", b.revenus, b, 1, "ba-revenus")}${natures(b)}${grosses(b)}${prelevements(b)}${patrimoine(b)}${credits(b)}</div>
    <p class="ba-pied">Vision budget : sans les opérations hors budget, ni les virements entre vos comptes.</p></div>`;
  conteneur.querySelector("#ba-imprimer").addEventListener("click", () => window.print());
}

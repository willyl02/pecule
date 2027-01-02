// Crédits (0.11.0, rubriques en 0.12.0). La synthèse (page « credits ») résume tous les crédits : ses cartes (Mes
// crédits, la répartition par type, la frise), une carte par rubrique et le tableau de tous les crédits. Trois pages
// détaillent chacune une rubrique : l'immobilier, les crédits à la consommation de la banque, les organismes de crédit
// et cartes de magasin. Chaque crédit a ses chiffres (restant dû estimé aujourd'hui, mensualité, taux, fin), la courbe
// de ce qu'il reste à rembourser, ses échéances retrouvées dans le journal et tout son contrat. Un fichier .json les
// importe d'un coup (réimporter met à jour, sans doublon). Chaque crédit note ses remboursements anticipés (0.13.0) :
// l'échéancier en tient compte (durée ou mensualité réduite) et l'opération est guettée aux imports. Une réserve
// (crédit renouvelable, carte) a sa barre « remboursé » et son bouton « J'utilise ma réserve » (0.14.0).
import * as api from "../api.js";
import * as G from "../graphiques.js";
import { dateCourte, echapper, euros, pourChamp, versCentimes } from "../format.js";
import { icone } from "../icones.js";
import { contexte } from "../cartes/index.js";
import { afficherZone, outilsVue } from "../cartes/vue.js";
import { graphiqueEnsemble, nomMois, tuiles, TYPES } from "../cartes/credits.js";

const echec = (err) => api.toast(err.message, "erreur");
const POURCENT = new Intl.NumberFormat("fr-FR", { style: "percent", minimumFractionDigits: 2, maximumFractionDigits: 2 });
const TITRES_TYPES = {
  immobilier: "Crédits immobiliers", consommation: "Prêts personnels", auto: "Prêts auto et moto",
  travaux: "Prêts travaux", etudes: "Prêts étudiants", renouvelable: "Crédits renouvelables",
  carte: "Cartes de crédit", autre: "Autres crédits",
};
const NOMS_FAMILLES = {
  immobilier: "Crédit immobilier", consommation: "Prêt personnel", auto: "Prêt auto ou moto", travaux: "Prêt travaux",
  etudes: "Prêt étudiant", renouvelable: "Crédit renouvelable", carte: "Carte de crédit", autre: "Autre crédit",
};
/** Les rubriques : leur page, leur titre et ce qu'elles rangent. */
export const RUBRIQUES = {
  immobilier: { page: "credits-immobilier", titre: "Crédits immobiliers", court: "Immobilier", icone: "home",
    texte: "Les prêts de la maison : capital, taux, jusqu'à la dernière échéance." },
  banque: { page: "credits-banque", titre: "Crédits à la consommation de la banque", court: "Conso banque", icone: "bank",
    texte: "Prêts personnels, auto, travaux et crédit renouvelable pris auprès de la banque." },
  organisme: { page: "credits-organismes", titre: "Organismes de crédit et cartes de magasin", court: "Organismes et cartes",
    icone: "store", texte: "Les crédits des organismes spécialisés et les cartes de magasin adossées à un crédit." },
};
const RUBRIQUE_DE_PAGE = Object.fromEntries(Object.entries(RUBRIQUES).map(([k, r]) => [r.page, k]));
const STATUTS = {
  prélevé: ["cr-ok", "check", () => "Échéance du mois prélevée"],
  attendu: ["cr-neutre", "clock", (j) => `Attendue le ${dateCourte(j.attendu_le)}`],
  "à importer": ["cr-neutre", "info", () => "Relevé du mois pas encore importé"],
  "pas vu": ["cr-alerte", "warning", (j) => `Pas vue au journal (attendue le ${dateCourte(j.attendu_le)})`],
  "à raccorder": ["cr-alerte", "warning", () => "À raccorder au journal"],
  soldé: ["cr-ok", "check", (j, c) => (c.calcul.solde_le ? `Soldé le ${dateCourte(c.calcul.solde_le)}` : "Soldé")],
};
const taux = (t) => (t === null || t === undefined ? null : POURCENT.format(t).replace(/\s/g, " "));
const tauxEnTexte = (t) => (t === null || t === undefined ? "" : String(Number((t * 100).toFixed(4))).replace(".", ","));

/** « 1,41 » ou « 1,41 % » → 0.0141 ; vide → null ; illisible → NaN. */
function versTaux(texte) {
  const propre = (texte || "").replace(/[\s%]/g, "").replace(",", ".");
  if (!propre) return null;
  const v = Number(propre);
  return Number.isFinite(v) ? Number((v / 100).toFixed(6)) : NaN;
}

function statut(c) {
  const s = STATUTS[c.journal.statut];
  return s ? `<span class="cr-statut ${s[0]}" data-statut="${echapper(c.journal.statut)}">${icone(s[1])}${echapper(s[2](c.journal, c))}</span>` : "";
}

function chiffre(titre, valeur, note = "") {
  return `<div><dt>${titre}</dt><dd>${valeur}</dd>${note ? `<small>${note}</small>` : ""}</div>`;
}

function chiffres(c) {
  const k = c.calcul;
  const lignes = [chiffre("Restant dû", `<b class="montant">${euros(k.restant_estime)}</b>`,
    c.restant_au && k.restant_estime !== c.restant_du ? `estimé aujourd'hui (<span class="montant">${euros(c.restant_du)}</span> au ${dateCourte(c.restant_au)})`
      : c.restant_au ? `au ${dateCourte(c.restant_au)}` : "")];
  const allegee = !k.par_utilisations && k.mensualite_effective && c.mensualite && k.mensualite_effective !== c.mensualite;
  const mensualite = k.par_utilisations || allegee ? k.mensualite_effective : c.mensualite;
  if (mensualite) {
    lignes.push(chiffre("Mensualité", `<span class="montant">${euros(mensualite)}</span>`, k.par_utilisations ? "achats en plusieurs fois"
      : allegee ? `après remboursement anticipé (<span class="montant">${euros(c.mensualite)}</span> au contrat)` : c.jour ? `le ${c.jour} du mois` : ""));
  }
  const dernier = k.dernier_prelevement;
  if (dernier) {
    lignes.push(chiffre("Dernier prélèvement", `<span class="montant">${euros(dernier.montant)}</span>`, `le ${dateCourte(dernier.date)}, puis soldé`));
  } else if (c.prochain_montant && c.prochaine_date >= aujourdhuiIso() && (k.restant_estime || !c.mensualite)) lignes.push(chiffre("Prochain prélèvement", `<span class="montant">${euros(c.prochain_montant)}</span>`, `le ${dateCourte(c.prochaine_date)}`));
  if (c.taux !== null || c.taeg !== null) {
    lignes.push(chiffre(c.taux !== null ? "Taux nominal" : "TAEG", taux(c.taux ?? c.taeg), c.taux !== null && c.taeg !== null ? `TAEG ${taux(c.taeg)}` : ""));
  }
  if (k.fin_estimee && !dernier) lignes.push(chiffre("Dernière échéance", echapper(nomMois(k.fin_estimee, { long: true })), c.fin && c.fin.slice(0, 7) !== k.fin_estimee ? `la banque annonce ${dateCourte(c.fin)}` : `${k.mois_restants} échéance${k.mois_restants > 1 ? "s" : ""} restante${k.mois_restants > 1 ? "s" : ""}`));
  if (k.interets_restants) lignes.push(chiffre("Intérêts restants", `<span class="montant">${euros(k.interets_restants)}</span>`, `coût restant <span class="montant">${euros(k.cout_restant)}</span>`));
  if (c.plafond !== null) lignes.push(chiffre("Disponible", `<span class="montant">${euros(k.disponible)}</span>`, `sur <span class="montant">${euros(c.plafond)}</span> de plafond`));
  if (c.capital_emprunte) lignes.push(chiffre("Capital emprunté", `<span class="montant">${euros(c.capital_emprunte)}</span>`, c.debut ? `le ${dateCourte(c.debut)}` : ""));
  return `<dl class="cr-chiffres">${lignes.join("")}</dl>`;
}

function uneBarre(c, part, texte, classe = "") {
  const pc = Math.round(part * 100);
  return `<div class="cr-barre${classe}" role="progressbar" aria-valuemin="0" aria-valuemax="100" aria-valuenow="${pc}"
    aria-label="${echapper(c.nom)} : ${pc} %"><span style="width:${pc}%"></span></div><p class="cr-barre-texte">${texte}</p>`;
}

/** Les barres d'un crédit : ce qui est remboursé (en vert) ; pour une réserve, d'abord la part du plafond utilisée. */
function barre(c) {
  const k = c.calcul;
  let html = "";
  if (c.plafond) {
    const part = Math.min(1, k.restant_estime / c.plafond);
    html += uneBarre(c, part, `${Math.round(part * 100)} % du plafond utilisé`, " cr-barre-plafond");
  }
  if (k.progression !== null && (!c.plafond || k.base_remboursement)) {
    const part = Math.max(0, k.progression);
    const sur = c.plafond ? ` sur <span class="montant">${euros(k.base_remboursement)}</span>` : "";
    const depuis = k.depuis ? ` depuis le ${dateCourte(k.depuis)}` : "";
    html += uneBarre(c, part, `${Math.round(part * 100)} % remboursé (<span class="montant">${euros(k.rembourse)}</span>${sur})${depuis}`,
      c.plafond ? " cr-barre-rembourse" : "");
  }
  return html;
}

function avertissements(c) {
  const k = c.calcul;
  const a = [];
  if (k.bloque) a.push("La mensualité ne couvre pas les intérêts du mois : pas de fin en vue à ce rythme.");
  if (k.sans_taux) a.push("Sans taux, la projection ne compte pas d'intérêts : ajoute le taux (ou le TAEG) pour l'affiner.");
  if (k.alerte_disponible) {
    a.push(`Réserve presque épuisée : plus que <b class="montant">${euros(k.disponible)}</b> disponibles (${Math.round(k.part_disponible * 100)} % du plafond).`);
  }
  return a.map((t) => `<p class="cr-avertissement">${icone("warning")}<span>${t}</span></p>`).join("");
}

/** L'anneau d'un crédit amortissable : capital remboursé, intérêts payés (estimés), restant dû, intérêts à venir. */
function anneauCredit(c) {
  const k = c.calcul;
  if (!c.capital_emprunte || c.plafond || k.rembourse === null) return "";
  const parts = partsAnneau(c);
  return `<figure class="cr-anneau-credit" data-anneau="${c.id}">
    <div class="cr-anneau-mini" data-anneau-graphique="${c.id}" role="img" aria-label="${echapper(c.nom)} : capital remboursé et intérêts"></div>
    <ul class="cr-anneau-legende">${parts.map((x) => `<li><span class="cr-pastille" style="--c:${x.couleur}${x.pale ? ";opacity:.4" : ""}"></span>${x.nom}
      <b class="montant">${euros(x.valeur)}</b></li>`).join("")}</ul></figure>`;
}

function partsAnneau(c, p = G.palette()) {
  const k = c.calcul;
  return [
    { nom: "Capital remboursé", valeur: k.rembourse, couleur: p.entree },
    ...(k.interets_payes !== null && k.interets_payes !== undefined ? [{ nom: "Intérêts payés (estimés)", valeur: k.interets_payes, couleur: p.sortie }] : []),
    { nom: "Restant dû", valeur: k.restant_estime, couleur: p.hair },
    ...(k.interets_restants ? [{ nom: "Intérêts à venir", valeur: k.interets_restants, couleur: p.sortie, pale: true }] : []),
  ];
}

function graphiqueAnneau(el, c) {
  const p = G.palette();
  const parts = partsAnneau(c, p);
  G.monter(el, {
    ...G.base(p),
    legend: { show: false },
    tooltip: { trigger: "item", confine: true, backgroundColor: p.surface, borderColor: p.hair, borderWidth: 1,
      padding: [8, 10], textStyle: { color: p.ink, fontFamily: p.police, fontSize: 13 },
      extraCssText: "border-radius:8px;box-shadow:0 8px 24px rgba(0,0,0,.14);",
      formatter: (x) => `<b>${echapper(x.name)}</b> : ${echapper(euros(x.value))} (${Math.round(x.percent)} %)` },
    series: [{ type: "pie", radius: ["62%", "88%"], center: ["50%", "50%"], label: { show: false }, emphasis: { scale: false },
      itemStyle: { borderColor: p.surface, borderWidth: 2, borderRadius: 3 },
      data: parts.filter((x) => x.valeur > 0).map((x) => ({ name: x.nom, value: x.valeur,
        itemStyle: { color: x.couleur, opacity: x.pale ? 0.4 : 1 } })) }],
    graphic: [{ type: "text", left: "center", top: "center", style: { text: `${Math.round(Math.max(0, c.calcul.progression) * 100)} %`,
      fill: p.ink, font: `600 15px ${p.police}`, textAlign: "center" } }],
  });
}

/** Les utilisations d'une réserve sur une frise : ses tirages et ses achats en plusieurs fois, du plus ancien au plus récent. */
function friseUtilisations(c) {
  if (!estReserve(c)) return "";
  const points = [
    ...(c.tirages || []).map((t) => ({ date: t.date, montant: t.montant, nom: "" })),
    ...(c.utilisations || []).filter((u) => u.debut && u.capital_emprunte).map((u) => ({ date: u.debut, montant: u.capital_emprunte, nom: u.nom })),
  ].sort((a, b) => a.date.localeCompare(b.date));
  if (!points.length) return "";
  const total = points.reduce((s, x) => s + x.montant, 0);
  return `<div class="cr-frise-util" data-frise-util="${c.id}"><h4 class="cr-sous-titre">Historique des utilisations
      <small>${points.length} fois, <span class="montant">${euros(total)}</span> en tout</small></h4>
    <ol>${points.map((x) => `<li title="${echapper(x.nom || "Utilisation")}"><span class="cr-frise-util-point" aria-hidden="true"></span>
      <span class="cr-frise-util-date">${dateCourte(x.date)}</span><b class="montant">${euros(x.montant)}</b></li>`).join("")}</ol></div>`;
}

/** Les charges qui paient ce crédit, chacune avec un lien vers la page Charges. */
function chargesLiees(c) {
  if (!c.charges?.length) return "";
  return `<p class="cr-charges">${icone("repeat")}${c.charges.length > 1 ? "Charges" : "Charge"} : ${c.charges.map((x) =>
    `<a href="#/charges?${new URLSearchParams({ texte: x.libelle })}">${echapper(x.libelle)}</a>`).join(", ")}</p>`;
}

function journal(c) {
  const j = c.journal;
  const mot = c.libelle_bancaire || (c.utilisations || []).map((u) => u.libelle_bancaire).find(Boolean) || "";   // une réserve se retrouve par ses achats
  const lien = `#/journal?${new URLSearchParams({ texte: mot, annee: "toutes" })}`;
  let corps = "";
  if (j.nombre) {
    corps = `<p>${j.nombre} échéance${j.nombre > 1 ? "s" : ""} trouvée${j.nombre > 1 ? "s" : ""} au journal avec « ${echapper(mot)} »${
      j.echeances_annee ? ` · cette année : <b class="montant">${euros(j.total_annee)}</b> en ${j.echeances_annee} fois` : ""}.
      <a href="${lien}">Voir au journal</a></p>
      <ul class="cr-paiements">${j.paiements.slice(0, 4).map((p) => `<li><span>${dateCourte(p.date)}</span><span class="cr-libelle">${echapper(p.libelle)}</span>
        <span class="montant">${euros(p.montant)}</span></li>`).join("")}</ul>`;
  } else if (c.libelle_bancaire) {
    corps = `<p>Aucun prélèvement « ${echapper(c.libelle_bancaire)} » au journal depuis un an.</p>`;
  } else if (c.mensualite || c.prochain_montant) {
    corps = "<p>Donne le libellé bancaire du prélèvement (un mot, souvent la référence du prêt) pour retrouver les échéances payées.</p>";
  }
  if (j.suggestions.length) {
    corps += `<div class="cr-suggestions"><p>${icone("search")}Prélèvements du même montant au journal :</p><ul>${j.suggestions.map((s) => `<li>
      <span>${dateCourte(s.date)} · ${echapper(s.libelle)} · <span class="montant">${euros(s.montant)}</span></span>
      <button type="button" class="btn btn-ghost" data-action="raccorder" data-id="${c.id}" data-mot="${echapper(s.mot)}">Raccorder avec « ${echapper(s.mot)} »</button></li>`).join("")}</ul></div>`;
  }
  return corps ? `<div class="cr-journal">${corps}</div>` : "";
}

function contrat(c) {
  const lignes = [];
  const ajouter = (libelle, valeur) => { if (valeur !== null && valeur !== undefined && valeur !== "") lignes.push([libelle, valeur]); };
  ajouter("Organisme", c.preteur);
  ajouter("Référence", c.reference);
  ajouter("Titulaire(s)", c.titulaires);
  ajouter("Souscrit le", c.debut && dateCourte(c.debut));
  ajouter("Dernière échéance (banque)", c.fin && dateCourte(c.fin));
  ajouter("Durée", c.duree_mois && `${c.duree_mois} mois`);
  ajouter("Taux nominal", taux(c.taux));
  ajouter("TAEG", taux(c.taeg));
  ajouter("Assurance", c.assurance === null ? null : c.assurance ? "Oui" : "Non");
  ajouter("Compte prélevé", c.compte);
  ajouter("Jour de prélèvement", c.jour && `le ${c.jour}`);
  ajouter("Libellé bancaire", c.libelle_bancaire);
  const tout = [...lignes, ...c.details];
  if (!tout.length) return "";
  return `<details class="cr-contrat"><summary>Tout le contrat</summary><dl>${tout.map(([l, v]) => `<div><dt>${echapper(l)}</dt><dd>${echapper(String(v))}</dd></div>`).join("")}</dl></details>`;
}

const estReserve = (c) => c.parent_id === null && ["renouvelable", "carte"].includes(c.famille);

function actions(c) {
  const reserve = estReserve(c) ? `<button type="button" class="btn btn-ghost cr-btn-anticipe cr-btn-reserve" data-action="utiliser" data-id="${c.id}" title="J'utilise ma réserve">${icone("wave")}J'utilise ma réserve</button>` : "";
  const simuler = c.mensualite ? `<button type="button" class="btn btn-ghost cr-btn-anticipe" data-action="simuler" data-id="${c.id}" title="Et si je remboursais en avance ?">${icone("trend")}Simuler</button>` : "";
  return `<span class="cr-actions">${reserve}${simuler}<button type="button" class="btn btn-ghost cr-btn-anticipe" data-action="anticiper" data-id="${c.id}" title="Noter un remboursement anticipé">${icone("download")}Remboursement anticipé</button>
    <button type="button" class="btn btn-ghost btn-icone" data-action="modifier" data-id="${c.id}" title="Modifier">${icone("pencil", "Modifier")}</button>
    <button type="button" class="btn btn-ghost btn-icone btn-danger" data-action="supprimer" data-id="${c.id}" title="Supprimer">${icone("trash", "Supprimer")}</button></span>`;
}

const EFFETS = { duree: "réduit la durée", mensualite: "réduit la mensualité", solde: "solde le crédit",
  solde_apres: "solde le crédit après un dernier prélèvement" };

/** Un anticipé qui ne laisse pas plus d'une mensualité : il solde sans doute le crédit, reste à savoir quand. */
function demanderSolde(a) {
  if (!a.a_confirmer) return "";
  return `<div class="cr-solde-question">${icone("info")}<span>Ce versement semble solder le crédit. Un dernier prélèvement passe-t-il encore ?</span>
    <button type="button" class="btn" data-action="solder" data-id="${a.id}" data-effet="solde_apres">Oui, un dernier</button>
    <button type="button" class="btn" data-action="solder" data-id="${a.id}" data-effet="solde">Non, c'est fini</button></div>`;
}

/** Le suivi d'un remboursement anticipé surveillé : retrouvé au journal, encore attendu, ou pas vu deux mois après. */
function suivi(a) {
  if (a.statut === "retrouvé") {
    return `<span class="cr-statut cr-ok" data-statut="retrouvé">${icone("check")}Retrouvé le ${dateCourte(a.operation.date)}</span>`;
  }
  if (a.statut === "attendu") return `<span class="cr-statut cr-neutre" data-statut="attendu">${icone("clock")}Surveillé : attendu au journal</span>`;
  if (a.statut === "pas retrouvé") return `<span class="cr-statut cr-alerte" data-statut="pas retrouvé">${icone("warning")}Pas retrouvé au journal</span>`;
  return "";
}

/** Les utilisations d'une réserve à mensualité propre ; la dernière s'annule. */
function tirages(c) {
  if (!c.tirages?.length) return "";
  return `<div class="cr-anticipes cr-tirages"><h4 class="cr-sous-titre">Utilisations de la réserve</h4><ul>${c.tirages.map((t) => `<li data-tirage="${t.id}">
      <span class="cr-anticipe-date">${dateCourte(t.date)}</span><b class="montant">${euros(t.montant)}</b>
      <span>puis <span class="montant">${euros(t.mensualite)}</span> par mois${t.duree_mois ? ` sur ${t.duree_mois} mois` : ""}
        (<span class="montant">${euros(t.total)}</span> dus)</span>
      ${t.dernier ? `<button type="button" class="btn btn-ghost btn-icone btn-danger" data-action="annuler-tirage" data-id="${t.id}" title="Annuler cette utilisation">${icone("trash", "Annuler")}</button>` : ""}</li>`).join("")}</ul></div>`;
}

/** Les remboursements anticipés du crédit, du plus ancien au plus récent. */
function anticipes(c) {
  if (!c.anticipes?.length) return "";
  return `<div class="cr-anticipes"><h4 class="cr-sous-titre">Remboursements anticipés</h4><ul>${c.anticipes.map((a) => {
    const avant = c.restant_au && a.date <= c.restant_au;
    return `<li data-anticipe="${a.id}"><span class="cr-anticipe-date">${dateCourte(a.date)}</span>
      <b class="montant">${euros(a.montant)}</b>
      <span class="cr-anticipe-effet">${avant ? `déjà compté dans le restant dû du ${dateCourte(c.restant_au)}` : EFFETS[a.effet]}</span>
      ${suivi(a)}${a.operation ? `<small class="cr-libelle">${echapper(a.operation.libelle)} · <span class="montant">${euros(a.operation.montant)}</span></small>` : ""}
      <button type="button" class="btn btn-ghost btn-icone btn-danger" data-action="supprimer-anticipe" data-id="${a.id}" title="Supprimer ce remboursement anticipé">${icone("trash", "Supprimer")}</button>${demanderSolde(a)}</li>`;
  }).join("")}</ul></div>`;
}

function utilisation(u) {
  const k = u.calcul;
  return `<li class="cr-utilisation" data-id="${u.id}">
    <div class="cr-tete"><div><h4>${echapper(u.nom)}</h4></div>${statut(u)}${actions(u)}</div>
    <p class="cr-ligne">reste <b class="montant">${euros(k.restant_estime)}</b>${u.mensualite ? ` · <span class="montant">${euros(u.mensualite)}</span> par mois` : ""}${
  k.fin_estimee ? ` · jusqu'en ${echapper(nomMois(k.fin_estimee, { long: true }))} (${k.mois_restants} échéance${k.mois_restants > 1 ? "s" : ""})` : ""}${
  u.taux !== null || u.taeg !== null ? ` · ${taux(u.taux ?? u.taeg)}` : ""}</p>
    ${avertissements(u)}${anticipes(u)}${journal(u)}${chargesLiees(u)}${contrat(u)}</li>`;
}

function credit(c) {
  const sous = [c.preteur, c.reference && `n° ${c.reference}`, c.titulaires].filter(Boolean).map(echapper).join(" · ");
  const graphique = c.calcul.projection.length > 1;
  return `<article class="card cr-credit" data-id="${c.id}">
    <div class="cr-tete"><div><h3>${echapper(c.nom)}</h3>${sous ? `<small>${sous}</small>` : ""}</div>${statut(c)}${actions(c)}</div>
    <div class="cr-corps${graphique ? "" : " cr-sans-graphique"}">
      <div>${chiffres(c)}${barre(c)}${anneauCredit(c)}${avertissements(c)}</div>
      ${graphique ? `<div class="cr-graphique" data-graphique="${c.id}" role="img" aria-label="${echapper(c.nom)} : restant dû mois par mois"></div>` : ""}
    </div>
    ${friseUtilisations(c)}${tirages(c)}${anticipes(c)}${journal(c)}${chargesLiees(c)}
    ${c.utilisations.length ? `<h4 class="cr-sous-titre">Achats en plusieurs fois</h4><ul class="cr-utilisations">${c.utilisations.map(utilisation).join("")}</ul>` : ""}
    ${contrat(c)}
  </article>`;
}

function graphiqueCredit(el, c) {
  const p = G.palette();
  const points = c.calcul.projection;
  const bulle = G.bulleEuros(p, { titre: (m) => `Fin ${nomMois(m, { long: true })}` });
  G.monter(el, {
    ...G.base(p),
    legend: { show: false },
    grid: { left: 6, right: 14, top: 12, bottom: 4, containLabel: true },
    tooltip: { ...bulle, formatter: (liste) => {
      const x = [].concat(liste)[0];
      if (!x) return "";
      const pt = points[x.dataIndex];
      const detail = pt.capital || pt.interets ? `<div style="margin-top:4px;opacity:.8">échéance : ${echapper(euros(pt.capital))} de capital${pt.interets ? `, ${echapper(euros(pt.interets))} d'intérêts` : ""}</div>` : "";
      return `<div style="font-size:12.5px;opacity:.75;margin-bottom:4px">${echapper(`Fin ${nomMois(pt.mois, { long: true })}`)}</div>
        <div><b>${echapper(euros(pt.restant))}</b> restant dû</div>${detail}`;
    } },
    xAxis: G.axeCategories(p, points.map((x) => x.mois), { libelles: (m) => nomMois(m) }),
    yAxis: G.axeEuros(p, { min: 0 }),
    series: [G.courbe(p.series[0], points.map((x) => x.restant), { nom: "Restant dû", aire: true })],
  });
}

function section(f, credits, titre = true) {
  return `<section class="cr-famille" id="cr-${f}" data-famille="${f}">${titre ? `<h2>${TITRES_TYPES[f] || f}</h2>` : ""}
    <div class="cr-liste">${credits.map(credit).join("")}</div></section>`;
}

// ------------------------------------------------------------------ saisie

function formulaire(d, c = null, rubrique = "", reserve = false) {
  const v = (k) => (c && c[k] !== null && c[k] !== undefined ? c[k] : "");
  const montant = (k) => (c && c[k] !== null && c[k] !== undefined ? pourChamp(c[k]) : "");
  const champ = (nom, libelle, contenu) => `<label class="field"><span>${libelle}</span>${contenu.replace("<input", `<input name="${nom}"`)}</label>`;
  const texte = (nom, libelle, aide = "") => champ(nom, libelle, `<input type="text" autocomplete="off" value="${echapper(String(v(nom)))}" placeholder="${aide}">`);
  const euro = (nom, libelle) => champ(nom, `${libelle} (€)`, `<input type="text" inputmode="decimal" autocomplete="off" value="${montant(nom)}">`);
  const jour = (nom, libelle) => champ(nom, libelle, `<input type="date" value="${v(nom)}">`);
  const pc = (nom, libelle) => champ(nom, `${libelle} (%)`, `<input type="text" inputmode="decimal" autocomplete="off" value="${tauxEnTexte(c?.[nom])}">`);
  const famille = c?.famille || (reserve ? "renouvelable" : rubrique === "immobilier" || !rubrique ? "immobilier" : "consommation");
  const familles = Object.entries(NOMS_FAMILLES).map(([k, n]) => `<option value="${k}"${famille === k ? " selected" : ""}>${n}</option>`).join("");
  const choisie = c?.rubrique || rubrique;
  const rubriques = [["", "Déduite (prêteur, type)"], ...Object.entries(RUBRIQUES).map(([k, r]) => [k, r.court])]
    .map(([k, n]) => `<option value="${k}"${choisie === k ? " selected" : ""}>${n}</option>`).join("");
  const parents = d.parents.filter((x) => x.id !== c?.id).map((x) => `<option value="${x.id}"${c?.parent_id === x.id ? " selected" : ""}>${echapper(x.nom)}</option>`).join("");
  const comptes = d.comptes.map((n) => `<option value="${echapper(n)}"></option>`).join("");
  const details = (c?.details || []).map(([l, x]) => `${l} : ${x}`).join("\n");
  return `<form class="ma-form cr-form" id="cr-form"${c ? ` data-id="${c.id}"` : ""}><h2>${c ? `Modifier « ${echapper(c.nom)} »` : reserve ? "Ajouter une réserve" : "Ajouter un crédit"}</h2>
    ${reserve ? `<p class="cr-aide">Une réserve (crédit renouvelable) : donne son <b>plafond</b>, ce qui reste dû (0 € si elle
      n'est pas utilisée) et sa mensualité. Ensuite, « J'utilise ma réserve » note chaque utilisation.</p>` : ""}
    <div class="ma-champs">
      <label class="field"><span>Nom</span><input type="text" name="nom" required maxlength="80" autocomplete="off" value="${echapper(v("nom"))}" placeholder="ex. Prêt immobilier"></label>
      <label class="field"><span>Type</span><select name="famille">${familles}</select></label>
      <label class="field"><span>Rubrique</span><select name="rubrique">${rubriques}</select></label>
      <label class="field" data-parent><span>Achat en plusieurs fois sur</span><select name="parent_id"><option value="">— (crédit à part entière)</option>${parents}</select></label>
      ${texte("preteur", "Organisme")}${texte("reference", "Référence du contrat")}${texte("titulaires", "Titulaire(s)")}
      ${euro("restant_du", "Restant dû")}${jour("restant_au", "Restant dû au")}${euro("mensualite", "Mensualité")}
      ${champ("jour", "Jour de prélèvement", `<input type="number" min="1" max="31" value="${v("jour")}">`)}
      ${jour("prochaine_date", "Prochaine échéance")}${euro("prochain_montant", "Montant du prochain prélèvement")}
      ${pc("taux", "Taux nominal")}${pc("taeg", "TAEG")}${euro("capital_emprunte", "Capital emprunté")}${euro("plafond", "Plafond")}
      ${jour("debut", "Souscrit le")}${jour("fin", "Dernière échéance")}
      ${champ("duree_mois", "Durée (mois)", `<input type="number" min="1" max="600" value="${v("duree_mois")}">`)}
      <label class="field"><span>Assurance</span><select name="assurance"><option value="">—</option>
        <option value="oui"${c?.assurance === true ? " selected" : ""}>Oui</option><option value="non"${c?.assurance === false ? " selected" : ""}>Non</option></select></label>
      ${champ("compte", "Compte prélevé", `<input type="text" list="cr-comptes" autocomplete="off" value="${echapper(v("compte"))}">`)}
      ${texte("libelle_bancaire", "Libellé bancaire", "un mot du prélèvement")}
    </div>
    <datalist id="cr-comptes">${comptes}</datalist>
    <label class="field"><span>Autres informations du contrat, une par ligne : « libellé : valeur »</span>
      <textarea name="details" rows="4" placeholder="Type de contrat : Prêt à taux fixe">${echapper(details)}</textarea></label>
    <p class="ma-erreur" role="alert"></p>
    <div class="inline-actions"><button class="btn btn-primary" type="submit">Enregistrer</button>
      <button class="btn btn-ghost" type="button" data-action="fermer">Annuler</button></div></form>`;
}

const aujourdhuiIso = () => {
  const d = new Date();
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
};

function formulaireAnticipe(c, { montant = "", date = "" } = {}) {
  const note = c.restant_au ? `<p class="cr-aide">Un remboursement fait avant le ${dateCourte(c.restant_au)} est déjà dans le restant dû
    donné par la banque : il ne change pas le calcul. Pense plutôt à mettre le restant dû à jour.</p>` : "";
  return `<form class="ma-form cr-form" id="cr-form-anticipe" data-id="${c.id}"><h2>Remboursement anticipé</h2>
    <p class="cr-aide">« ${echapper(c.nom)} » : reste <b class="montant">${euros(c.calcul.restant_estime)}</b> aujourd'hui.</p>
    <div class="ma-champs">
      <label class="field"><span>Date du remboursement</span><input type="date" name="date" required value="${date || aujourdhuiIso()}"></label>
      <label class="field"><span>Montant remboursé (€)</span><input type="text" name="montant" inputmode="decimal" autocomplete="off" required placeholder="ex. 2 000" value="${echapper(montant)}"></label>
    </div>
    <fieldset class="cr-effet"><legend>Effet sur le crédit</legend>
      <label><input type="radio" name="effet" value="duree" checked> Réduire la durée <small>(même mensualité, dernière échéance plus tôt)</small></label>
      <label><input type="radio" name="effet" value="mensualite"> Réduire la mensualité <small>(même date de fin)</small></label>
      <label><input type="radio" name="effet" value="solde"> Solder le crédit <small>(le montant annoncé par l'organisme pour tout rembourser)</small></label>
      <label class="cr-dernier" hidden><input type="checkbox" name="dernier" checked><span>Un dernier prélèvement passe encore après
        <small>Souvent le cas quand le courrier dit « après paiement de votre échéance de ce mois ».</small></span></label>
    </fieldset>
    <label class="cr-surveiller"><input type="checkbox" name="surveiller" checked><span>Surveiller l'opération de remboursement anticipé
      <small>À chaque import de relevé, Rubaro cherche la sortie d'argent de ce montant (jusqu'à 7 % de plus pour les indemnités),
      de 10 jours avant à 2 mois après la date.</small></span></label>
    ${note}
    <p class="ma-erreur" role="alert"></p>
    <div class="inline-actions"><button class="btn btn-primary" type="submit">Enregistrer</button>
      <button class="btn btn-ghost" type="button" data-action="fermer">Annuler</button></div></form>`;
}

function formulaireSimulation(c) {
  return `<form class="ma-form cr-form" id="cr-form-simuler" data-id="${c.id}"><h2>Et si je remboursais en avance ?</h2>
    <p class="cr-aide">« ${echapper(c.nom)} » : reste <b class="montant">${euros(c.calcul.restant_estime)}</b> aujourd'hui.
      Une simulation n'enregistre rien.</p>
    <div class="ma-champs">
      <label class="field"><span>Montant remboursé en avance (€)</span><input type="text" name="montant" inputmode="decimal" autocomplete="off" placeholder="ex. 2 000"></label>
      <label class="field"><span>Date</span><input type="date" name="date" value="${aujourdhuiIso()}" min="${aujourdhuiIso()}"></label>
    </div>
    <div class="cr-simulation" id="cr-simulation" aria-live="polite"><p class="cr-aide">Saisis un montant pour comparer.</p></div>
    <p class="ma-erreur" role="alert"></p>
    <div class="inline-actions"><button class="btn btn-primary" type="submit" disabled>Noter ce remboursement anticipé</button>
      <button class="btn btn-ghost" type="button" data-action="fermer">Fermer</button></div></form>`;
}

/** Le résultat d'une simulation : aujourd'hui, puis les deux choix côte à côte. */
function resultatSimulation(s) {
  const m = (x) => (x ? echapper(nomMois(x, { long: true })) : "–");
  const gain = (x) => (x > 0 ? `<b class="montant revenu">${euros(x)}</b>` : `<span class="montant">${euros(0)}</span>`);
  const pluriel = (n, mot) => `${n} ${mot}${n > 1 ? "s" : ""}`;
  return `<p class="cr-sim-avant">Aujourd'hui : fin en <b>${m(s.avant.fin)}</b> (${pluriel(s.avant.mois_restants, "échéance")}),
      <span class="montant">${euros(s.avant.interets)}</span> d'intérêts encore à payer.</p>
    <div class="cr-sim-choix">
      <section data-effet="duree"><h3>${icone("clock")}Réduire la durée</h3>
        <p>Fin en <b>${m(s.duree.fin)}</b>${s.duree.mois_gagnes > 0 ? ` : <b>${s.duree.mois_gagnes} mois</b> plus tôt` : ""}</p>
        <p>Intérêts économisés : ${gain(s.duree.economie_interets)}</p>
        <p class="cr-sim-note">même mensualité (<span class="montant">${euros(s.avant.mensualite)}</span>)</p></section>
      <section data-effet="mensualite"><h3>${icone("download")}Réduire la mensualité</h3>
        <p>Nouvelle mensualité : <b class="montant">${euros(s.mensualite.mensualite)}</b>${s.mensualite.baisse > 0 ? ` (−${euros(s.mensualite.baisse)})` : ""}</p>
        <p>Intérêts économisés : ${gain(s.mensualite.economie_interets)}</p>
        <p class="cr-sim-note">même fin (${m(s.mensualite.fin)})</p></section>
    </div>
    ${s.sans_taux ? '<p class="cr-aide">Sans taux, pas d\'intérêts à économiser : ajoute le taux du crédit pour les voir.</p>' : ""}`;
}

function formulaireReserve(c) {
  const k = c.calcul;
  const achat = !c.mensualite;
  const charge = c.charges?.length ? `<label class="cr-surveiller"><input type="checkbox" name="charges" checked><span>Mettre à jour la charge
      « ${echapper(c.charges.map((x) => x.libelle).join(" », « "))} »<small>Elle prend la nouvelle mensualité, et revient si elle était partie à la
      fin du crédit.</small></span></label>` : "";
  return `<form class="ma-form cr-form" id="cr-form-reserve" data-id="${c.id}"><h2>J'utilise ma réserve</h2>
    <p class="cr-aide">« ${echapper(c.nom)} » : <b class="montant">${euros(k.disponible ?? 0)}</b> disponible${
  k.restant_estime ? `, <span class="montant">${euros(k.restant_estime)}</span> déjà dus` : ""}.
      ${achat ? "L'utilisation s'ajoute à ses achats en plusieurs fois, avec son propre échéancier."
    : "Le montant s'ajoute à ce qui reste dû et la mensualité devient celle choisie."}</p>
    <div class="ma-champs">
      <label class="field"><span>Date</span><input type="date" name="date" required value="${aujourdhuiIso()}" max="${aujourdhuiIso()}"></label>
      <label class="field"><span>Montant utilisé (€)</span><input type="text" name="montant" inputmode="decimal" autocomplete="off" required placeholder="ex. 500"></label>
      <label class="field"><span>Mensualité choisie (€)</span><input type="text" name="mensualite" inputmode="decimal" autocomplete="off" placeholder="ou une durée"></label>
      <label class="field"><span>Ou durée (mois)</span><input type="number" name="duree_mois" min="1" max="600" placeholder="ex. 12"></label>
      ${achat ? `<label class="field"><span>Nom</span><input type="text" name="nom" maxlength="80" autocomplete="off" placeholder="Utilisation du ${dateCourte(aujourdhuiIso())}"></label>` : ""}
    </div>
    <p class="cr-apercu" id="cr-reserve-apercu" aria-live="polite"></p>
    ${charge}
    <p class="ma-erreur" role="alert"></p>
    <div class="inline-actions"><button class="btn btn-primary" type="submit">Enregistrer</button>
      <button class="btn btn-ghost" type="button" data-action="fermer">Annuler</button></div></form>`;
}

/** L'aperçu du remboursement : la mensualité d'une durée, ou le nombre d'échéances d'une mensualité. */
function apercuReserve(c, f) {
  const k = c.calcul;
  const montant = versCentimes(f.elements.montant.value);
  const mensualite = versCentimes(f.elements.mensualite.value);
  const duree = Number(f.elements.duree_mois.value) || 0;
  if (!montant || Number.isNaN(montant) || montant <= 0) return "";
  const total = (c.mensualite ? k.restant_estime : 0) + montant;
  const r = ((c.taux ?? c.taeg) || 0) / 12;
  const pluriel = (n) => `${n} échéance${n > 1 ? "s" : ""}`;
  if (mensualite && !Number.isNaN(mensualite) && mensualite > 0) {
    if (mensualite <= Math.round(total * r)) return "Cette mensualité ne couvre pas les intérêts du mois.";
    let reste = total; let n = 0;
    while (reste > 0 && n < 600) { reste -= Math.min(mensualite - Math.round(reste * r), reste); n += 1; }
    return `≈ ${pluriel(n)} de ${euros(mensualite)} pour rembourser ${euros(total)}.`;
  }
  if (duree > 0) {
    const m = r > 0 ? Math.ceil((total * r) / (1 - (1 + r) ** -duree)) : Math.ceil(total / duree);
    return `≈ ${euros(m)} par mois pendant ${duree} mois pour rembourser ${euros(total)}.`;
  }
  return "";
}

function lireFormulaire(f) {
  const e = f.elements;
  const centimes = (nom, libelle) => {
    const x = versCentimes(e[nom].value);
    if (Number.isNaN(x)) throw new Error(`${libelle} illisible : écris par exemple 1 234,56.`);
    return x;
  };
  const pc = (nom, libelle) => {
    const x = versTaux(e[nom].value);
    if (Number.isNaN(x)) throw new Error(`${libelle} illisible : écris par exemple 1,41.`);
    return x;
  };
  const entier = (nom) => (e[nom].value ? Number(e[nom].value) : null);
  const details = e.details.value.split("\n").map((l) => l.trim()).filter(Boolean).map((l) => {
    const i = l.indexOf(":");
    return i > 0 ? [l.slice(0, i).trim(), l.slice(i + 1).trim()] : [l, ""];
  });
  return {
    nom: e.nom.value, famille: e.famille.value, rubrique: e.rubrique.value || null, parent_id: e.parent_id.value ? Number(e.parent_id.value) : null,
    preteur: e.preteur.value, reference: e.reference.value, titulaires: e.titulaires.value,
    restant_du: centimes("restant_du", "Restant dû") ?? 0, restant_au: e.restant_au.value || null,
    mensualite: centimes("mensualite", "Mensualité") ?? 0, jour: entier("jour"),
    prochaine_date: e.prochaine_date.value || null, prochain_montant: centimes("prochain_montant", "Montant du prochain prélèvement"),
    taux: pc("taux", "Taux nominal"), taeg: pc("taeg", "TAEG"),
    capital_emprunte: centimes("capital_emprunte", "Capital emprunté"), plafond: centimes("plafond", "Plafond"),
    debut: e.debut.value || null, fin: e.fin.value || null, duree_mois: entier("duree_mois"),
    assurance: e.assurance.value ? e.assurance.value === "oui" : null,
    compte: e.compte.value, libelle_bancaire: e.libelle_bancaire.value, details,
  };
}

function tous(d) {
  return d.credits.flatMap((c) => [c, ...c.utilisations]);
}

function brancher(racine, d, redessiner, rubrique = "") {
  // `racine` reste le même élément d'un dessin à l'autre : on débranche l'écouteur du dessin précédent, qui viserait
  // une fenêtre disparue (« showModal » en erreur, une fois par dessin).
  racine._crBranche?.abort();
  const branche = new AbortController();
  racine._crBranche = branche;
  const dialogue = racine.querySelector("#cr-dialogue");
  const ouvrir = (c, reserve = false) => {
    dialogue.innerHTML = formulaire(d, c, rubrique, reserve);
    const f = dialogue.querySelector("#cr-form");
    const montrer = () => {
      f.querySelector("[data-parent]").hidden = !["renouvelable", "carte"].includes(f.elements.famille.value) || !d.parents.length;
      f.querySelector("[name=rubrique]").closest(".field").hidden = !!f.elements.parent_id.value;
    };
    f.elements.parent_id.addEventListener("change", montrer);
    f.elements.famille.addEventListener("change", montrer);
    montrer();
    f.addEventListener("submit", async (ev) => {
      ev.preventDefault();
      try {
        const corps = lireFormulaire(f);
        if (f.dataset.id) await api.put(`/api/credits/${f.dataset.id}`, corps);
        else await api.post("/api/credits", corps);
        dialogue.close();
        api.toast("Crédit enregistré.");
        await redessiner();
      } catch (err) {
        f.querySelector(".ma-erreur").textContent = err.message;
      }
    });
    dialogue.showModal();
  };
  const utiliser = (c) => {
    dialogue.innerHTML = formulaireReserve(c);
    const f = dialogue.querySelector("#cr-form-reserve");
    const apercu = f.querySelector("#cr-reserve-apercu");
    f.addEventListener("input", () => { apercu.textContent = apercuReserve(c, f); });
    f.addEventListener("submit", async (ev) => {
      ev.preventDefault();
      try {
        const montant = versCentimes(f.elements.montant.value);
        if (!montant || Number.isNaN(montant) || montant <= 0) throw new Error("Montant illisible : écris par exemple 500 ou 1 234,56.");
        const mensualite = versCentimes(f.elements.mensualite.value);
        if (Number.isNaN(mensualite)) throw new Error("Mensualité illisible : écris par exemple 45 ou 45,50.");
        const corps = { date: f.elements.date.value, montant, mensualite: mensualite || null,
          duree_mois: f.elements.duree_mois.value ? Number(f.elements.duree_mois.value) : null,
          nom: f.elements.nom?.value || null, charges: f.elements.charges ? f.elements.charges.checked : false };
        const r = await api.post(`/api/credits/${c.id}/reserve`, corps);
        dialogue.close();
        api.toast(`Utilisation notée : ${euros(r.mensualite)} par mois${r.charges.length ? `, charge « ${r.charges.join(" », « ")} » mise à jour` : ""}.`);
        await redessiner();
      } catch (err) {
        f.querySelector(".ma-erreur").textContent = err.message;
      }
    });
    dialogue.showModal();
  };
  const anticiper = (c, prerempli = {}) => {
    dialogue.innerHTML = formulaireAnticipe(c, prerempli);
    const f = dialogue.querySelector("#cr-form-anticipe");
    f.addEventListener("change", () => { f.querySelector(".cr-dernier").hidden = f.elements.effet.value !== "solde"; });
    f.addEventListener("submit", async (ev) => {
      ev.preventDefault();
      try {
        const montant = versCentimes(f.elements.montant.value);
        if (!montant || Number.isNaN(montant) || montant <= 0) throw new Error("Montant illisible : écris par exemple 2 000 ou 1 234,56.");
        await api.post(`/api/credits/${c.id}/anticipes`, { date: f.elements.date.value, montant,
          effet: f.elements.effet.value === "solde" && f.elements.dernier.checked ? "solde_apres" : f.elements.effet.value, surveiller: f.elements.surveiller.checked });
        dialogue.close();
        api.toast(f.elements.surveiller.checked ? "Remboursement anticipé noté : il sera guetté à tes prochains imports." : "Remboursement anticipé noté.");
        await redessiner();
      } catch (err) {
        f.querySelector(".ma-erreur").textContent = err.message;
      }
    });
    if (!dialogue.open) dialogue.showModal();
  };
  const simuler = (c) => {
    dialogue.innerHTML = formulaireSimulation(c);
    const f = dialogue.querySelector("#cr-form-simuler");
    const zone = f.querySelector("#cr-simulation");
    const noter = f.querySelector("button[type=submit]");
    let attente = null;
    let tour = 0;
    const calculer = async () => {
      const montant = versCentimes(f.elements.montant.value);
      noter.disabled = true;
      if (!montant || Number.isNaN(montant) || montant <= 0) {
        zone.innerHTML = '<p class="cr-aide">Saisis un montant pour comparer.</p>';
        return;
      }
      const ici = ++tour;
      try {
        const r = await api.get(`/api/credits/${c.id}/simulation?${new URLSearchParams({ montant, date: f.elements.date.value })}`);
        if (ici !== tour) return;
        zone.innerHTML = resultatSimulation(r);
        noter.disabled = false;
        f.querySelector(".ma-erreur").textContent = "";
      } catch (err) {
        if (ici === tour) { zone.innerHTML = ""; f.querySelector(".ma-erreur").textContent = err.message; }
      }
    };
    f.addEventListener("input", () => { clearTimeout(attente); attente = setTimeout(calculer, 250); });
    f.addEventListener("submit", (ev) => {
      ev.preventDefault();
      anticiper(c, { montant: f.elements.montant.value, date: f.elements.date.value });
    });
    dialogue.showModal();
  };
  dialogue.addEventListener("click", (ev) => { if (ev.target.closest("[data-action=fermer]")) dialogue.close(); });
  racine.querySelector("#cr-ajouter").addEventListener("click", () => ouvrir(null));
  racine.querySelector("#cr-ajouter-reserve")?.addEventListener("click", () => ouvrir(null, true));
  const fichier = racine.querySelector("#cr-fichier");
  racine.querySelector("#cr-importer").addEventListener("click", () => fichier.click());
  fichier.addEventListener("change", async () => {
    const f = fichier.files[0];
    fichier.value = "";
    if (!f) return;
    try {
      let donnees;
      try { donnees = JSON.parse(await f.text()); } catch { throw new Error("Ce fichier n'est pas un fichier de crédits (.json) lisible."); }
      const r = await api.post("/api/credits/importer", donnees);
      api.toast(`${r.crees} crédit${r.crees > 1 ? "s" : ""} ajouté${r.crees > 1 ? "s" : ""}, ${r.modifies} mis à jour. Tu peux supprimer le fichier.`);
      await redessiner();
    } catch (err) { echec(err); }
  });
  racine.addEventListener("click", async (ev) => {
    const b = ev.target.closest("[data-action][data-id]");
    if (!b || !b.closest(".cr-contenu") || !dialogue.isConnected) return;
    if (b.dataset.action === "annuler-tirage") {
      if (!confirm("Annuler cette utilisation de la réserve ? Le crédit reprend ce qu'il était juste avant.")) return;
      try { await api.del(`/api/credits/tirages/${b.dataset.id}`); await redessiner(); } catch (err) { echec(err); }
      return;
    }
    if (b.dataset.action === "solder") {
      try { await api.put(`/api/credits/anticipes/${b.dataset.id}`, { effet: b.dataset.effet }); await redessiner(); } catch (err) { echec(err); }
      return;
    }
    if (b.dataset.action === "supprimer-anticipe") {
      if (!confirm("Supprimer ce remboursement anticipé ? Le calcul du crédit reviendra à son échéancier normal.")) return;
      try { await api.del(`/api/credits/anticipes/${b.dataset.id}`); await redessiner(); } catch (err) { echec(err); }
      return;
    }
    const c = tous(d).find((x) => x.id === Number(b.dataset.id));
    try {
      if (b.dataset.action === "anticiper") { anticiper(c); return; }
      if (b.dataset.action === "simuler") { simuler(c); return; }
      if (b.dataset.action === "utiliser") { utiliser(c); return; }
      if (b.dataset.action === "modifier") ouvrir(c);
      else if (b.dataset.action === "supprimer") {
        if (!confirm(`Supprimer « ${c.nom} »${c.utilisations?.length ? " et ses achats en plusieurs fois" : ""} ?`)) return;
        await api.del(`/api/credits/${c.id}`);
        await redessiner();
      } else if (b.dataset.action === "raccorder") {
        await api.post(`/api/credits/${c.id}/libelle`, { libelle_bancaire: b.dataset.mot });
        api.toast(`« ${c.nom} » est raccordé au journal.`);
        await redessiner();
      }
    } catch (err) { echec(err); }
  }, { signal: branche.signal });
}

/** L'en-tête : importer, ajouter un crédit, ajouter une réserve (sauf sur l'immobilier ; en premier sur les organismes). */
function entete(titre, sous, rubrique = "") {
  const reserveDabord = rubrique === "organisme";
  const reserve = rubrique === "immobilier" ? "" : `<button class="btn${reserveDabord ? " btn-accent" : ""}" type="button" id="cr-ajouter-reserve">${icone("plus")}Ajouter une réserve</button>`;
  return `<div class="head"><div><h1>${titre}</h1><div class="head-sub">${sous}</div></div>
      <div class="head-tools"><button class="btn" type="button" id="cr-importer">${icone("upload")}Importer un fichier</button>
        ${reserve}<button class="btn${reserveDabord ? "" : " btn-accent"}" type="button" id="cr-ajouter">${icone("plus")}Ajouter un crédit</button>
        <input type="file" id="cr-fichier" accept=".json,application/json" hidden></div></div>`;
}

const LIRE = `<details class="tb-lire cr-lire"><summary>${icone("info")}Comment lire</summary>
      <p>Pour chaque crédit, donne ce qui reste dû d'après la banque et à quelle date, la mensualité et le taux (le
      taux nominal ; à défaut, le TAEG). Rubaro déroule l'échéancier : chaque mois, les intérêts sur le capital
      restant, le reste de la mensualité rembourse le capital. Il en déduit le restant dû aujourd'hui, la dernière
      échéance et les intérêts encore à payer. Mets le restant dû à jour de temps en temps pour recaler le calcul.</p>
      <p>Le <b>libellé bancaire</b> (un mot du prélèvement, souvent la référence du prêt) retrouve les échéances
      payées dans le journal et dit si celle du mois est passée. Deux crédits du même organisme peuvent avoir le même
      libellé : chaque prélèvement va alors au crédit dont l'échéance est la plus proche de son montant. Sans libellé,
      Rubaro propose les prélèvements du même montant : « Raccorder » les relie.</p>
      <p>Un <b>achat en plusieurs fois</b> sur un crédit renouvelable ou une carte se rattache à lui : il a son propre
      échéancier, et compte dans le crédit renouvelable quand celui-ci n'a pas de mensualité à lui.</p>
      <p>Chaque crédit se range dans une <b>rubrique</b> : l'immobilier, la banque, ou les organismes de crédit et
      cartes de magasin. Rubaro la déduit du prêteur ; elle se change dans la fiche du crédit.</p>
      <p><b>Importer un fichier</b> (.json) ajoute plusieurs crédits d'un coup ; le réimporter les met à jour sans
      doublon. Avec le connecteur Claude, Claude Desktop peut aussi les saisir d'après des captures de l'espace
      client.</p></details>`;

const pluriel = (n, mot) => `${n} ${mot}${n > 1 ? "s" : ""}`;

function resume(t) {
  return t.nombre ? `${pluriel(t.en_cours, "crédit")} en cours : <b class="montant">${euros(t.restant)}</b> restant dû,
    <b class="montant">${euros(t.mensualites)}</b> de mensualités par mois.` : "";
}

function carteRubrique(r) {
  const R = RUBRIQUES[r.rubrique];
  const t = r.totaux;
  return `<a class="card cr-rubrique" href="#/${R.page}" data-rubrique="${r.rubrique}">
    <span class="cr-rubrique-titre">${icone(R.icone)}${R.court}</span>
    ${t.nombre ? `<b class="montant">${euros(t.restant)}</b>
      <span>${pluriel(t.en_cours, "crédit")} en cours · <span class="montant">${euros(t.mensualites)}</span> par mois</span>
      <small>${t.fin ? `dernière échéance ${echapper(nomMois(t.fin, { long: true }))}` : "rien à rembourser"}${
  r.preteurs.length ? ` · ${echapper(r.preteurs.join(", "))}` : ""}</small>` : '<span class="tb-vide">Aucun crédit</span>'}</a>`;
}

function tableau(d) {
  const lignes = d.credits.map((c) => {
    const k = c.calcul;
    const s = STATUTS[c.journal.statut];
    return `<tr data-id="${c.id}"><td><a href="#/${RUBRIQUES[c.rubrique].page}?credit=${c.id}">${echapper(c.nom)}</a>
        ${c.preteur ? `<small>${echapper(c.preteur)}</small>` : ""}</td>
      <td>${echapper(TYPES[c.famille] || c.famille)}</td><td>${RUBRIQUES[c.rubrique].court}</td>
      <td class="num montant">${euros(k.restant_estime)}</td>
      <td class="num montant">${euros(k.mensualite_effective ?? c.mensualite)}</td>
      <td class="num">${taux(c.taux ?? c.taeg) ?? "–"}</td>
      <td>${k.fin_estimee ? echapper(nomMois(k.fin_estimee)) : "–"}</td>
      <td>${s ? `<span class="cr-statut ${s[0]}">${icone(s[1])}${echapper(s[2](c.journal, c))}</span>` : ""}</td></tr>`;
  }).join("");
  return `<div class="cp-defile"><table class="table cr-tableau" id="cr-tableau"><thead><tr><th>Crédit</th><th>Type</th>
    <th>Rubrique</th><th class="num">Restant dû</th><th class="num">Mensualité</th><th class="num">Taux</th>
    <th>Fin</th><th>Ce mois-ci</th></tr></thead><tbody>${lignes}</tbody></table></div>`;
}

async function synthese(conteneur, parametres, d, redessiner) {
  conteneur.innerHTML = `${entete("Vue d'ensemble des crédits", resume(d.totaux) || "Déclare tes crédits pour suivre ce qu'il reste à rembourser.")}
    ${LIRE}
    <div class="carte-grille" id="cr-cartes-haut"></div>
    <section class="cr-contenu">
      <h2 class="cr-h2">Par rubrique</h2>
      <div class="cr-rubriques" id="cr-rubriques">${d.rubriques.map(carteRubrique).join("")}</div>
      ${d.credits.length ? `<h2 class="cr-h2">Tous les crédits</h2>${tableau(d)}`
    : '<p class="tb-vide" id="cr-vide">Aucun crédit : ajoute-en un, ou importe un fichier.</p>'}
    </section>
    <dialog class="ma-dialogue cr-dialogue" id="cr-dialogue"></dialog>`;
  brancher(conteneur, d, redessiner);
  outilsVue(conteneur, "credits", redessiner);
  afficherZone(conteneur.querySelector("#cr-cartes-haut"), "credits",
    contexte({ annee: parametres.annee, page: "credits", recharger: redessiner }));
}

function rubriquePage(conteneur, parametres, d, redessiner, rubrique) {
  const R = RUBRIQUES[rubrique];
  const r = d.rubriques.find((x) => x.rubrique === rubrique);
  const credits = d.credits.filter((c) => c.rubrique === rubrique);
  const types = [...new Set(credits.map((c) => c.famille))];
  const series = d.projection.series.filter((x) => x.rubrique === rubrique);
  const titre = rubrique === "banque" && r.preteurs.length === 1 ? `Crédits à la consommation · ${echapper(r.preteurs[0])}` : R.titre;
  conteneur.innerHTML = `${entete(titre, resume(r.totaux) || R.texte, rubrique)}
    ${LIRE}
    ${credits.length ? `<section class="card cr-resume">${tuiles(r.totaux)}
      ${series.length > 1 ? `<div class="cr-ensemble" id="cr-ensemble" role="img" aria-label="Restant dû de la rubrique, mois par mois"></div>` : ""}</section>
      <div class="cr-familles cr-contenu">${types.map((f) => section(f, credits.filter((c) => c.famille === f), types.length > 1)).join("")}</div>`
    : `<p class="tb-vide cr-contenu" id="cr-vide">Aucun crédit dans cette rubrique. ${R.texte}</p>`}
    <dialog class="ma-dialogue cr-dialogue" id="cr-dialogue"></dialog>`;
  const ensemble = conteneur.querySelector("#cr-ensemble");
  if (ensemble) graphiqueEnsemble(ensemble, { mois: d.projection.mois, series });
  for (const c of credits) {
    const el = conteneur.querySelector(`[data-graphique="${c.id}"]`);
    if (el) graphiqueCredit(el, c);
    const anneau = conteneur.querySelector(`[data-anneau-graphique="${c.id}"]`);
    if (anneau) graphiqueAnneau(anneau, c);
  }
  brancher(conteneur, d, redessiner, rubrique);
  const vise = parametres.query?.get("credit");
  const article = vise && conteneur.querySelector(`.cr-credit[data-id="${CSS.escape(vise)}"], .cr-utilisation[data-id="${CSS.escape(vise)}"]`);
  if (article) {
    article.classList.add("cr-vise");
    article.scrollIntoView({ block: "start" });
  }
}

export async function afficher(conteneur, parametres) {
  const d = await api.get("/api/credits");
  const redessiner = () => afficher(conteneur, parametres).catch(echec);
  const rubrique = RUBRIQUE_DE_PAGE[parametres.page?.id];
  if (rubrique) rubriquePage(conteneur, parametres, d, redessiner, rubrique);
  else await synthese(conteneur, parametres, d, redessiner);
}

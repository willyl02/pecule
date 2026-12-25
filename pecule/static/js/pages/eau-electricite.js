// Eau et Électricité : un compteur, ses factures reçues puis projetées, ses hypothèses, son année par année et deux
// graphiques (docs/reference/compteurs.md). Une seule page pour les deux compteurs : l'identifiant de la page.
import * as api from "../api.js";
import * as documents from "../documents.js";
import { MOIS, dateCourte, echapper, euros, pourChamp, versCentimes } from "../format.js";
import * as G from "../graphiques.js";
import { icone } from "../icones.js";

const ENTIER = new Intl.NumberFormat("fr-FR", { maximumFractionDigits: 0 });
const DECIMAL = new Intl.NumberFormat("fr-FR", { maximumFractionDigits: 2 });
const EVOLUTION = new Intl.NumberFormat("fr-FR", { style: "percent", maximumFractionDigits: 1, signDisplay: "exceptZero" });
const echec = (err) => api.toast(err.message, "erreur");
const vide = '<span class="an-zero">–</span>';
const fine = (texte) => texte.replace(/\s/g, " ");
const nombre = (n) => (n === null || n === undefined ? "–" : fine(ENTIER.format(n)));
const decimal = (n) => (n === null || n === undefined ? "–" : fine(DECIMAL.format(n)));
const pourcentChamp = (f) => String(Math.round((f || 0) * 10000) / 100).replace(".", ",");

function lire(texte) {
  return `<details class="tb-lire"><summary>${icone("info")}Comment lire</summary>${texte}</details>`;
}

/** Prix unitaire (centimes par unité) → « 4,17 € / m³ », « 0,3141 € / kWh ». */
function prix(c, unite) {
  if (c === null || c === undefined) return "–";
  const chiffres = unite === "kWh" ? 4 : 2;
  return fine(`${(c / 100).toLocaleString("fr-FR", { minimumFractionDigits: chiffres, maximumFractionDigits: chiffres })} € / ${unite}`);
}

function ecart(v) {
  if (v === null || v === undefined) return vide;
  if (!v) return '<span class="ca-ok">0 €</span>';
  return `<span class="ma-ecart">${icone("warning")}<span class="montant">${euros(v, { signe: true })}</span> écart</span>`;
}

function solde(v) {
  if (v === null || v === undefined) return vide;
  if (!v) return '<span class="ca-ok">soldé</span>';
  return `<span class="montant">${euros(Math.abs(v))}</span> <small class="ma-sens">${v > 0 ? "à payer" : "remboursé"}</small>`;
}

// ================================================================== en ce moment
function tuiles(v) {
  const e = v.en_ce_moment, c = v.compteur, unite = c.unite, annuel = c.factures_par_an > 1;
  const t = (titre, valeur, note = "") => `<div class="tb-tuile"><span class="tb-titre">${titre}</span>
    <b class="tb-valeur">${valeur}</b>${note ? `<small>${note}</small>` : ""}</div>`;
  if (!e.reelles) {
    return `<div class="tb-tuiles" id="ma-tuiles"><div class="tb-tuile ma-premiere"><span class="tb-titre">Aucune facture</span>
      <b class="tb-valeur">Saisis ta première facture</b><button type="button" class="btn btn-primary" data-action="saisir">${icone("plus")}Saisir une facture</button></div></div>`;
  }
  const paye = e.paye === null
    ? `<a href="#ma-hypotheses" class="ep-a-renseigner" data-action="rattacher">${icone("warning")}Rattacher à une sous-catégorie</a>`
    : `<span class="montant">${euros(e.paye)}</span>`;
  return `<div class="tb-tuiles" id="ma-tuiles">
    ${t(annuel ? "Volume sur 12 mois" : "Volume de la dernière facture", `${nombre(e.volume)} ${unite}`,
    `${e.reelles} facture${e.reelles > 1 ? "s" : ""} reçue${e.reelles > 1 ? "s" : ""}`)}
    ${t(annuel ? "Coût sur 12 mois" : "Coût de la dernière facture", `<span class="montant">${euros(e.cout)}</span>`)}
    ${t("Prix moyen", prix(e.prix_moyen, unite))}
    ${t("Coût par mois", `<span class="montant">${euros(e.cout_par_mois)}</span>`)}
    ${t("Mensualité en cours", `<span class="montant">${euros(e.mensualite)}</span>`)}
    ${t(`Payé en ${e.annee}`, paye, e.paye === null ? "" : "d'après le journal")}
    ${t("Dernier relevé", dateCourte(e.dernier_releve), `index ${nombre(e.dernier_index)}`)}
  </div>`;
}

// ================================================================== hypothèses
function hypotheses(v) {
  const h = v.hypotheses, c = v.compteur;
  const rattache = c.categorie ? JSON.stringify({ categorie: c.categorie, sous_categorie: c.sous_categorie }) : "";
  const options = [`<option value="">Aucune (non rattaché)</option>`, ...v.sous_categories.map((x) => {
    const valeur = JSON.stringify(x);
    return `<option value="${echapper(valeur)}"${valeur === rattache ? " selected" : ""}>${echapper(`${x.categorie} / ${x.sous_categorie}`)}</option>`;
  })].join("");
  return `<form class="ma-hypotheses" id="ma-hypotheses">
      <label class="field"><span>Dérive du prix par an</span><span class="ma-suffixe"><input type="text" inputmode="decimal" name="derive_prix" value="${pourcentChamp(h.derive_prix)}" autocomplete="off"> %</span></label>
      <label class="field"><span>Dérive du volume par an</span><span class="ma-suffixe"><input type="text" inputmode="decimal" name="derive_volume" value="${pourcentChamp(h.derive_volume)}" autocomplete="off"> %</span></label>
      ${c.mensualite_par_facture ? "" : `<label class="field"><span>Mensualité en cours</span><span class="ma-suffixe"><input type="text" inputmode="decimal" name="mensualite" value="${pourChamp(h.mensualite)}" autocomplete="off"> €</span></label>`}
      <label class="field ma-large"><span>Sous-catégorie du journal</span><select name="couple">${options}</select></label>
      <div class="inline-actions"><button class="btn btn-primary" type="submit">Enregistrer</button></div>
    </form>
    <dl class="ep-controle ma-references">
      <div><dt>Consommation de référence</dt><dd>${h.consommation_reference === null ? vide : `${nombre(h.consommation_reference)} ${c.unite} / an`}</dd></div>
      <div><dt>Prix de référence</dt><dd>${prix(h.prix_reference, c.unite)}</dd></div>
    </dl>`;
}

// ================================================================== factures
function factures(v) {
  const c = v.compteur, blocs = c.blocs, deux = c.cadrans > 1;
  const premiereProjetee = v.factures.findIndex((f) => f.statut === "projection");
  const index = (debut, fin) => (fin === null || fin === undefined ? vide : `${debut === null || debut === undefined ? "?" : nombre(debut)} → ${nombre(fin)}`);
  const ligne = (f, i) => {
    const projetee = f.statut === "projection";
    const marques = [f.exceptionnelle ? '<small class="ma-marque">exceptionnelle</small>' : "",
      f.a_completer ? `<small class="ma-marque ma-a-completer">${icone("warning")}à compléter</small>` : ""].join("");
    const actions = projetee
      ? (i === premiereProjetee ? `<button type="button" class="btn btn-ghost ma-petit" data-action="saisir">${icone("plus")}Saisir</button>` : "")
      : `<button type="button" class="btn btn-ghost btn-icone" data-action="modifier" data-id="${f.id}" title="Modifier la facture">${icone("pencil", "Modifier")}</button>
         <button type="button" class="btn btn-ghost btn-icone btn-danger" data-action="supprimer" data-id="${f.id}" title="Supprimer la facture">${icone("trash", "Supprimer")}</button>`;
    return `<tr data-fin="${f.fin}"${projetee ? ' class="ma-projetee"' : ""}>
      <th scope="row">${f.date_facture ? dateCourte(f.date_facture) : vide}${f.commentaire ? `<small>${echapper(f.commentaire)}</small>` : ""}</th>
      <td class="ma-periode">${f.debut ? dateCourte(f.debut) : "?"} → ${dateCourte(f.fin)}</td>
      <td class="num">${nombre(f.jours)}</td>
      <td class="num">${index(f.index_debut, f.index_fin)}</td>
      ${deux ? `<td class="num ma-cadran2">${index(f.index_debut_2, f.index_fin_2)}</td>` : ""}
      <td class="num"><b>${nombre(f.volume)}</b></td>
      <td class="num">${decimal(f.par_jour)}</td>
      ${blocs.map((b) => `<td class="num montant">${f.montants[b.cle] === null || f.montants[b.cle] === undefined ? vide : euros(f.montants[b.cle])}</td>`).join("")}
      <td class="num montant ma-total"><b>${euros(f.total_calcule)}</b></td>
      <td class="num montant">${f.total_facture === null ? vide : euros(f.total_facture)}</td>
      <td class="num">${projetee ? vide : ecart(f.ecart)}</td>
      <td class="num">${prix(f.prix_unitaire, c.unite)}</td>
      ${c.mensualite_par_facture ? `<td class="num montant">${f.mensualite === null ? vide : euros(f.mensualite)}</td>`
    : `<td class="num montant">${f.reglees === null ? vide : euros(f.reglees)}</td><td class="num">${solde(f.solde)}</td>`}
      <td><span class="ma-statut">${f.statut}</span>${marques}</td>
      <td class="ep-actions">${actions}</td></tr>`;
  };
  const t = v.totaux_reels;
  return `<div class="cp-defile"><table class="table ma-table" id="ma-factures">
    <thead><tr><th scope="col">Facture</th><th scope="col">Période</th><th scope="col" class="num">Jours</th>
      <th scope="col" class="num">Index${deux ? " cadran 1" : ""}</th>${deux ? '<th scope="col" class="num">Cadran 2</th>' : ""}
      <th scope="col" class="num">${c.unite}</th><th scope="col" class="num">${c.unite} / jour</th>
      ${blocs.map((b) => `<th scope="col" class="num">${echapper(b.libelle)}</th>`).join("")}
      <th scope="col" class="num">Total calculé</th><th scope="col" class="num">Sur la facture</th><th scope="col" class="num">Écart</th>
      <th scope="col" class="num">Prix</th>${c.mensualite_par_facture ? '<th scope="col" class="num">Mensualité</th>'
    : '<th scope="col" class="num">Réglées</th><th scope="col" class="num">Solde</th>'}<th scope="col">Statut</th><th scope="col"></th></tr></thead>
    <tbody>${v.factures.map(ligne).join("")}</tbody>
    ${v.en_ce_moment.reelles ? `<tfoot><tr><th scope="row" colspan="${deux ? 5 : 4}">Factures reçues</th>
      <td class="num"><b>${nombre(t.volume)}</b></td><td></td>${blocs.map(() => "<td></td>").join("")}
      <td class="num montant">${euros(t.total_calcule)}</td><td class="num montant">${euros(t.total_facture)}</td>
      <td class="num">${ecart(t.ecart)}</td><td class="num">${prix(t.prix_unitaire, c.unite)}</td>
      ${c.mensualite_par_facture ? "<td></td>" : `<td class="num montant">${euros(t.reglees)}</td><td></td>`}<td></td><td></td></tr></tfoot>` : ""}
  </table></div>`;
}

// ================================================================== par année
function parAnnee(v) {
  const p = v.par_annee, unite = v.compteur.unite;
  const ligne = (l) => `<tr${l.statut === "projection" ? ' class="ma-projetee"' : ""}><th scope="row">${l.annee}</th>
      <td class="num">${nombre(l.volume)}</td><td class="num montant">${euros(l.facture)}</td>
      <td class="num">${prix(l.prix_unitaire, unite)}</td><td class="num montant">${euros(l.cout_par_mois)}</td>
      <td class="num">${l.evolution === null ? vide : fine(EVOLUTION.format(l.evolution))}</td>
      <td class="num montant">${l.preleve === null ? vide : euros(l.preleve)}</td><td class="num">${ecart(l.ecart)}</td>
      <td>${l.statut || vide}</td></tr>`;
  const total = (titre, x) => `<tr><th scope="row">${titre}</th><td class="num">${nombre(x.volume)}</td>
      <td class="num montant">${euros(x.facture)}</td><td></td><td></td><td></td>
      <td class="num montant">${x.preleve === null ? vide : euros(x.preleve)}</td><td></td><td></td></tr>`;
  return `<div class="cp-defile"><table class="table ma-table" id="ma-annees">
    <thead><tr><th scope="col">Année</th><th scope="col" class="num">${unite}</th><th scope="col" class="num">Facturé</th>
      <th scope="col" class="num">Prix</th><th scope="col" class="num">Coût / mois</th><th scope="col" class="num">Évolution</th>
      <th scope="col" class="num">Prélevé</th><th scope="col" class="num">Écart</th><th scope="col">Statut</th></tr></thead>
    <tbody>${p.lignes.map(ligne).join("") || '<tr><td colspan="9" class="tb-vide">Aucune facture.</td></tr>'}</tbody>
    ${p.lignes.length ? `<tfoot>${total("Total réel", p.reel)}${total("Total projeté", p.projection)}</tfoot>` : ""}
  </table></div>`;
}

// ================================================================== graphiques
const couleurBloc = (p, k) => (k < p.series.length ? p.series[k] : p.muted);

function grapheComposition(el, v, p) {
  const blocs = v.compteur.blocs, annees = v.composition.map((x) => String(x.annee));
  el.previousElementSibling.innerHTML = blocs.map((b, k) => `<li><span class="lg-pastille" style="background:${couleurBloc(p, k)}"></span>${echapper(b.libelle)}</li>`).join("");
  G.monter(el, {
    ...G.base(p), legend: { show: false },
    grid: { left: 6, right: 14, top: 12, bottom: 4, containLabel: true },
    xAxis: G.axeCategories(p, annees),
    yAxis: G.axeEuros(p),
    series: blocs.map((b, k) => ({
      type: "bar", name: b.libelle, stack: "facture", barMaxWidth: 30, emphasis: { disabled: true },
      itemStyle: { color: couleurBloc(p, k), borderColor: p.surface, borderWidth: 1 },
      data: v.composition.map((x) => x.montants[b.cle]),
    })),
  });
}

function grapheRythme(el, v, p) {
  const unite = v.compteur.unite, liste = v.rythme;
  const derniere = liste.map((r) => r.statut).lastIndexOf("réel");
  const recues = liste.map((r) => (r.statut === "réel" ? r.par_jour : null));
  const projetees = liste.map((r, i) => (r.statut === "projection" || i === derniere ? r.par_jour : null));
  el.previousElementSibling.innerHTML = `<li><span class="lg-pastille" style="background:${p.series[0]}"></span>Factures reçues</li>
    <li><span class="lg-pastille lg-pointille" style="color:${p.series[0]}"></span>Factures projetées</li>`;
  G.monter(el, {
    ...G.base(p), legend: { show: false },
    grid: { left: 6, right: 14, top: 12, bottom: 4, containLabel: true },
    tooltip: { ...G.bulleEuros(p), formatter: (points) => {
      const x = [].concat(points).find((y) => y.value !== null && y.value !== undefined);
      return x ? `<div style="font-size:12.5px;opacity:.75;margin-bottom:4px">fin le ${dateCourte(x.axisValue)}</div><b>${decimal(x.value)} ${unite} / jour</b>` : "";
    } },
    xAxis: G.axeCategories(p, liste.map((r) => r.fin), { libelles: (iso) => `${iso.slice(5, 7)}/${iso.slice(2, 4)}` }),
    yAxis: { ...G.axeEuros(p), axisLabel: { color: p.muted, fontSize: 12, formatter: (x) => decimal(x) } },
    series: [{ ...G.courbe(p.series[0], recues, { nom: "Factures reçues" }), symbol: "circle", symbolSize: 6 },
      G.courbe(p.series[0], projetees, { nom: "Factures projetées", pointille: true })],
  });
}

// ================================================================== saisie d'une facture
function champ(nom, libelle, valeur = "", { type = "text", requis = false, note = "", attributs = "" } = {}) {
  const mode = type === "montant" ? ' inputmode="decimal"' : "";
  return `<label class="field" data-champ="${nom}"><span>${libelle}</span><input type="${type === "montant" ? "text" : type}" name="${nom}"${mode}
    value="${echapper(valeur ?? "")}" autocomplete="off"${requis ? " required" : ""} ${attributs}>${note ? `<small>${note}</small>` : ""}</label>`;
}

function formulaire(v, f) {
  const c = v.compteur, deux = c.cadrans > 1;
  const recues = v.factures.filter((x) => x.statut === "réel");
  const rang = f ? recues.findIndex((x) => x.id === f.id) : recues.length;
  const precedente = rang > 0 ? recues[rang - 1] : null;
  const premiere = rang === 0;
  const neuf = !premiere && f && (f.index_debut !== precedente.index_fin
    || (deux && f.index_fin_2 !== null && f.index_debut_2 !== (precedente.index_fin_2 ?? 0)));
  const prochaine = v.prochaine || {};
  const depart = (n) => (f ? f[n] : null);
  return `<form id="ma-form" class="ma-form"${f ? ` data-id="${f.id}"` : ""} novalidate>
    <h2>${f ? `Modifier la facture du ${dateCourte(f.date_facture)}` : `Saisir une facture ${c.nom === "Eau" ? "d'eau" : "d'électricité"}`}</h2>
    <div class="ma-champs">
      ${champ("date_facture", "Date de facture", f ? f.date_facture : prochaine.date_facture, { type: "date", requis: true })}
      ${premiere ? champ("debut", "Début de période", f ? f.debut : "", { type: "date", note: "la première facture seulement" }) : ""}
      ${champ("fin", "Fin de période", f ? f.fin : prochaine.fin, { type: "date", requis: true })}
      ${premiere ? champ("index_depart", `Index de départ${deux ? " (cadran 1)" : ""}`, depart("index_debut"), { type: "number", attributs: 'min="0" step="1"' }) : ""}
      ${champ("index_fin", `Index de fin${deux ? " (cadran 1)" : ""}`, f ? f.index_fin : "", { type: "number", requis: true, attributs: 'min="0" step="1"' })}
      ${deux && premiere ? champ("index_depart_2", "Index de départ (cadran 2)", depart("index_debut_2"), { type: "number", attributs: 'min="0" step="1"' }) : ""}
      ${deux ? champ("index_fin_2", "Index de fin (cadran 2)", f ? f.index_fin_2 : "", { type: "number", note: "vide s'il n'y a qu'un cadran", attributs: 'min="0" step="1"' }) : ""}
    </div>
    ${premiere ? "" : `<label class="check ma-neuf"><input type="checkbox" name="nouveau"${neuf ? " checked" : ""}> Nouveau compteur (l'index repart d'une autre valeur)</label>
    <div class="ma-champs" id="ma-depart"${neuf ? "" : " hidden"}>
      ${champ("index_depart", `Index de départ${deux ? " (cadran 1)" : ""}`, neuf ? f.index_debut : "", { type: "number", attributs: 'min="0" step="1"' })}
      ${deux ? champ("index_depart_2", "Index de départ (cadran 2)", neuf ? f.index_debut_2 : "", { type: "number", attributs: 'min="0" step="1"' }) : ""}
    </div>`}
    <div class="ma-champs">
      ${c.blocs.map((b) => champ(b.cle, b.libelle, f ? pourChamp(f.montants[b.cle]) : "", { type: "montant" })).join("")}
      ${champ("total_facture", "Total sur la facture", f ? pourChamp(f.total_facture) : "", { type: "montant" })}
      ${c.mensualite_par_facture ? champ("mensualite", "Mensualité", f ? pourChamp(f.mensualite) : pourChamp(v.en_ce_moment.mensualite), { type: "montant" })
    : champ("reglees", "Mensualités réglées", f ? pourChamp(f.reglees) : "", { type: "montant" })}
    </div>
    <label class="check"><input type="checkbox" name="exceptionnelle"${f?.exceptionnelle ? " checked" : ""}> Facture exceptionnelle (une fuite…) : pas de référence pour les projections</label>
    ${champ("commentaire", "Commentaire", f ? f.commentaire : "")}
    <p class="ma-erreur" role="alert"></p>
    <div class="inline-actions"><button class="btn btn-primary" type="submit">Enregistrer</button>
      <button class="btn btn-ghost" type="button" data-action="fermer">Annuler</button></div>
  </form>`;
}

function lireFormulaire(form, v) {
  const c = v.compteur;
  const entier = (nom) => {
    const champs = form.elements[nom];
    if (!champs || champs.closest("[hidden]") || champs.value.trim() === "") return null;
    const n = Number(champs.value);
    if (!Number.isInteger(n) || n < 0) throw new Error(`${champs.closest("label").querySelector("span").textContent} : un nombre entier positif.`);
    return n;
  };
  const montant = (nom) => {
    const champs = form.elements[nom];
    if (!champs) return null;
    const n = versCentimes(champs.value);
    if (Number.isNaN(n)) throw new Error(`${champs.closest("label").querySelector("span").textContent} : montant illisible.`);
    return n;
  };
  if (!form.date_facture.value || !form.fin.value) throw new Error("Saisis la date de facture et la fin de période.");
  const indexFin = entier("index_fin");
  if (indexFin === null) throw new Error("Saisis l'index de fin.");
  return {
    date_facture: form.date_facture.value, fin: form.fin.value, index_fin: indexFin,
    debut: form.debut?.value || null, index_depart: entier("index_depart"),
    index_fin_2: entier("index_fin_2"), index_depart_2: entier("index_depart_2"),
    montants: Object.fromEntries(c.blocs.map((b) => [b.cle, montant(b.cle)])),
    total_facture: montant("total_facture"), mensualite: montant("mensualite"), reglees: montant("reglees"),
    exceptionnelle: form.exceptionnelle.checked, commentaire: form.commentaire.value.trim(),
  };
}

/** Les champs d'une facture lue dans un PDF ; l'index de départ ne compte que s'il ne suit pas la facture d'avant
 * (première facture, ou nouveau compteur). */
function preremplir(form, v, lecture) {
  const c = lecture.champs, valeurs = {};
  for (const k of ["date_facture", "debut", "fin", "index_fin", "index_fin_2"]) if (c[k] !== undefined) valeurs[k] = String(c[k]);
  for (const [k, m] of Object.entries(c.montants || {})) valeurs[k] = pourChamp(m);
  for (const k of ["total_facture", "mensualite"]) if (c[k] !== undefined) valeurs[k] = pourChamp(c[k]);
  const avant = v.factures.filter((x) => x.statut === "réel" && x.fin < c.fin).at(-1);
  const suit = avant && (c.index_depart === undefined || c.index_depart === avant.index_fin)
    && (c.index_depart_2 === undefined || c.index_depart_2 === (avant.index_fin_2 ?? 0));
  if (!suit) {
    if (form.nouveau && avant) { form.nouveau.checked = true; form.querySelector("#ma-depart").hidden = false; }
    for (const k of ["index_depart", "index_depart_2"]) if (c[k] !== undefined) valeurs[k] = String(c[k]);
  }
  documents.preremplir(form, valeurs, lecture);
}

const jourLong = (iso) => `${Number(iso.slice(8, 10))} ${MOIS[Number(iso.slice(5, 7)) - 1]} ${iso.slice(0, 4)}`;

/** Le nouvel échéancier lu dans la facture : ce qui sera prélevé, et la charge fixe à mettre à jour (cochée d'office). */
function blocEcheancier(v, echeances) {
  const total = echeances.reduce((s, e) => s + e.montant, 0);
  const proposees = v.charges.filter((c) => c.propose);
  const choisie = proposees[0]?.id ?? null;
  const nom = (c) => `${echapper(c.libelle)} : ${euros(c.montant)}${c.periodicite ? `, ${echapper(c.periodicite)}` : ""}`;
  return `<fieldset class="ma-echeancier" id="ma-echeancier"><legend>${icone("calendar")}Échéancier lu dans la facture</legend>
    <ul>${echeances.map((e) => `<li><span>${jourLong(e.date)}${e.solde ? " <small>solde de la facture</small>" : ""}</span><b class="montant">${euros(e.montant)}</b></li>`).join("")}
      <li class="ma-ech-total"><span>Total</span><b class="montant">${euros(total)}</b></li></ul>
    <label class="check"><input type="checkbox" name="poser_echeancier" checked> Mettre à jour mes charges fixes avec cet échéancier</label>
    <div data-ech-suite><label class="field"><span>Charge à remplacer</span><select name="ech_charge">
      ${v.charges.map((c) => `<option value="${c.id}"${c.id === choisie ? " selected" : ""}>${nom(c)}</option>`).join("")}
      <option value=""${choisie === null ? " selected" : ""}>Aucune : créer la charge « ${echapper(v.compteur.nom)} »</option></select>
      <small>L'ancien montant reste jusqu'à la première échéance.</small></label>
    ${proposees.map((c) => `<label class="check" data-ech-doublon="${c.id}"><input type="checkbox" name="ech_pause" value="${c.id}"> Mettre en pause « ${nom(c)} » (même poste)</label>`).join("")}</div>
  </fieldset>`;
}

function brancherEcheancier(form) {
  const maj = () => {
    form.querySelector("[data-ech-suite]").hidden = !form.poser_echeancier.checked;
    form.querySelectorAll("[data-ech-doublon]").forEach((l) => { l.hidden = l.dataset.echDoublon === form.ech_charge.value; });
  };
  form.poser_echeancier.addEventListener("change", maj);
  form.ech_charge.addEventListener("change", maj);
  maj();
}

const lireEcheancier = (form, echeances) => (form.poser_echeancier?.checked ? {
  echeances, charge_id: form.ech_charge.value ? Number(form.ech_charge.value) : null,
  pauses: [...form.querySelectorAll("[data-ech-doublon]:not([hidden]) input:checked")].map((x) => Number(x.value)),
} : null);

function ouvrirSaisie(conteneur, v, f, redessiner, lecture = null) {
  const dialogue = conteneur.querySelector("#ma-dialogue");
  dialogue.innerHTML = formulaire(v, f);
  const form = dialogue.querySelector("#ma-form");
  form.nouveau?.addEventListener("change", () => { form.querySelector("#ma-depart").hidden = !form.nouveau.checked; });
  if (lecture) preremplir(form, v, lecture);
  // un échéancier déjà terminé (une vieille facture) ne change plus rien aux charges
  const echeances = lecture?.champs.echeancier || [];
  if (echeances.length && echeances.at(-1).date >= new Date().toLocaleDateString("sv-SE")) {
    form.querySelector(".ma-erreur").insertAdjacentHTML("beforebegin", blocEcheancier(v, echeances));
    brancherEcheancier(form);
  }
  form.querySelector("[data-action='fermer']").addEventListener("click", () => dialogue.close());
  form.addEventListener("submit", async (ev) => {
    ev.preventDefault();
    const erreur = form.querySelector(".ma-erreur");
    erreur.textContent = "";
    try {
      const corps = { ...lireFormulaire(form, v), depuis_pdf: documents.depuisPdf(form),
        echeancier: lireEcheancier(form, echeances) };
      const url = `/api/maison/${v.compteur.id}/factures`;
      if (form.dataset.id) await api.put(`${url}/${form.dataset.id}`, corps); else await api.post(url, corps);
      dialogue.close();
      api.toast(`${form.dataset.id ? "Facture modifiée" : "Facture enregistrée"}${corps.echeancier ? ", charges fixes mises à jour" : ""}.`, "ok");
      await redessiner();
    } catch (err) {
      erreur.textContent = err.message;
    }
  });
  dialogue.showModal();
  form.querySelector("input[name='index_fin']").focus();
}

// ================================================================== la page
export async function afficher(conteneur, parametres) {
  const id = parametres.page.id;
  const v = await api.get(`/api/maison/${id}`);
  const c = v.compteur, recues = v.en_ce_moment.reelles;
  const redessiner = () => afficher(conteneur, parametres).catch(echec);
  const prochaine = v.prochaine ? `prochaine facture attendue vers le ${dateCourte(v.prochaine.date_facture || v.prochaine.fin)}` : "";
  // Tout vit dans .ma-page, recréée à chaque rendu : ses écouteurs disparaissent avec elle (#page sert à toutes les
  // pages, un écouteur posé dessus survivrait au redessin et à la page suivante).
  conteneur.innerHTML = `<div class="ma-page">
    <div class="head"><div><h1>${echapper(c.nom)}</h1>
      <div class="head-sub">${recues ? `${recues} facture${recues > 1 ? "s" : ""} reçue${recues > 1 ? "s" : ""}${prochaine ? ` ; ${prochaine}` : ""}.`
    : "Saisis tes factures : Pécule enchaîne les index et projette les suivantes."}</div></div>
      <div class="head-tools">${documents.bouton()}<button type="button" class="btn btn-primary" id="ma-saisir" data-action="saisir">${icone("plus")}Saisir une facture</button></div></div>
    <section id="lp-apercu" aria-live="polite"></section>
    ${tuiles(v)}
    <div class="an-pile">
      <section class="card tb-carte"><h2>Hypothèses</h2>
        ${lire(`<p>Les factures projetées reprennent la même période de l'année précédente : le volume suit la dérive du
          volume, le coût la dérive du prix${c.mensualite_par_facture ? " (la régularisation de la facture de référence est retirée)" : " et du volume"}.
          La sous-catégorie rattachée donne ce que le journal a payé (« prélevé »). La consommation et le prix de référence
          se calculent sur les ${c.factures_par_an > 1 ? "deux dernières années" : "trois dernières factures"} reçues.</p>`)}
        ${hypotheses(v)}</section>
      <section class="card tb-carte"><h2>Chaque facture</h2>
        ${lire(`<p>Chaque facture part de l'index où la précédente s'est arrêtée : le volume est la différence des index
          (« nouveau compteur » quand l'index repart d'une autre valeur). Le total calculé additionne les montants saisis ;
          l'écart avec le total imprimé devrait valoir 0. Les factures projetées, en retrait, prolongent les reçues ; une
          facture exceptionnelle (une fuite) ne sert pas de référence.</p>`)}
        ${factures(v)}</section>
      <section class="card tb-carte"><h2>Par année</h2>
        ${lire(`<p>Les factures datées dans l'année : volume, montant facturé, et ce que le journal a prélevé dans la
          sous-catégorie rattachée (seulement pour les années couvertes par le journal). L'écart n'a de sens que pour une
          année réelle.</p>`)}
        ${parAnnee(v)}</section>
      <div class="tb-graphiques ma-graphiques">
        <section class="card tb-carte"><h2>Composition de la facture par année</h2>
          <p class="an-note"><span>Factures reçues, un bloc par couleur.</span></p>
          <ul class="lg-legende"></ul><div class="tb-graphique" id="ma-g-composition"></div></section>
        <section class="card tb-carte"><h2>Rythme de consommation</h2>
          <p class="an-note"><span>${c.unite} par jour de chaque facture ; en pointillé, les projetées.</span></p>
          <ul class="lg-legende"></ul><div class="tb-graphique" id="ma-g-rythme"></div></section>
      </div>
    </div>
    <dialog class="ma-dialogue" id="ma-dialogue" aria-label="Saisir une facture"></dialog></div>`;
  const racine = conteneur.querySelector(".ma-page");

  const p = G.palette();
  if (recues >= 2) {
    grapheComposition(conteneur.querySelector("#ma-g-composition"), v, p);   // deux factures reçues : une année au moins
    grapheRythme(conteneur.querySelector("#ma-g-rythme"), v, p);
  } else {
    conteneur.querySelectorAll(".ma-graphiques .lg-legende").forEach((el) => el.remove());
    conteneur.querySelectorAll(".tb-graphique").forEach((el) => { el.outerHTML = '<p class="tb-vide">Les graphiques viendront avec la deuxième facture.</p>'; });
  }

  racine.addEventListener("click", async (ev) => {
    const bouton = ev.target.closest("[data-action]");
    if (!bouton || bouton.closest("#ma-dialogue")) return;
    const action = bouton.dataset.action;
    const f = v.factures.find((x) => String(x.id) === bouton.dataset.id);
    if (action === "saisir") ouvrirSaisie(conteneur, v, null, redessiner);
    else if (action === "modifier" && f) ouvrirSaisie(conteneur, v, f, redessiner);
    else if (action === "rattacher") { ev.preventDefault(); conteneur.querySelector("#ma-hypotheses select").focus(); }
    else if (action === "supprimer" && f) {
      if (!confirm(`Supprimer la facture du ${dateCourte(f.date_facture)} ? Les projections seront recalculées.`)) return;
      try {
        await api.del(`/api/maison/${id}/factures/${f.id}`);
        api.toast("Facture supprimée.", "ok");
        await redessiner();
      } catch (err) { echec(err); }
    }
  });

  documents.brancher(racine, racine.querySelector("#lp-apercu"));
  const lecture = documents.reprendre(parametres.query.get("lecture"));
  if (lecture?.page === id) {
    const existante = lecture.existant === null ? null : v.factures.find((x) => x.id === lecture.existant) || null;
    ouvrirSaisie(conteneur, v, existante, redessiner, lecture);
  }

  conteneur.querySelector("#ma-hypotheses").addEventListener("submit", async (ev) => {
    ev.preventDefault();
    const form = ev.currentTarget;
    const taux = (nom) => {
      const n = Number(String(form.elements[nom].value).replace(",", ".").replace(/\s/g, "") || 0);
      if (!Number.isFinite(n)) throw new Error("Une dérive est un pourcentage, comme 3 ou -1,5.");
      return n / 100;
    };
    try {
      const couple = form.couple.value ? JSON.parse(form.couple.value) : { categorie: null, sous_categorie: null };
      const mensualite = form.mensualite ? versCentimes(form.mensualite.value) : v.hypotheses.mensualite;
      if (Number.isNaN(mensualite)) throw new Error("Mensualité illisible.");
      await api.put(`/api/maison/${id}/reglages`, { derive_prix: taux("derive_prix"), derive_volume: taux("derive_volume"),
        mensualite, ...couple });
      api.toast("Hypothèses enregistrées.", "ok");
      await redessiner();
    } catch (err) { echec(err); }
  });
}

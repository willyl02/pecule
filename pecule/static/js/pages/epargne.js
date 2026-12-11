// Épargne : les livrets du foyer, leur solde au 1er janvier et leur solde relevé (saisis sur place, par année), les
// versements et retraits de l'année, les intérêts projetés et le contrôle d'attribution (docs/reference/epargne.md).
import * as api from "../api.js";
import { dateCourte, echapper, euros, pourChamp, versCentimes } from "../format.js";
import * as G from "../graphiques.js";
import { icone } from "../icones.js";

const TAUX = new Intl.NumberFormat("fr-FR", { style: "percent", minimumFractionDigits: 1, maximumFractionDigits: 2 });
const echec = (err) => api.toast(err.message, "erreur");
const couple = (c) => `${c.categorie} / ${c.sous_categorie}`;
const tauxEnTexte = (t) => (t === null || t === undefined ? "" : String(Number((t * 100).toFixed(4))).replace(".", ","));

/** « 3,5 » ou « 3,5 % » → 0.035 ; vide → null ; illisible → NaN. */
function versTaux(texte) {
  const propre = (texte || "").replace(/[\s%]/g, "").replace(",", ".");
  if (!propre) return null;
  const v = Number(propre);
  return Number.isFinite(v) ? Number((v / 100).toFixed(6)) : NaN;
}

/** Le type et le taux propre d'un livret, « Livret enfant · 3,5 % ». */
function reglagesLivret(l) {
  return [l.type, l.taux_propre === null || l.taux_propre === undefined ? "" : TAUX.format(l.taux_propre)].filter(Boolean).join(" · ");
}

function lire(texte) {
  return `<details class="tb-lire"><summary>${icone("info")}Comment lire</summary>${texte}</details>`;
}

function tuiles(e, annee) {
  const t = (titre, valeur, note, id = "") => `<div class="tb-tuile"${id ? ` id="${id}"` : ""}><span class="tb-titre">${titre}</span>
    <b class="tb-valeur">${valeur}</b>${note ? `<small>${note}</small>` : ""}</div>`;
  const taux = e.taux === null || e.taux === undefined
    ? `<a class="ep-a-renseigner" href="#/reglages?section=hypotheses">${icone("warning")}taux à renseigner</a>`
    : TAUX.format(e.taux).replace(/\s/g, " ");
  return `<div class="tb-tuiles" id="ep-tuiles">
    ${t("Total au 1er janvier", `<span class="montant">${euros(e.totaux.solde_debut)}</span>`, `${annee}, tous livrets`)}
    ${t("Estimé aujourd'hui", `<span class="montant">${euros(e.estime_aujourd_hui)}</span>`, "versements et retraits compris")}
    ${t("Projeté au 31 décembre", `<span class="montant">${euros(e.projete_fin)}</span>`, "avec les intérêts de l'année")}
    ${t("Taux du livret", taux, e.taux === null || e.taux === undefined ? "dans Réglages → Hypothèses" : "hypothèse de calcul")}
  </div>`;
}

/** Une cellule de solde saisissable : un bouton qui devient un champ (Entrée enregistre, Échap annule). */
function saisissable(l, champ, libelle) {
  const v = l[champ];
  const affiche = v === null || v === undefined ? '<span class="an-zero">à saisir</span>' : `<span class="montant">${euros(v)}</span>`;
  const origine = champ === "solde_debut" && l.origine_debut !== "saisi" && l.origine_debut !== "aucun";
  const reporte = origine ? `<small class="ep-reporte">${echapper(l.origine_debut)}</small>` : "";
  return `<button type="button" class="ep-saisie" data-champ="${champ}" data-id="${l.id}" title="${libelle} : cliquer pour saisir">${affiche}</button>${reporte}`;
}

/** Sous le nom usuel : le titulaire, le type et le taux propre ; sans nom usuel, le titulaire est déjà le titre. */
function details(l) {
  return [l.nom ? l.titulaire : "", reglagesLivret(l)].filter(Boolean).join(" · ");
}

/** Sous le solde estimé : ce qu'il reste avant le plafond, ou de combien il est dépassé. */
function plafond(l) {
  if (l.plafond === null || l.plafond === undefined) return "";
  const titre = `Plafond de versements : ${euros(l.plafond)}`;
  if (l.reste_plafond < 0) {
    return `<small class="ep-reporte ep-plafond ep-depasse" title="${titre}">${icone("warning")}dépasse le plafond de <span class="montant">${euros(-l.reste_plafond)}</span></small>`;
  }
  return `<small class="ep-reporte ep-plafond" title="${titre}">reste <span class="montant">${euros(l.reste_plafond)}</span> avant le plafond</small>`;
}

function ecart(v) {
  if (v === null || v === undefined) return '<span class="an-zero">–</span>';
  if (!v) return '<span class="ca-ok">0 €</span>';
  return `<span class="ep-ecart">${icone("warning")}<span class="montant">${euros(v, { signe: true })}</span> écart</span>`;
}

function tableau(e, annee) {
  const ligne = (l) => `<tr data-id="${l.id}">
      <th scope="row"><a class="ep-lien" href="#/livret?id=${l.id}" title="Ouvrir le tableau de bord du livret">${echapper(l.nom || l.titulaire)}</a>${details(l) ? `<small class="ep-type">${echapper(details(l))}</small>` : ""}<small>${echapper(couple(l))}</small></th>
      <td class="num">${saisissable(l, "solde_debut", `Solde au 1er janvier ${annee}`)}</td>
      <td class="num montant">${euros(l.versements)}</td>
      <td class="num montant">${euros(l.retraits)}</td>
      <td class="num"><span class="montant">${euros(l.solde_estime)}</span>${plafond(l)}</td>
      <td class="num montant">${euros(l.interets)}</td>
      <td class="num"><b class="montant">${euros(l.solde_fin)}</b></td>
      <td class="num">${saisissable(l, "solde_releve", `Solde relevé ${annee}`)}</td>
      <td class="num">${ecart(l.ecart)}</td>
      <td class="ep-actions"><button type="button" class="btn btn-ghost btn-icone" data-action="solde-a-date" data-id="${l.id}" title="Solde à une date">${icone("calendar", "Solde à une date")}</button>
        <button type="button" class="btn btn-ghost btn-icone" data-action="modifier" data-id="${l.id}" title="Modifier le livret">${icone("pencil", "Modifier")}</button>
        <button type="button" class="btn btn-ghost btn-icone btn-danger" data-action="supprimer" data-id="${l.id}" title="Supprimer le livret">${icone("trash", "Supprimer")}</button></td>
    </tr>`;
  const t = e.totaux;
  return `<div class="cp-defile"><table class="table ep-table" id="ep-table">
      <thead><tr><th scope="col">Livret</th><th scope="col" class="num">Au 1er janvier</th><th scope="col" class="num">Versements</th>
        <th scope="col" class="num">Retraits</th><th scope="col" class="num">Solde estimé</th><th scope="col" class="num">Intérêts projetés</th>
        <th scope="col" class="num">Au 31/12</th><th scope="col" class="num">Solde relevé</th><th scope="col" class="num">Écart</th><th scope="col"></th></tr></thead>
      <tbody>${e.livrets.map(ligne).join("") || '<tr><td colspan="10" class="tb-vide">Aucun livret : ajoute le premier ci-dessous.</td></tr>'}</tbody>
      ${e.livrets.length ? `<tfoot><tr><th scope="row">Total</th>${["solde_debut", "versements", "retraits", "solde_estime", "interets", "solde_fin", "solde_releve"]
    .map((k) => `<td class="num montant">${euros(t[k])}</td>`).join("")}<td></td><td></td></tr></tfoot>` : ""}
    </table></div>`;
}

function parTitulaire(e) {
  if (e.par_titulaire.length < 2) return "";
  return `<h3 class="ep-titre">Par titulaire</h3><dl class="ep-controle" id="ep-par-titulaire">${e.par_titulaire.map((t) => `<div>
      <dt>${echapper(t.titulaire)} · ${t.livrets} livret${t.livrets > 1 ? "s" : ""}</dt>
      <dd class="montant">${euros(t.solde_estime)}</dd><small class="ep-reporte">au 31/12 : <span class="montant">${euros(t.solde_fin)}</span></small></div>`).join("")}</dl>`;
}

function controle(e, annee) {
  const categories = [...new Set(e.sous_categories_epargne.map((c) => c.categorie))];
  const liens = categories.map((c) => `<a href="#/journal?${new URLSearchParams({ categorie: c })}">${echapper(c)}</a>`).join(", ");
  return `<div id="ep-controle"><dl class="ep-controle">
      <div><dt>Mouvements d'épargne du journal</dt><dd class="montant">${euros(e.mouvements)}</dd></div>
      <div><dt>Dont attribué aux livrets</dt><dd class="montant">${euros(e.attribue)}</dd></div>
      <div class="${e.a_reclasser ? "ep-reste" : ""}"><dt>Reste à reclasser</dt><dd>${e.a_reclasser
  ? `<span class="ep-ecart">${icone("warning")}<span class="montant">${euros(e.a_reclasser)}</span></span>` : '<span class="montant">0,00 €</span>'}</dd></div>
    </dl>
    <p class="an-note"><span>${categories.length ? `Les opérations de ${annee} au journal : ${liens}.` : "Aucune catégorie de nature Épargne dans tes catégories."}</span></p></div>`;
}

function formulaire(e, livret = null) {
  const pris = new Set(e.livrets.filter((l) => !livret || l.id !== livret.id).map((l) => couple(l)));
  const libres = e.sous_categories_epargne.filter((c) => !pris.has(couple(c)));
  const id = livret ? "ep-modifier" : "ep-ajouter";
  if (!libres.length && !e.categories_epargne.length) {
    return `<p class="an-note" id="${id}">${icone("info")}<span>Un livret se rattache à une catégorie de nature Épargne : crée-la dans
      <a href="#/reglages?section=categories">Réglages → Catégories</a>.</span></p>`;
  }
  // Chaque livret a sa sous-catégorie (c'est elle qui lui attribue les virements) : on peut en créer une sur place.
  const nouvelles = e.categories_epargne.map((cat) => `<option value="${echapper(JSON.stringify({ categorie: cat, nouvelle: true }))}">＋ Nouvelle sous-catégorie${e.categories_epargne.length > 1 ? ` dans « ${echapper(cat)} »` : "…"}</option>`);
  const options = [...libres.map((c) => `<option value="${echapper(JSON.stringify(c))}"${livret && couple(c) === couple(livret) ? " selected" : ""}>${echapper(couple(c))}</option>`), ...nouvelles].join("");
  const types = ['<option value="">Non précisé</option>', ...e.types.map((t) => `<option${livret?.type === t ? " selected" : ""}>${echapper(t)}</option>`)].join("");
  const tauxLivretA = e.taux === null || e.taux === undefined ? "à régler dans les Hypothèses" : TAUX.format(e.taux);
  return `<form class="ep-form" id="${id}"${livret ? ` data-id="${livret.id}"` : ""}>
      <label class="field"><span>Nom usuel (facultatif)</span><input type="text" name="nom" maxlength="60" autocomplete="off"
        placeholder="ex. Livret de vacances" value="${echapper(livret?.nom || "")}"></label>
      <label class="field"><span>Titulaire (à qui il appartient)</span><input type="text" name="titulaire" list="ep-titulaires" required autocomplete="off"
        placeholder="Choisir ou taper un nom" value="${echapper(livret?.titulaire || "")}"></label>
      <label class="field"><span>Type</span><select name="type">${types}</select></label>
      <label class="field"><span>Taux propre (%)</span><input type="text" name="taux" inputmode="decimal" autocomplete="off"
        placeholder="vide : Livret A, ${echapper(tauxLivretA)}" value="${tauxEnTexte(livret?.taux_propre)}"></label>
      <label class="field"><span>Plafond (facultatif)</span><input type="text" name="plafond" inputmode="decimal" autocomplete="off"
        placeholder="ex. 22 950" value="${pourChamp(livret?.plafond ?? null)}"></label>
      <label class="field"><span>Sous-catégorie rattachée</span><select name="couple" required>${options}</select></label>
      <label class="field ep-nouvelle" hidden><span>Nom de la nouvelle sous-catégorie</span><input type="text" name="nouvelle_sc"
        autocomplete="off" placeholder="ex. Livret A Enfant"></label>
      <div class="inline-actions"><button class="btn btn-primary" type="submit">${livret ? "Enregistrer" : `${icone("plus")}Ajouter le livret`}</button>
        ${livret ? '<button class="btn btn-ghost" type="button" data-action="annuler">Annuler</button>' : ""}</div>
    </form>`;
}

async function enregistrerLivret(f) {
  const c = JSON.parse(f.couple.value);
  const taux = versTaux(f.taux.value);
  if (Number.isNaN(taux)) throw new Error("Taux illisible : écris par exemple 3,5 pour 3,5 %.");
  const plafond = versCentimes(f.plafond.value);
  if (Number.isNaN(plafond)) throw new Error("Plafond illisible : écris par exemple 22 950.");
  const corps = { plafond, nom: f.nom.value || null, titulaire: f.titulaire.value, categorie: c.categorie, type: f.type.value || null, taux,
    sous_categorie: c.nouvelle ? f.nouvelle_sc.value : c.sous_categorie, nouvelle_sous_categorie: Boolean(c.nouvelle) };
  if (f.dataset.id) await api.put(`/api/livrets/${f.dataset.id}`, corps);
  else await api.post("/api/livrets", corps);
}

/** Le champ de la nouvelle sous-catégorie : visible quand on la choisit, proposé d'après le nom usuel (ou le type et le
 * titulaire) tant qu'on ne l'a pas tapé soi-même. Le plafond réglementaire du type est proposé de même. */
function brancherAides(f, plafondsUsuels) {
  let plafondTape = f.plafond.value !== "";
  let plafondPropose = "";
  f.plafond.addEventListener("input", () => { plafondTape = true; });
  f.type.addEventListener("change", () => {
    if (plafondTape && f.plafond.value !== plafondPropose) return;
    plafondTape = false;
    plafondPropose = pourChamp(plafondsUsuels[f.type.value] ?? null);
    f.plafond.value = plafondPropose;
  });
  const zone = f.querySelector(".ep-nouvelle");
  let tape = false;
  const proposer = () => { if (!tape) f.nouvelle_sc.value = f.nom.value.trim() || `${f.type.value} ${f.titulaire.value}`.trim(); };
  const montrer = () => { zone.hidden = !JSON.parse(f.couple.value).nouvelle; };
  f.nouvelle_sc.addEventListener("input", () => { tape = true; });
  f.nom.addEventListener("input", proposer);
  f.titulaire.addEventListener("input", proposer);
  f.type.addEventListener("change", proposer);
  f.couple.addEventListener("change", montrer);
  proposer();
  montrer();
}

// ------------------------------------------------------------------ patrimoine (spec lot 6 § 6.4)
const MOIS_COURTS = ["janv.", "févr.", "mars", "avr.", "mai", "juin", "juil.", "août", "sept.", "oct.", "nov.", "déc."];
const COMPOSANTES = [["comptes", "Comptes"], ["livrets", "Livrets"], ["biens", "Biens"], ["dettes", "Dettes"]];
const nomMoisCourt = (m) => `${MOIS_COURTS[Number(m.slice(5, 7)) - 1]} ${m.slice(2, 4)}`;

function legendePatrimoine(p) {
  const items = [...COMPOSANTES.map(([, nom], i) => [p.series[i], nom, ""]), [p.ink, "Net", "ligne"]];
  return `<ul class="lg-legende" id="pa-legende">${items.map(([couleur, nom, forme]) => `<li><span class="lg-pastille${forme ? ` lg-${forme}` : ""}"
    style="background:${couleur}"></span>${nom}</li>`).join("")}</ul>`;
}

function cartePatrimoine(pa, p) {
  const a = pa.actuel;
  const tuile = (titre, valeur, note) => `<div class="tb-tuile"><span class="tb-titre">${titre}</span>
    <b class="tb-valeur">${valeur}</b>${note ? `<small>${note}</small>` : ""}</div>`;
  const evolution = pa.evolution
    ? tuile(`Évolution depuis ${nomMoisCourt(pa.evolution.depuis)}`, `<span class="montant">${euros(pa.evolution.ecart, { signe: true })}</span>`,
      "du patrimoine net")
    : tuile("Évolution", '<span class="an-zero">–</span>', "un seul mois au journal");
  const tuiles = a ? `<div class="tb-tuiles" id="pa-tuiles">
      ${tuile("Patrimoine net", `<span class="montant">${euros(a.net)}</span>`, `au relevé du ${dateCourte(pa.au)}`)}
      ${evolution}
      ${tuile("Comptes et livrets", `<span class="montant">${euros(a.comptes + a.livrets)}</span>`, `dont ${euros(a.livrets)} en livrets`)}
      ${tuile("Biens moins dettes", `<span class="montant">${euros(a.biens - a.dettes)}</span>`, `${euros(a.biens)} de biens, ${euros(a.dettes)} de dettes`)}
    </div>` : '<p class="tb-vide">Le journal est vide : le patrimoine se calcule à partir des opérations importées.</p>';
  const sansDepart = pa.comptes_sans_depart.length ? `<p class="tb-attention">${icone("warning")}<span>${pa.comptes_sans_depart.map(echapper).join(", ")} :
      pas de solde de départ, la courbe des comptes part de 0. Renseigne-le dans le
      <a href="#/tableau-de-bord">rapprochement du Tableau de bord</a>.</span></p>` : "";
  const lignes = pa.elements.map((x) => `<tr data-id="${x.id}"><th scope="row">${echapper(x.nom)}</th>
      <td>${x.genre === "bien" ? "Bien" : "Dette"}</td>
      <td class="num">${x.derniere ? `<span class="montant">${euros(x.derniere.valeur)}</span><small class="ep-reporte">au ${dateCourte(x.derniere.date)}</small>`
    : '<span class="an-zero">aucune valeur</span>'}</td>
      <td class="ep-actions"><button type="button" class="btn btn-ghost btn-icone" data-action="nouvelle-valeur" data-id="${x.id}" title="Nouvelle valeur">${icone("plus", "Nouvelle valeur")}</button>
        <button type="button" class="btn btn-ghost btn-icone" data-action="modifier" data-id="${x.id}" title="Modifier">${icone("pencil", "Modifier")}</button>
        <button type="button" class="btn btn-ghost btn-icone btn-danger" data-action="supprimer" data-id="${x.id}" title="Supprimer">${icone("trash", "Supprimer")}</button></td></tr>`).join("");
  return `<section class="card tb-carte" id="ep-patrimoine"><h2>Patrimoine</h2>
      ${lire(`<p>Tout ce que le foyer possède, moins ce qu'il doit, à chaque fin de mois depuis le début du journal (le
        dernier point est daté du dernier relevé). <b>Comptes</b> : le solde des comptes courants (solde de départ du
        rapprochement et opérations). <b>Livrets</b> : ceux de cette page. <b>Biens</b> et <b>dettes</b> : ce que tu
        saisis ci-dessous (la maison estimée, le capital restant dû d'un prêt…) ; entre deux valeurs, Pécule trace une
        ligne droite, après la dernière la valeur reste. Les cartes à débit différé ne comptent pas : leurs achats sont
        réglés le mois suivant.</p>`)}
      ${tuiles}
      ${a ? `${legendePatrimoine(p)}<div class="td-graphique" id="pa-graphique" role="img" aria-label="Patrimoine mois par mois"></div>` : ""}
      ${sansDepart}
      <h3 class="ep-titre">Biens et dettes</h3>
      ${pa.elements.length ? `<div class="cp-defile"><table class="table ep-table" id="pa-elements">
        <thead><tr><th scope="col">Nom</th><th scope="col">Bien ou dette</th><th scope="col" class="num">Dernière valeur</th><th scope="col"></th></tr></thead>
        <tbody>${lignes}</tbody></table></div>`
    : '<p class="tb-vide" id="pa-elements">Aucun bien ni dette : la maison, une voiture, un prêt… se saisissent ici.</p>'}
      <div class="inline-actions"><button type="button" class="btn" id="pa-ajouter">${icone("plus")}Ajouter un bien ou une dette</button></div>
      <dialog class="ma-dialogue" id="pa-dialogue"></dialog>
    </section>`;
}

function graphiquePatrimoine(pa, p) {
  const el = document.getElementById("pa-graphique");
  if (!el || typeof echarts === "undefined") return;
  const series = COMPOSANTES.map(([cle, nom], i) => ({
    ...G.barres(p.series[i], pa.mois.map((m) => (cle === "dettes" ? -m[cle] : m[cle])), { nom, pile: "patrimoine" }),
    itemStyle: { color: p.series[i], borderColor: p.surface, borderWidth: 1 },
  }));
  series.push(G.courbe(p.ink, pa.mois.map((m) => m.net), { nom: "Net" }));
  G.monter(el, { ...G.base(p), legend: { show: false }, xAxis: G.axeCategories(p, pa.mois.map((m) => nomMoisCourt(m.mois))),
    yAxis: G.axeEuros(p), series });
}

function formulairePatrimoine(mode, x) {
  const aujourdhui = new Date();
  const jour = `${aujourdhui.getFullYear()}-${String(aujourdhui.getMonth() + 1).padStart(2, "0")}-${String(aujourdhui.getDate()).padStart(2, "0")}`;
  const titre = { ajouter: "Ajouter un bien ou une dette", modifier: `Modifier « ${echapper(x?.nom || "")} »`,
    valeur: `Nouvelle valeur — ${echapper(x?.nom || "")}` }[mode];
  const identite = `<label class="field"><span>Nom</span><input type="text" name="nom" required maxlength="80" autocomplete="off"
      value="${echapper(x?.nom || "")}" placeholder="ex. Maison, Prêt immobilier"></label>
    <label class="field"><span>Bien ou dette</span><select name="genre">
      <option value="bien"${x?.genre === "dette" ? "" : " selected"}>Bien</option><option value="dette"${x?.genre === "dette" ? " selected" : ""}>Dette</option></select></label>`;
  const valeur = `<label class="field"><span>Date</span><input type="date" name="date" value="${jour}"${mode === "valeur" ? " required" : ""}></label>
    <label class="field"><span>Valeur (€)${mode === "ajouter" ? ", facultative" : ""}</span><input type="text" name="valeur" inputmode="decimal"
      autocomplete="off"${mode === "valeur" ? " required" : ""} placeholder="une dette en positif"></label>`;
  return `<form class="ma-form" id="pa-form" data-mode="${mode}"${x ? ` data-id="${x.id}"` : ""}><h2>${titre}</h2>
      <div class="ma-champs">${mode !== "valeur" ? identite : ""}${mode !== "modifier" ? valeur : ""}</div>
      <p class="ma-erreur" role="alert"></p>
      <div class="inline-actions"><button class="btn btn-primary" type="submit">Enregistrer</button>
        <button class="btn btn-ghost" type="button" data-action="fermer">Annuler</button></div></form>`;
}

async function envoyerPatrimoine(f) {
  const mode = f.dataset.mode;
  const valeur = f.elements.valeur ? versCentimes(f.elements.valeur.value) : null;
  if (Number.isNaN(valeur) || (valeur ?? 0) < 0) throw new Error("Valeur illisible : écris par exemple 250 000.");
  if (mode === "ajouter") {
    const corps = { nom: f.elements.nom.value, genre: f.elements.genre.value };
    if (valeur !== null) Object.assign(corps, { date: f.elements.date.value, valeur });
    await api.post("/api/patrimoine/elements", corps);
    return "Ajouté au patrimoine.";
  }
  if (mode === "modifier") {
    await api.put(`/api/patrimoine/elements/${f.dataset.id}`, { nom: f.elements.nom.value, genre: f.elements.genre.value });
    return "Modifié.";
  }
  if (valeur === null) throw new Error("Donne la valeur.");
  await api.put(`/api/patrimoine/elements/${f.dataset.id}/valeurs/${encodeURIComponent(f.elements.date.value)}`, { valeur });
  return "Valeur enregistrée.";
}

function brancherPatrimoine(carte, pa, redessiner) {
  const dialogue = carte.querySelector("#pa-dialogue");
  const ouvrir = (mode, x) => {
    dialogue.innerHTML = formulairePatrimoine(mode, x);
    const f = dialogue.querySelector("#pa-form");
    f.querySelector("[data-action=fermer]").addEventListener("click", () => dialogue.close());
    f.addEventListener("submit", async (ev) => {
      ev.preventDefault();
      try {
        const message = await envoyerPatrimoine(f);
        dialogue.close();
        api.toast(message, "ok");
        redessiner();
      } catch (err) { f.querySelector(".ma-erreur").textContent = err.message; }
    });
    dialogue.showModal();
    f.querySelector("input").focus();
  };
  carte.addEventListener("click", async (ev) => {
    if (ev.target.closest("#pa-ajouter")) { ouvrir("ajouter"); return; }
    const b = ev.target.closest("[data-action][data-id]");
    if (!b) return;
    const x = pa.elements.find((y) => String(y.id) === b.dataset.id);
    if (!x) return;
    if (b.dataset.action === "nouvelle-valeur") ouvrir("valeur", x);
    else if (b.dataset.action === "modifier") ouvrir("modifier", x);
    else if (b.dataset.action === "supprimer") {
      if (!confirm(`Supprimer « ${x.nom} » et toutes ses valeurs du patrimoine ?`)) return;
      try {
        await api.del(`/api/patrimoine/elements/${x.id}`);
        api.toast("Supprimé du patrimoine.", "ok");
        redessiner();
      } catch (err) { echec(err); }
    }
  });
}

export async function afficher(conteneur, parametres) {
  const annee = parametres.annee;
  const [e, pa] = await Promise.all([api.get(`/api/epargne?${new URLSearchParams({ annee })}`), api.get("/api/patrimoine")]);
  const p = G.palette();
  const redessiner = () => afficher(conteneur, parametres).catch(echec);
  conteneur.innerHTML = `
    <div class="head"><div><h1>Épargne</h1>
      <div class="head-sub">${e.livrets.length ? `${e.livrets.length} livret${e.livrets.length > 1 ? "s" : ""} en ${annee} : estimé aujourd'hui à
        <b class="montant">${euros(e.estime_aujourd_hui)}</b>.` : `Déclare tes livrets pour suivre leur solde en ${annee}.`}</div></div></div>
    ${cartePatrimoine(pa, p)}
    ${tuiles(e, annee)}
    <div class="an-pile">
      <section class="card tb-carte"><h2>Les livrets</h2>
        ${lire(`<p>Chaque livret est rattaché à une sous-catégorie d'épargne : un versement est une dépense du compte vers
          cette sous-catégorie, un retrait un revenu. Solde estimé = solde au 1er janvier + versements − retraits ; les
          intérêts supposent les versements nets placés en moyenne à mi-année. Clique un solde pour le saisir (Entrée
          enregistre, Échap annule). Un solde au 1er janvier non saisi reprend le solde projeté de l'année précédente
          (« reporté »). Le solde relevé, celui de ta banque au 31 décembre, donne l'écart avec le calcul.</p>
          <p>Pour reprendre un livret en cours d'année, donne son <b>solde à une date</b> (icône calendrier) : Pécule en
          déduit le solde au 1er janvier (« déduit du JJ/MM »), puis le calcul repart tout seul, années suivantes
          comprises. Un virement va au livret dont il porte la sous-catégorie : classe-le dans le Journal.</p>
          <p>Chaque livret a un titulaire (une personne du foyer, ou un prénom tapé, celui d'un enfant par exemple), un
          type et, s'il le faut, un <b>taux propre</b> (LEP, livret enfant…) ; sans taux propre, il suit le taux du
          Livret A des Hypothèses. « Par titulaire » additionne les livrets de chacun.</p>
          <p>Un <b>nom usuel</b> remplace le titulaire en tête de ligne. Le <b>plafond</b> (proposé d'après le type, à
          corriger pour un livret de banque) fait dire sous le solde estimé ce qu'il reste avant lui, ou de combien il
          est dépassé. Chaque livret a sa propre sous-catégorie : « Nouvelle sous-catégorie » la crée en même temps
          que le livret.</p>`)}
        ${tableau(e, annee)}
        ${parTitulaire(e)}
        <datalist id="ep-titulaires">${e.titulaires_connus.map((n) => `<option value="${echapper(n)}"></option>`).join("")}</datalist>
        <div id="ep-edition"></div>
        <h3 class="ep-titre">Ajouter un livret</h3>
        ${formulaire(e)}</section>
      <section class="card tb-carte"><h2>Contrôle d'attribution</h2>
        ${lire(`<p>Tout ce que le journal a mis dans les catégories d'épargne cette année, face à ce qui est rattaché aux
          livrets. Le reste à reclasser devrait tendre vers 0 : une opération d'épargne sans sous-catégorie, ou dans une
          sous-catégorie sans livret. Il compte dans les totaux estimés, sans intérêts.</p>`)}
        ${controle(e, annee)}</section>
    </div>`;

  graphiquePatrimoine(pa, p);
  brancherPatrimoine(conteneur.querySelector("#ep-patrimoine"), pa, redessiner);

  // soldes saisis sur place
  conteneur.querySelectorAll(".ep-saisie").forEach((b) => b.addEventListener("click", () => {
    const livret = e.livrets.find((l) => String(l.id) === b.dataset.id);
    const champ = b.dataset.champ;
    const champs = document.createElement("input");
    Object.assign(champs, { name: champ, inputMode: "decimal", autocomplete: "off", className: "ep-champ", value: pourChamp(livret[champ] ?? null) });
    champs.setAttribute("aria-label", b.title.split(" : ")[0]);
    if (champ === "solde_debut" && livret.origine_debut !== "saisi") champs.value = "";
    b.replaceWith(champs);
    champs.focus();
    champs.select();
    let fini = false;
    champs.addEventListener("keydown", async (ev) => {
      if (ev.key === "Escape") { fini = true; redessiner(); return; }
      if (ev.key !== "Enter") return;
      ev.preventDefault();
      const valeur = versCentimes(champs.value);
      if (Number.isNaN(valeur)) { api.toast("Montant illisible.", "erreur"); return; }
      fini = true;
      const saisi = (k) => (k === champ ? valeur : (k === "solde_debut" && livret.origine_debut !== "saisi" ? null : livret[k]));
      try {
        await api.put(`/api/livrets/${livret.id}/soldes`, { annee, solde_debut: saisi("solde_debut"), solde_releve: saisi("solde_releve") });
        api.toast("Solde enregistré.", "ok");
      } catch (err) { echec(err); }
      redessiner();
    });
    champs.addEventListener("blur", () => { if (!fini) { fini = true; redessiner(); } });
  }));

  // ajouter, modifier, supprimer un livret
  const brancherFormulaire = (f) => {
    if (f?.tagName !== "FORM") return;
    brancherAides(f, e.plafonds_usuels);
    f.addEventListener("submit", async (ev) => {
      ev.preventDefault();
      try {
        await enregistrerLivret(f);
        api.toast(f.dataset.id ? "Livret modifié." : "Livret ajouté.", "ok");
        redessiner();
      } catch (err) { echec(err); }
    });
  };
  brancherFormulaire(conteneur.querySelector("#ep-ajouter"));
  conteneur.querySelectorAll("[data-action=modifier]").forEach((b) => b.addEventListener("click", () => {
    const livret = e.livrets.find((l) => String(l.id) === b.dataset.id);
    const zone = conteneur.querySelector("#ep-edition");
    zone.innerHTML = `<h3 class="ep-titre">Modifier ${livret.nom ? `« ${echapper(livret.nom)} »` : `le livret de ${echapper(livret.titulaire)}`}</h3>${formulaire(e, livret)}`;
    brancherFormulaire(zone.querySelector("#ep-modifier"));
    zone.querySelector("[data-action=annuler]")?.addEventListener("click", () => { zone.innerHTML = ""; });
    zone.querySelector("[name=titulaire]")?.focus();
  }));
  conteneur.querySelectorAll("[data-action=solde-a-date]").forEach((b) => b.addEventListener("click", () => {
    const livret = e.livrets.find((l) => String(l.id) === b.dataset.id);
    const zone = conteneur.querySelector("#ep-edition");
    const j = new Date();
    const aujourdhui = `${j.getFullYear()}-${String(j.getMonth() + 1).padStart(2, "0")}-${String(j.getDate()).padStart(2, "0")}`;
    const saisis = livret.soldes_a_date.map((s) => `<li>${dateCourte(s.date)} : <span class="montant">${euros(s.solde)}</span>
        <button type="button" class="btn btn-ghost btn-icone btn-danger" data-action="retirer-solde" data-date="${s.date}" title="Retirer ce solde">${icone("trash", "Retirer")}</button></li>`).join("");
    zone.innerHTML = `<h3 class="ep-titre">Solde à une date — ${echapper(livret.titulaire)} (${echapper(livret.sous_categorie)})</h3>
      <form class="ep-form" id="ep-solde-date">
        <label class="field"><span>Date</span><input type="date" name="date" value="${aujourdhui}" required></label>
        <label class="field"><span>Solde ce jour-là</span><input type="text" name="solde" inputmode="decimal" autocomplete="off" required></label>
        <div class="inline-actions"><button class="btn btn-primary" type="submit">Enregistrer</button>
          <button class="btn btn-ghost" type="button" data-action="annuler">Annuler</button></div>
        ${saisis ? `<ul class="ep-soldes-dates">${saisis}</ul>` : ""}
      </form>`;
    const f = zone.querySelector("#ep-solde-date");
    const envoyer = async (date, solde) => {
      try {
        await api.put(`/api/livrets/${livret.id}/solde-a-date`, { date, solde });
        api.toast(solde === null ? "Solde retiré." : "Solde enregistré.", "ok");
        redessiner();
      } catch (err) { echec(err); }
    };
    f.addEventListener("submit", (ev) => {
      ev.preventDefault();
      const solde = versCentimes(f.elements.solde.value);
      if (solde === null || Number.isNaN(solde)) { api.toast("Montant illisible.", "erreur"); return; }
      envoyer(f.elements.date.value, solde);
    });
    f.addEventListener("click", (ev) => {
      const retirer = ev.target.closest("[data-action=retirer-solde]");
      if (retirer) envoyer(retirer.dataset.date, null);
      if (ev.target.closest("[data-action=annuler]")) zone.innerHTML = "";
    });
    f.elements.solde.focus();
  }));
  conteneur.querySelectorAll("[data-action=supprimer]").forEach((b) => b.addEventListener("click", async () => {
    const livret = e.livrets.find((l) => String(l.id) === b.dataset.id);
    if (!confirm(`Supprimer ${livret.nom ? `« ${livret.nom} »` : `le livret de ${livret.titulaire}`} (${livret.sous_categorie}) et ses soldes ? Le journal n'est pas touché.`)) return;
    try {
      await api.del(`/api/livrets/${livret.id}`);
      api.toast("Livret supprimé.", "ok");
      redessiner();
    } catch (err) { echec(err); }
  }));
}

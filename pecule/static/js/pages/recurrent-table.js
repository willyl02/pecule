// Le tableau commun des charges et des revenus récurrents : trié au clic sur l'en-tête, filtré (texte, catégorie),
// une ligne cliquée se déplie en formulaire ; « Ajouter » ouvre le même formulaire, vide. Les charges y ajoutent
// leurs colonnes (Prévision, libellé bancaire, 1er mois) et leurs alertes de doublon ; une charge mise en pause
// (abonnement arrêté, qu'on reprendra peut-être) passe, grisée, dans le bloc « En pause » sous le tableau.
import * as api from "../api.js";
import { MOIS, dateCourte, echapper, euros, plier, pourChamp, versCentimes } from "../format.js";
import { icone } from "../icones.js";

const NOMS = {
  charges: { un: "charge", une: "une charge", Nouveau: "Nouvelle charge", type: "Dépense", jour: "Jour de prélèvement" },
  revenus: { un: "revenu", une: "un revenu", Nouveau: "Nouveau revenu", type: "Revenu", jour: "Jour d'encaissement" },
};

function colonnes(quoi) {
  const c = [
    ["libelle", "Libellé", false], ["categorie", "Catégorie", false], ["montant", "Montant", true],
    ["periodicite", "Périodicité", false], ["jour", "Jour", true], ["cout_annuel", "Coût annuel", true],
    ["cout_mensuel", "Mensualisé", true], ["projection", "Projection", false],
  ];
  if (quoi === "charges") c.push(["prevision", "Prévision", false]);
  return c;
}

const coche = (oui) => (oui ? `<span class="rc-oui">${icone("check", "oui")}</span>` : '<span class="rc-non">–</span>');

function historique(l) {
  const morceaux = [];
  if (l.cree_le) morceaux.push(`Créé${l.cree_par_nom ? ` par ${l.cree_par_nom}` : ""} le ${dateCourte(l.cree_le)}`);
  if (l.modifie_le) morceaux.push(`modifié${l.modifie_par_nom ? ` par ${l.modifie_par_nom}` : ""} le ${dateCourte(l.modifie_le)}`);
  return morceaux.join(" · ");
}

/**
 * Monte le tableau dans `boite`. Options : quoi (« charges » ou « revenus »), texte (filtre de départ, venu de la
 * recherche Ctrl+K), apresChangement() appelé après chaque écriture (la page met sa synthèse à jour). Rend { recharger }.
 */
export async function afficherTable(boite, { quoi, texte = "", apresChangement = () => {} }) {
  const noms = NOMS[quoi];
  const cols = colonnes(quoi);
  const etat = { lignes: [], categories: [], periodicites: [], livrets: [], texte, categorie: "", tri: null, sens: 1, ouverte: null };

  boite.innerHTML = `<div class="rc-boite">
    <div class="card rc-nouveau" id="rc-nouveau" hidden></div>
    <form class="j-filtres rc-filtres" id="rc-filtres" role="search">
      <input type="search" name="texte" placeholder="Libellé, commentaire…" aria-label="Chercher un libellé ou un commentaire"
        value="${echapper(texte)}">
      <select name="categorie" aria-label="Catégorie"></select>
      <button class="btn btn-accent" type="button" id="rc-ajouter">${icone("plus")}Ajouter ${noms.une}</button>
    </form>
    <div class="j-tableau cp-defile"><table class="table rc-table" id="rc-table"></table></div>
    ${quoi === "charges" ? `<details class="rc-pauses" id="rc-pauses" hidden><summary></summary>
      <p class="rc-pauses-aide">Une charge en pause garde tous ses réglages mais ne compte plus nulle part : ni dans les
        totaux, ni dans la projection, la prévision ou le calendrier, ni dans la surveillance. « Réactiver » la remet
        en service telle quelle.</p>
      <div class="j-tableau cp-defile"><table class="table rc-table rc-table-pause" id="rc-table-pause"></table></div>
    </details>` : ""}
  </div>`;
  const table = boite.querySelector("#rc-table");
  const nouveau = boite.querySelector("#rc-nouveau");
  const filtres = boite.querySelector("#rc-filtres");
  const pauses = boite.querySelector("#rc-pauses");
  const tablePause = boite.querySelector("#rc-table-pause");

  // ------------------------------------------------------------ lecture
  async function recharger() {
    const [lignes, categories, periodicites, livrets] = await Promise.all([
      api.get(`/api/${quoi}`), api.get("/api/categories"), api.get("/api/periodicites"),
      quoi === "charges" ? api.get("/api/livrets") : []]);
    Object.assign(etat, { lignes, categories, periodicites, livrets });
    const choisie = etat.categorie;
    const presentes = [...new Set(lignes.map((l) => l.categorie).filter(Boolean))].sort((a, b) => a.localeCompare(b, "fr"));
    filtres.categorie.innerHTML = `<option value="">Toutes les catégories</option>${presentes.map((c) => `<option ${
      c === choisie ? "selected" : ""}>${echapper(c)}</option>`).join("")}`;
    dessiner();
  }

  function visibles() {
    const texte = plier(etat.texte.trim());
    let l = etat.lignes.filter((x) => (!etat.categorie || x.categorie === etat.categorie)
      && (!texte || plier(`${x.libelle} ${x.commentaire || ""} ${x.libelle_bancaire || ""}`).includes(texte)));
    if (etat.tri) {
      const cle = etat.tri;
      const valeur = (x) => (typeof x[cle] === "boolean" ? Number(x[cle]) : x[cle]);
      l = [...l].sort((a, b) => {
        const va = valeur(a); const vb = valeur(b);
        if (va === vb) return 0;
        if (va === null || va === undefined || va === "") return 1;   // les vides en dernier, dans les deux sens
        if (vb === null || vb === undefined || vb === "") return -1;
        return (typeof va === "string" ? va.localeCompare(vb, "fr") : va - vb) * etat.sens;
      });
    }
    return l;
  }

  // ------------------------------------------------------------ dessin
  /** Le livret qu'alimente une charge : ses prélèvements comptent comme versements de ce livret. */
  function nomLivret(x) { return x.nom || x.titulaire; }
  function livretTag(l) {
    const x = l.livret_id ? etat.livrets.find((v) => v.id === l.livret_id) : null;
    return x ? `<a class="tag rc-livret" href="#/livret?id=${x.id}" title="Ses prélèvements comptent comme versements de ce livret">${icone("piggy")}livret : ${echapper(nomLivret(x))}</a>` : "";
  }

  /** Le crédit que paie une charge : un lien vers sa fiche, dans la page de sa rubrique. */
  const PAGES_CREDITS = { immobilier: "credits-immobilier", banque: "credits-banque", organisme: "credits-organismes" };
  function creditTag(l) {
    const c = l.credit;
    if (!c) return "";
    const lien = `<a class="tag rc-livret rc-credit" href="#/${PAGES_CREDITS[c.rubrique] || "credits"}?credit=${c.id}"
      title="Ouvrir la fiche de ce crédit">${icone("bank")}crédit : ${echapper(c.nom)}</a>`;
    let reste = "";
    if (c.termine) reste = "crédit soldé";
    else if (c.echeances === 1 && c.derniere) reste = `plus qu'un prélèvement, le ${dateCourte(c.derniere)}, puis soldé`;
    else if (c.echeances) reste = `${c.echeances} échéance${c.echeances > 1 ? "s" : ""} restante${c.echeances > 1 ? "s" : ""}`;
    const titre = c.derniere ? `Dernière échéance le ${dateCourte(c.derniere)}` : "";
    const auto = l.fin_avec_credit && !l.suspendue_le ? " · retirée à la fin" : "";
    return `${lien}${reste ? `<span class="tag rc-echeances${c.termine ? " rc-solde" : ""}" title="${titre}">${icone("clock")}${reste}${
      c.derniere && !c.termine && c.echeances > 1 ? ` · dernière ${dateCourte(c.derniere)}` : ""}${auto}</span>` : ""}${(c.termine || c.echeances === 1) && !l.fin_avec_credit && !l.suspendue_le
      ? `<button class="btn btn-ghost rc-retirer" type="button" data-retirer="${l.id}" title="La charge passe en pause quand le crédit est soldé">${
        icone("pause")}${c.termine ? "Mettre en pause" : "Retirer après"}</button>` : ""}`;
  }

  /** L'échéancier lu sur la facture de la charge : jusqu'à quand, et chaque prélèvement au survol. */
  const lignesEcheancier = (l) => l.echeancier.echeances.map((e) => `${dateCourte(e.date)} : ${euros(e.montant)}${e.solde ? " (solde)" : ""}`);
  function echeancierTag(l) {
    if (!l.echeancier?.echeances.length) return "";
    return `<span class="tag rc-echeances rc-echeancier" title="${echapper(lignesEcheancier(l).join("\n"))}">${icone("calendar")}échéancier ${l.echeancier.annee}</span>`;
  }

  /** En pause : depuis quand, et si le journal montre que l'abonnement a repris. */
  function pauseTags(l) {
    if (!l.suspendue_le) return "";
    const reprise = l.reprise ? `<span class="tag rc-reprise" title="Un prélèvement de cette charge est revenu au journal après la pause">${
      icone("warning")}prélevée à nouveau le ${dateCourte(l.reprise.date)} (${euros(l.reprise.montant)}) : à réactiver ?</span>` : "";
    if (l.suspendue_motif === "credit") {
      return `<span class="tag rc-pause-tag" title="Cochée « Retirer à la fin du crédit » : le crédit est soldé">${
        icone("check")}crédit terminé, retirée le ${dateCourte(l.suspendue_le)}</span>`;
    }
    return `<span class="tag rc-pause-tag">${icone("pause")}en pause depuis le ${dateCourte(l.suspendue_le)}</span>${reprise}`;
  }

  function ligne(l) {
    const alertes = (l.alertes || []).map((a) => `<span class="rc-alerte" title="Contrôle doublon">${icone("warning")}${
      echapper(a.verdict)} avec « ${echapper(a.autre_libelle)} »</span>`).join("");
    const tags = [
      l.jour ? "" : '<span class="tag rc-sans-jour" title="Sans jour, la charge reste hors de la projection du mois">jour manquant</span>',
      l.periodicite && !l.occurrences ? '<span class="tag hors">périodicité inconnue</span>' : "",
      l.doublon_verifie ? '<span class="tag" title="Alerte de doublon écartée">vérifiée</span>' : "",
      livretTag(l),
      creditTag(l),
      echeancierTag(l),
      l.variable ? '<span class="tag rc-irregulier" title="Montant prévu mois par mois">irrégulier</span>' : "",
      pauseTags(l),
    ].join("");
    const reactiver = l.suspendue_le ? `<button class="btn btn-ghost rc-reactiver" type="button" data-pause="${l.id}" data-valeur="0">${
      icone("play")}Réactiver</button>` : "";
    const cellules = {
      libelle: `<td class="rc-lib"><span>${echapper(l.libelle)}</span>${l.commentaire ? `<small>${echapper(l.commentaire)}</small>` : ""}
        ${tags ? `<span class="rc-tags">${tags}</span>` : ""}${reactiver}
        ${alertes ? `<span class="rc-alertes">${alertes}<button class="btn btn-ghost rc-voulu" type="button" data-voulu="${l.id}">C'est voulu</button></span>` : ""}</td>`,
      categorie: `<td class="rc-cat">${echapper(l.categorie || "")}${l.sous_categorie ? `<small>${echapper(l.sous_categorie)}</small>` : ""}</td>`,
      montant: `<td class="num montant">${euros(l.montant)}</td>`,
      periodicite: `<td>${echapper(l.periodicite || "")}${l.premier_mois ? `<small class="rc-petit">dès ${MOIS[l.premier_mois - 1]}</small>` : ""}</td>`,
      jour: `<td class="num">${l.jour ?? ""}</td>`,
      cout_annuel: `<td class="num montant">${euros(l.cout_annuel)}</td>`,
      cout_mensuel: `<td class="num montant">${euros(l.cout_mensuel)}</td>`,
      projection: `<td class="rc-case">${coche(l.projection)}</td>`,
      prevision: `<td class="rc-case">${coche(l.prevision)}</td>`,
    };
    return `<tr data-id="${l.id}" data-annuel="${l.cout_annuel ?? ""}" class="${l.alertes?.length ? "rc-a-verifier" : ""}${l.suspendue_le ? " rc-en-pause" : ""}" tabindex="0"
        title="${echapper(historique(l))}">${cols.map(([c]) => cellules[c]).join("")}</tr>
      ${etat.ouverte === l.id ? `<tr class="rc-edition"><td colspan="${cols.length}">${formulaire(l)}</td></tr>` : ""}`;
  }

  function dessiner() {
    const tout = visibles();
    const enPause = tout.filter((x) => x.suspendue_le);
    const l = tout.filter((x) => !x.suspendue_le);
    if (pauses) {
      const total = etat.lignes.filter((x) => x.suspendue_le).length;
      pauses.hidden = !total;
      pauses.querySelector("summary").innerHTML = `${icone("pause")}En pause <span class="rc-compte">${
        enPause.length === total ? total : `${enPause.length} / ${total}`}</span><small>hors des totaux et des calculs</small>`;
      // Une recherche qui ne trouve qu'une charge en pause l'affiche, plutôt que de la laisser repliée.
      if (enPause.length && (etat.texte.trim() || enPause.some((x) => x.id === etat.ouverte))) pauses.open = true;
      tablePause.innerHTML = `<thead><tr>${cols.map(([, titre, num]) => `<th class="${num ? "num" : ""}">${titre}</th>`).join("")}</tr></thead>
        <tbody>${enPause.length ? enPause.map(ligne).join("") : `<tr class="j-vide"><td colspan="${cols.length}">Aucune charge en pause ne correspond aux filtres.</td></tr>`}</tbody>`;
    }
    const annuel = l.reduce((s, x) => s + (x.cout_annuel || 0), 0);
    const mensuel = l.reduce((s, x) => s + (x.cout_mensuel || 0), 0);
    const filtre = etat.texte || etat.categorie;
    const fleche = (c) => (etat.tri === c ? (etat.sens > 0 ? " ↑" : " ↓") : "");
    table.innerHTML = `<thead><tr>${cols.map(([c, titre, num]) => `<th class="${num ? "num" : ""}" aria-sort="${
      etat.tri === c ? (etat.sens > 0 ? "ascending" : "descending") : "none"}"><button class="j-tri" type="button" data-tri="${c}">${titre}${fleche(c)}</button></th>`).join("")}</tr></thead>
      <tbody>${l.length ? l.map(ligne).join("") : `<tr class="j-vide"><td colspan="${cols.length}">${etat.lignes.some((x) => !x.suspendue_le)
    ? "Aucune ligne ne correspond aux filtres." : etat.lignes.length ? "Toutes les charges sont en pause." : `Pas encore de ${noms.un} : « Ajouter » en crée ${noms.une === "une charge" ? "une" : "un"}.`}</td></tr>`}</tbody>
      <tfoot><tr><td colspan="5">${filtre ? `Total des ${l.length} lignes affichées` : "Total"}</td>
        <td class="num montant" data-total data-valeur="${annuel}">${euros(annuel)}</td><td class="num montant">${euros(mensuel)}</td>
        <td colspan="${cols.length - 7}"></td></tr></tfoot>`;
  }

  // ------------------------------------------------------------ formulaire
  function optionsCategories(choisie) {
    const liste = etat.categories.filter((c) => c.type === noms.type || c.type === "Revenu / Dépense" || c.nom === choisie);
    return `<option value="">—</option>${liste.map((c) => `<option ${c.nom === choisie ? "selected" : ""}>${echapper(c.nom)}</option>`).join("")}`;
  }
  function optionsSousCategories(categorie, choisie) {
    const sous = etat.categories.find((c) => c.nom === categorie)?.sous_categories || [];
    const noms_ = sous.map((s) => s.nom);
    if (choisie && !noms_.includes(choisie)) noms_.push(choisie);
    return `<option value="">—</option>${noms_.map((n) => `<option ${n === choisie ? "selected" : ""}>${echapper(n)}</option>`).join("")}`;
  }

  function formulaire(l) {
    const neuf = !l.id;
    const periodicites = etat.periodicites.map((p) => p.nom);
    if (l.periodicite && !periodicites.includes(l.periodicite)) periodicites.push(l.periodicite);
    const charge = quoi === "charges";
    return `<form class="j-form rc-form" data-id="${l.id || ""}">
      ${neuf ? `<h2 class="j-titre">${noms.Nouveau}</h2>` : ""}
      <label class="field j-large"><span>Libellé</span><input type="text" name="libelle" value="${echapper(l.libelle || "")}" required></label>
      <label class="field"><span>Catégorie</span><select name="categorie">${optionsCategories(l.categorie || "")}</select></label>
      <label class="field"><span>Sous-catégorie</span><select name="sous_categorie">${optionsSousCategories(l.categorie, l.sous_categorie || "")}</select></label>
      <label class="field"><span>Montant (€)</span><input type="text" name="montant" inputmode="decimal" value="${pourChamp(l.montant)}"
        placeholder="par échéance"></label>
      <label class="field"><span>Périodicité</span><select name="periodicite"><option value="">—</option>${periodicites.map((p) => `<option ${
  p === l.periodicite ? "selected" : ""}>${echapper(p)}</option>`).join("")}</select></label>
      <label class="field"><span>${noms.jour}</span><input type="number" name="jour" min="1" max="31" value="${l.jour ?? ""}"></label>
      ${charge ? `<label class="field"><span>1<sup>er</sup> mois</span><select name="premier_mois"><option value="">celui de la périodicité</option>${
    MOIS.map((m, i) => `<option value="${i + 1}" ${l.premier_mois === i + 1 ? "selected" : ""}>${m}</option>`).join("")}</select></label>
      <label class="field"><span>Libellé bancaire</span><input type="text" name="libelle_bancaire" value="${echapper(l.libelle_bancaire || "")}"
        placeholder="texte cherché dans le journal"></label>
      <label class="field"><span>Livret alimenté</span><select name="livret_id"><option value="">aucun</option>${etat.livrets.map((x) => `<option value="${x.id}" ${
    l.livret_id === x.id ? "selected" : ""}>${echapper(nomLivret(x))}</option>`).join("")}</select></label>` : ""}
      ${charge ? "" : `<label class="field"><span>Libellé bancaire</span><input type="text" name="libelle_bancaire"
        value="${echapper(l.libelle_bancaire || "")}" placeholder="un mot du virement (employeur…)"></label>`}
      <label class="field j-large"><span>Commentaire</span><input type="text" name="commentaire" value="${echapper(l.commentaire || "")}"></label>
      <div class="j-coches">
        <label class="check"><input type="checkbox" name="projection" ${l.projection !== false ? "checked" : ""}>Compte dans la projection du mois</label>
        ${charge ? `<label class="check"><input type="checkbox" name="prevision" ${l.prevision !== false ? "checked" : ""}>Compte dans la prévision</label>`
    : `<label class="check"><input type="checkbox" name="variable" ${l.variable ? "checked" : ""}>Montant différent selon le mois (salaire irrégulier)</label>`}
        ${charge && l.credit ? `<label class="check rc-fin-credit"><input type="checkbox" name="fin_avec_credit" ${l.fin_avec_credit ? "checked" : ""}>Retirer
          à la fin du crédit${l.credit.derniere ? ` (dernière échéance le ${dateCourte(l.credit.derniere)})` : ""}</label>` : ""}
      </div>
      ${l.echeancier?.echeances.length ? `<p class="rc-aide-echeancier">${icone("calendar")}<span>Cette charge suit l'échéancier de sa facture :
        ${lignesEcheancier(l).map(echapper).join(" · ")}. Changer ici le montant, la périodicité, le jour ou le 1<sup>er</sup> mois l'abandonne.</span></p>` : ""}
      ${charge ? "" : grilleMois(l)}
      ${neuf ? "" : `<p class="j-histoire">${echapper(historique(l))}</p>`}
      <div class="inline-actions">
        <button class="btn btn-primary" type="submit">${neuf ? "Ajouter" : "Enregistrer"}</button>
        <button class="btn" type="button" data-annuler>Annuler</button>
        ${neuf || !charge ? "" : l.suspendue_le
    ? `<button class="btn" type="button" data-pause="${l.id}" data-valeur="0">${icone("play")}Réactiver</button>`
    : `<button class="btn btn-ghost" type="button" data-pause="${l.id}" data-valeur="1" title="Abonnement arrêté : la charge sort des calculs mais garde ses réglages">${
      icone("pause")}Mettre en pause</button>`}
        ${neuf ? "" : `<button class="btn btn-ghost btn-danger" type="button" data-supprimer="${l.id}">${icone("trash")}Supprimer</button>`}
      </div>
    </form>`;
  }

  // ------------------------------------------------------------ revenus irréguliers : un montant par mois
  const ANNEE = new Date().getFullYear();
  const notePrimes = (annee) => (annee ? `Montants repris de ${annee} : « Enregistrer » les garde pour cette année, ajustés si tu veux.` : "");
  function grilleMois(l) {
    const montants = l.mois_prevus || Array(12).fill(null), primes = l.primes_prevues || Array(12).fill(null);
    return `<fieldset class="rv-mois" ${l.variable ? "" : "hidden"}>
      <legend>Montant prévu de chaque mois
        <select name="annee_mois" aria-label="Année">${[ANNEE - 1, ANNEE, ANNEE + 1].map((a) => `<option ${
  a === ANNEE ? "selected" : ""}>${a}</option>`).join("")}</select></legend>
      <div class="rv-grille">${MOIS.map((m, i) => `<div class="rv-case"><label class="field"><span>${m}</span><input type="text" inputmode="decimal"
        data-mois="${i + 1}" value="${pourChamp(montants[i])}" placeholder="${pourChamp(l.montant) || "habituel"}"></label>
        <label class="rv-prime"><span>dont prime<span class="sr-only"> en ${m}</span></span><input type="text" inputmode="decimal"
        data-prime-mois="${i + 1}" value="${pourChamp(primes[i])}"></label></div>`).join("")}</div>
      <p class="rv-aide" data-repris ${l.mois_repris_de ? "" : "hidden"}>${notePrimes(l.mois_repris_de)}</p>
      <p class="rv-aide"><b>Dont prime</b> : la part du montant qui est une prime, même à peu près. Le montant du mois est le
        total, prime comprise ; si tu le laisses vide, la prime s'ajoute au montant habituel. Sans rien, Pécule estime les
        primes d'après les gros mois ; 0 : pas de prime ce mois-là.</p>
      <p class="rv-aide">Montant vide : le montant habituel. 0 : rien ce mois-là. Ces montants nourrissent la projection du mois
        et la prévision.</p>
      <div class="inline-actions"><button class="btn" type="button" data-reel>${icone("download")}Reprendre le réel des mois passés</button>
        <span class="rv-critere" role="status"></span></div>
    </fieldset>`;
  }

  function montantsGrille(form, selecteur = "[data-mois]", quoi = "Montant") {
    return [...form.querySelectorAll(selecteur)].map((champ, i) => {
      const v = versCentimes(champ.value);
      if (Number.isNaN(v) || (v !== null && v < 0)) throw new Error(`${quoi} de ${MOIS[i]} illisible.`);
      return v;
    });
  }

  /** Remplit la grille ; un mois sans valeur est vidé (effacer) ou laissé tel qu'il est (le réel ne touche pas aux
   *  mois pas encore finis, qu'on a peut-être déjà saisis). */
  function remplirGrille(form, montants, { effacer = false, selecteur = "[data-mois]" } = {}) {
    form.querySelectorAll(selecteur).forEach((champ, i) => {
      if (montants[i] !== null && montants[i] !== undefined) champ.value = pourChamp(montants[i]);
      else if (effacer) champ.value = "";
    });
  }

  async function reprendreReel(form) {
    const statut = form.querySelector(".rv-critere");
    if (!form.dataset.id) { statut.textContent = "Ajoute d'abord le revenu, puis reprends le réel."; return; }
    const parametres = new URLSearchParams({ annee: form.annee_mois.value, libelle_bancaire: form.libelle_bancaire.value });
    try {
      const r = await api.get(`/api/revenus/${form.dataset.id}/reel?${parametres}`);
      remplirGrille(form, r.montants);
      // Deux revenus dans la même catégorie : Pécule a deviné le mot du virement propre à celui-ci.
      if (r.devine && !form.libelle_bancaire.value.trim()) form.libelle_bancaire.value = r.devine;
      statut.textContent = r.operations
        ? `${r.operations} opération${r.operations > 1 ? "s" : ""} retrouvée${r.operations > 1 ? "s" : ""} (${r.critere}${
          r.devine ? ", deviné : corrige le libellé bancaire si ce n'est pas le bon" : ""}).`
        : `Aucune opération trouvée (${r.critere}) : vérifie le libellé bancaire.`;
    } catch (err) { statut.textContent = err.message; }
  }

  function lireFormulaire(form) {
    const f = new FormData(form);
    const montant = versCentimes(f.get("montant"));
    if (Number.isNaN(montant)) throw new Error("Montant illisible : écris par exemple 1 234,56.");
    const jour = f.get("jour") ? Number(f.get("jour")) : null;
    const champs = {
      libelle: f.get("libelle"), categorie: f.get("categorie"), sous_categorie: f.get("sous_categorie"), montant, jour,
      periodicite: f.get("periodicite"), commentaire: f.get("commentaire"), projection: form.projection.checked,
    };
    if (quoi === "revenus") Object.assign(champs, { variable: form.variable.checked, libelle_bancaire: f.get("libelle_bancaire") });
    if (quoi === "charges") {
      Object.assign(champs, { prevision: form.prevision.checked, libelle_bancaire: f.get("libelle_bancaire"),
        premier_mois: f.get("premier_mois") ? Number(f.get("premier_mois")) : null,
        livret_id: f.get("livret_id") ? Number(f.get("livret_id")) : null });
      if (form.fin_avec_credit) champs.fin_avec_credit = form.fin_avec_credit.checked;
    }
    return champs;
  }

  async function apresEcriture(message) {
    api.toast(message, "ok");
    await recharger();
    await apresChangement();
  }

  // ------------------------------------------------------------ événements
  filtres.addEventListener("input", (e) => {
    if (e.target.name === "texte") { etat.texte = e.target.value; dessiner(); }
  });
  filtres.addEventListener("change", (e) => {
    if (e.target.name === "categorie") { etat.categorie = e.target.value; dessiner(); }
  });
  filtres.addEventListener("submit", (e) => e.preventDefault());
  boite.querySelector("#rc-ajouter").addEventListener("click", () => {
    nouveau.innerHTML = formulaire({ projection: true, prevision: true });
    nouveau.hidden = false;
    nouveau.querySelector("[name=libelle]").focus();
  });

  boite.addEventListener("click", async (e) => {
    const tri = e.target.closest("[data-tri]");
    if (tri) {
      etat.sens = etat.tri === tri.dataset.tri ? -etat.sens : 1;
      etat.tri = tri.dataset.tri;
      dessiner();
      return;
    }
    const retirer = e.target.closest("[data-retirer]");
    if (retirer) {
      try {
        await api.put(`/api/charges/${retirer.dataset.retirer}`, { fin_avec_credit: true });
        await apresEcriture("C'est noté : la charge passe en pause dès que son crédit est soldé.");
      } catch (err) { api.toast(err.message, "erreur"); }
      return;
    }
    const voulu = e.target.closest("[data-voulu]");
    if (voulu) {
      try {
        await api.post(`/api/charges/${voulu.dataset.voulu}/voulu`);
        await apresEcriture("Alerte écartée.");
      } catch (err) { api.toast(err.message, "erreur"); }
      return;
    }
    const pause = e.target.closest("[data-pause]");
    if (pause) {
      const l = etat.lignes.find((x) => x.id === Number(pause.dataset.pause));
      const oui = pause.dataset.valeur === "1";
      try {
        await api.post(`/api/charges/${pause.dataset.pause}/pause`, { pause: oui });
        etat.ouverte = null;
        await apresEcriture(oui ? `« ${l?.libelle} » mise en pause : elle ne compte plus dans les calculs.`
          : `« ${l?.libelle} » réactivée.`);
      } catch (err) { api.toast(err.message, "erreur"); }
      return;
    }
    if (e.target.closest("[data-reel]")) {
      await reprendreReel(e.target.closest(".rc-form"));
      return;
    }
    if (e.target.closest("[data-annuler]")) {
      if (e.target.closest("#rc-nouveau")) { nouveau.hidden = true; nouveau.innerHTML = ""; } else { etat.ouverte = null; dessiner(); }
      return;
    }
    const supprimer = e.target.closest("[data-supprimer]");
    if (supprimer) {
      const l = etat.lignes.find((x) => x.id === Number(supprimer.dataset.supprimer));
      const conseil = quoi === "charges" && !l?.suspendue_le
        ? "\n\nUn abonnement arrêté qu'on reprendra peut-être ? « Mettre en pause » le garde de côté." : "";
      if (!confirm(`Supprimer « ${l?.libelle} » ? L'échéancier, la projection et la prévision ne la compteront plus.${conseil}`)) return;
      try {
        await api.del(`/api/${quoi}/${supprimer.dataset.supprimer}`);
        etat.ouverte = null;
        await apresEcriture(`« ${l?.libelle} » supprimé${quoi === "charges" ? "e" : ""}.`);
      } catch (err) { api.toast(err.message, "erreur"); }
      return;
    }
    const tr = e.target.closest("tbody tr[data-id]");
    if (tr && !e.target.closest("button, a, input, select")) {
      const id = Number(tr.dataset.id);
      etat.ouverte = etat.ouverte === id ? null : id;
      dessiner();
      boite.querySelector(".rc-edition [name=libelle]")?.focus();
    }
  });
  boite.addEventListener("keydown", (e) => {
    const tr = e.target.closest?.("tbody tr[data-id]");
    if (tr && e.target === tr && (e.key === "Enter" || e.key === " ")) { e.preventDefault(); tr.click(); }
  });

  // catégorie → sous-catégories (cascade) ; revenu irrégulier : la grille des mois
  boite.addEventListener("change", async (e) => {
    const form = e.target.closest(".rc-form");
    if (!form) return;
    if (e.target.name === "categorie") form.sous_categorie.innerHTML = optionsSousCategories(e.target.value, "");
    if (e.target.name === "variable") {
      form.querySelector(".rv-mois").hidden = !e.target.checked;
      // Cochée pour la première fois : les mois passés reprennent ce qui a été réellement reçu.
      if (e.target.checked && [...form.querySelectorAll("[data-mois]")].every((c) => !c.value.trim())) await reprendreReel(form);
    }
    if (e.target.name === "annee_mois" && form.dataset.id) {
      try {
        const r = await api.get(`/api/revenus/${form.dataset.id}/mois?annee=${e.target.value}`);
        remplirGrille(form, r.montants, { effacer: true });
        remplirGrille(form, r.primes, { effacer: true, selecteur: "[data-prime-mois]" });
        const note = form.querySelector("[data-repris]");
        note.hidden = !r.repris_de;
        note.textContent = notePrimes(r.repris_de);
      } catch (err) { api.toast(err.message, "erreur"); }
    }
  });

  boite.addEventListener("submit", async (e) => {
    const form = e.target.closest(".rc-form");
    if (!form) return;
    e.preventDefault();
    try {
      const champs = lireFormulaire(form);
      const mois = champs.variable ? { annee: Number(form.annee_mois.value), montants: montantsGrille(form),
        primes: montantsGrille(form, "[data-prime-mois]", "Prime") } : null;
      if (form.dataset.id) {
        await api.put(`/api/${quoi}/${form.dataset.id}`, champs);
        if (mois) await api.put(`/api/revenus/${form.dataset.id}/mois`, mois);
        etat.ouverte = null;
        await apresEcriture("Enregistré.");
      } else {
        const { id } = await api.post(`/api/${quoi}`, champs);
        if (mois) await api.put(`/api/revenus/${id}/mois`, mois);
        nouveau.hidden = true;
        nouveau.innerHTML = "";
        await apresEcriture(`${quoi === "charges" ? "Charge ajoutée" : "Revenu ajouté"}.`);
      }
    } catch (err) {
      api.toast(err.message, "erreur");
    }
  });

  await recharger();
  return { recharger };
}

// Journal : toutes les opérations, recherche, filtres combinables, tri, pagination, édition sur place, pointage,
// saisie à la main. Les filtres vivent dans l'adresse (#/journal?texte=…&categorie=…) : un lien les retrouve.
import * as api from "../api.js";
import { dateCourte, echapper, enTravail, euros, MOIS, pourChamp, versCentimes } from "../format.js";
import { icone } from "../icones.js";
import { monterPartage } from "../partage.js";

const FILTRES = ["texte", "mois", "type", "categorie", "sous_categorie", "compte", "pointee", "budget", "a_classer", "du", "au"];
const PAR_PAGE = [50, 100, 200];
const echec = (err) => api.toast(err.message, "erreur");
const pluriel = (n, mot) => `${n.toLocaleString("fr-FR")} ${mot}${n > 1 ? "s" : ""}`;

function patient(fn, ms = 250) {
  let minuteur;
  return (...args) => { clearTimeout(minuteur); minuteur = setTimeout(() => fn(...args), ms); };
}

/** Montant signé pour l'affichage : une dépense est négative. */
const signe = (op) => (op.type === "Dépense" ? -op.montant : op.montant);

export async function afficher(conteneur, parametres) {
  const q = parametres.query;
  const etat = {
    filtre: Object.fromEntries(FILTRES.map((f) => [f, q.get(f) ?? ""])),
    toutes: q.get("annee") === "toutes",
    page: Math.max(1, Number(q.get("page")) || 1),
    par_page: PAR_PAGE.includes(Number(q.get("par_page"))) ? Number(q.get("par_page")) : 50,
    tri: q.get("tri") || "date_desc",
    selection: new Set(),
    ouverte: null,
    resultat: null,
  };
  const [categories, comptes] = await Promise.all([api.get("/api/categories"), api.get("/api/comptes")]);
  const annee = parametres.annee;

  // Le pointage (et la sélection, qui ne sert qu'à lui) n'apparaît que s'il est utile : la réponse le dit
  conteneur.classList.add("j-sans-pointage");
  conteneur.innerHTML = `<div class="head">
      <div><h1>Journal</h1><div class="head-sub" id="j-resume" aria-live="polite"></div></div>
      <div class="head-tools"><button class="btn" type="button" id="j-tout-pointer" hidden></button><button class="btn btn-accent" type="button" id="j-ajouter">${icone("plus")}Ajouter une opération</button></div>
    </div>
    <form class="card j-saisie" id="j-saisie" hidden></form>
    <form class="j-filtres" id="j-filtres" role="search">
      <input type="search" name="texte" placeholder="Libellé, commentaire, montant…" aria-label="Chercher un libellé, un commentaire, un montant"
        value="${echapper(etat.filtre.texte)}">
      <button class="btn j-plus-btn" type="button" id="j-plus-btn" aria-expanded="false" aria-controls="j-plus"></button>
      <div class="j-plus" id="j-plus">
      <select name="annee" aria-label="Période"><option value="">${annee}</option><option value="toutes" ${etat.toutes ? "selected" : ""}>Toutes les années</option></select>
      <select name="mois" aria-label="Mois"><option value="">Tous les mois</option>${MOIS.map((m, i) =>
        `<option value="${i + 1}">${m}</option>`).join("")}</select>
      <select name="type" aria-label="Type"><option value="">Revenus et dépenses</option><option value="Dépense">Dépenses</option><option value="Revenu">Revenus</option></select>
      <select name="categorie" aria-label="Catégorie"><option value="">Toutes les catégories</option>${categories.map((c) =>
        `<option>${echapper(c.nom)}</option>`).join("")}<option>À classer</option></select>
      <select name="sous_categorie" aria-label="Sous-catégorie"></select>
      <select name="compte" aria-label="Compte"><option value="">Tous les comptes</option>${comptes.map((c) =>
        `<option>${echapper(c.nom)}</option>`).join("")}</select>
      <select name="pointee" aria-label="Pointage"><option value="">Pointées ou non</option><option value="true">Pointées</option><option value="false">Non pointées</option></select>
      <select name="budget" aria-label="Budget"><option value="">Dans le budget ou non</option><option value="true">Dans le budget</option><option value="false">Hors budget</option></select>
      <label class="j-date">Du <input type="date" name="du" value="${echapper(etat.filtre.du)}"></label>
      <label class="j-date">au <input type="date" name="au" value="${echapper(etat.filtre.au)}"></label>
      <label class="check"><input type="checkbox" name="a_classer" ${etat.filtre.a_classer === "true" ? "checked" : ""}> À classer</label>
      <button class="btn btn-ghost" type="button" id="j-effacer">Effacer les filtres</button>
      </div>
    </form>
    <div class="j-selection" id="j-selection" hidden></div>
    <div class="j-tableau"><table class="table journal" id="j-table"></table></div>
    <nav class="j-pages" id="j-pages" aria-label="Pages"></nav>`;

  const $ = (sel) => conteneur.querySelector(sel);
  const filtres = $("#j-filtres");
  for (const f of ["mois", "type", "categorie", "compte", "pointee", "budget"]) {
    const champ = filtres.elements[f];
    if ([...champ.options].some((o) => o.value === etat.filtre[f])) champ.value = etat.filtre[f];
    else if (etat.filtre[f]) { champ.insertAdjacentHTML("beforeend", `<option>${echapper(etat.filtre[f])}</option>`); champ.value = etat.filtre[f]; }
  }
  remplirSousCategories(filtres.elements.sous_categorie, categories, etat.filtre.categorie, etat.filtre.sous_categorie, "Toutes les sous-catégories");

  // ------------------------------------------------------------ chargement
  const adresse = () => {
    const p = new URLSearchParams();
    for (const f of FILTRES) if (etat.filtre[f]) p.set(f, etat.filtre[f]);
    if (etat.toutes) p.set("annee", "toutes");
    if (etat.page > 1) p.set("page", etat.page);
    if (etat.par_page !== 50) p.set("par_page", etat.par_page);
    if (etat.tri !== "date_desc") p.set("tri", etat.tri);
    return p;
  };
  const compterFiltres = () => {
    const n = FILTRES.filter((f) => f !== "texte" && etat.filtre[f]).length + (etat.toutes ? 1 : 0);
    $("#j-plus-btn").textContent = n ? `Filtres (${n})` : "Filtres";
  };
  $("#j-plus-btn").addEventListener("click", () => {
    const ouvert = filtres.classList.toggle("ouvert");
    $("#j-plus-btn").setAttribute("aria-expanded", String(ouvert));
  });
  const selection = () => {
    const p = new URLSearchParams();
    for (const f of FILTRES) if (etat.filtre[f]) p.set(f, etat.filtre[f]);
    if (!etat.toutes) p.set("annee", annee);
    return p;
  };
  const charger = async () => {
    compterFiltres();
    history.replaceState(null, "", `#/journal${adresse().toString() ? `?${adresse()}` : ""}`);
    const p = selection();
    p.set("page", etat.page); p.set("par_page", etat.par_page); p.set("tri", etat.tri);
    try {
      etat.resultat = await api.get(`/api/operations?${p}`);
    } catch (err) { echec(err); return; }
    conteneur.classList.toggle("j-sans-pointage", !etat.resultat.pointage);
    if (!etat.resultat.pointage && etat.filtre.pointee) {     // un ancien lien : ce filtre ne se voit plus, il ne doit rien cacher
      filtres.elements.pointee.value = etat.filtre.pointee = "";
      await charger();
      return;
    }
    const pages = Math.max(1, Math.ceil(etat.resultat.total / etat.par_page));
    if (etat.page > pages) { etat.page = pages; await charger(); return; }
    peindre();
  };

  // ------------------------------------------------------------- affichage
  const peindre = () => {
    const r = etat.resultat;
    const solde = r.revenus - r.depenses;
    $("#j-resume").innerHTML = r.total
      ? `${pluriel(r.total, "opération")} · revenus <b class="montant revenu">${euros(r.revenus, { signe: true })}</b>
         · dépenses <b class="montant">${euros(-r.depenses)}</b> · solde <b class="montant${solde > 0 ? " revenu" : ""}">${euros(solde, { signe: true })}</b>`
      : "Aucune opération ne correspond.";
    const tout = $("#j-tout-pointer");
    tout.hidden = !r.a_pointer;
    tout.title = "Pointe les opérations de cette sélection, toutes pages comprises. Celles que les filtres cachent ne changent pas.";
    tout.innerHTML = `${icone("check")}Tout pointer (${r.a_pointer})`;
    const fleche = (cle) => (etat.tri.startsWith(cle) ? (etat.tri.endsWith("desc") ? " ↓" : " ↑") : "");
    const toutes = r.lignes.length > 0 && r.lignes.every((l) => etat.selection.has(l.id));
    $("#j-table").innerHTML = `<thead><tr>
        <th class="j-case"><input type="checkbox" id="j-tout" ${toutes ? "checked" : ""} aria-label="Sélectionner toute la page"></th>
        <th><button class="j-tri" type="button" data-tri="date">Date${fleche("date")}</button></th>
        <th>Libellé</th><th>Classement</th><th>Compte</th>
        <th class="num"><button class="j-tri" type="button" data-tri="montant">Montant${fleche("montant")}</button></th>
        <th class="j-pt" title="Pointée">${icone("check")}</th><th></th></tr></thead>
      <tbody>${r.lignes.map(ligne).join("") || `<tr class="j-vide"><td colspan="8">${aucune()}</td></tr>`}</tbody>`;
    peindreSelection();
    const pages = Math.max(1, Math.ceil(r.total / etat.par_page));
    $("#j-pages").innerHTML = `<button class="btn" type="button" data-page="${etat.page - 1}" ${etat.page <= 1 ? "disabled" : ""}>${icone("left")}Précédente</button>
      <span>Page ${etat.page} sur ${pages}</span>
      <button class="btn" type="button" data-page="${etat.page + 1}" ${etat.page >= pages ? "disabled" : ""}>Suivante${icone("right")}</button>
      <select id="j-par-page" aria-label="Lignes par page">${PAR_PAGE.map((n) => `<option value="${n}" ${n === etat.par_page ? "selected" : ""}>${n} par page</option>`).join("")}</select>`;
  };

  const aucune = () => (FILTRES.some((f) => etat.filtre[f])
    ? "Aucune opération ne correspond à ces filtres."
    : `Aucune opération${etat.toutes ? "" : ` en ${annee}`}. Importe un relevé, ou ajoute une opération à la main.`);

  const ligne = (op) => {
    const aClasser = op.categorie === "À classer" || !op.categorie;
    return `<tr data-id="${op.id}" class="${op.pointee && etat.resultat.pointage ? "j-pointee" : ""}" title="${echapper(histoire(op))}">
      <td class="j-case"><input type="checkbox" data-choisir ${etat.selection.has(op.id) ? "checked" : ""} aria-label="Sélectionner"></td>
      <td class="j-date">${dateCourte(op.date)}<small class="j-mobile"> · ${echapper(op.compte)}</small></td>
      <td class="j-lib"><span>${echapper(op.libelle)}</span>
        ${op.commentaire ? `<small>${echapper(op.commentaire)}</small>` : ""}
        <span class="j-tags">${op.recurrente ? '<span class="tag">récurrente</span>' : ""}${op.budget ? "" : '<span class="tag">hors budget</span>'}${op.saisie ? '<span class="tag">saisie</span>' : ""}${op.banque ? '<span class="tag" title="Lue à la banque : son relevé la complétera">banque</span>' : ""}${op.partage ? `<span class="tag">part de ${euros(op.montant_releve)}</span>` : ""}</span></td>
      <td class="j-cls">${aClasser ? '<span class="tag hors">à classer</span>' : `<span>${echapper(op.categorie)}</span><small>${echapper(op.sous_categorie)}</small>`}</td>
      <td class="j-compte">${echapper(op.compte)}</td>
      <td class="num montant${op.type === "Revenu" ? " revenu" : ""}">${euros(signe(op), { signe: true })}</td>
      <td class="j-pt"><button class="j-pointer" type="button" data-pointer aria-pressed="${op.pointee}"
        title="${op.pointee ? "Pointée : clique pour dépointer" : "Non pointée : clique pour pointer"}" aria-label="${op.pointee ? "Dépointer" : "Pointer"}">${icone("check")}</button></td>
      <td class="j-act"><button class="btn btn-ghost icon-btn" type="button" data-modifier aria-expanded="${etat.ouverte === op.id}"
        title="Modifier" aria-label="Modifier">${icone("pencil")}</button></td>
    </tr>${etat.ouverte === op.id ? `<tr class="j-edition"><td colspan="8">${edition(op)}</td></tr>` : ""}`;
  };

  const histoire = (op) => {
    const morceaux = [op.saisie ? `Saisie${op.cree_par ? ` par ${op.cree_par}` : ""} le ${dateCourte(op.cree_le)}` : `${op.banque ? "Lue à la banque" : "Importée"} le ${dateCourte(op.cree_le)}`];
    if (op.modifie_le) morceaux.push(`modifiée${op.modifie_par ? ` par ${op.modifie_par}` : ""} le ${dateCourte(op.modifie_le)} à ${op.modifie_le.slice(11, 16)}`);
    if (op.classee_main) morceaux.push("classée à la main");
    return morceaux.join(" · ");
  };

  // ------------------------------------------------------- édition sur place
  const edition = (op) => `<form class="j-form" data-op="${op.id}">
      ${op.saisie && !op.partage ? `<label class="field"><span>Date</span><input type="date" name="date" value="${op.date}" required></label>
        <label class="field"><span>Type</span><select name="type">${["Dépense", "Revenu"].map((t) => `<option ${op.type === t ? "selected" : ""}>${t}</option>`).join("")}</select></label>
        <label class="field j-large"><span>Libellé</span><input type="text" name="libelle" value="${echapper(op.libelle)}" required></label>
        <label class="field"><span>Montant (€)</span><input type="text" name="montant" value="${pourChamp(op.montant)}" inputmode="decimal" required></label>
        <label class="field"><span>Compte</span>${selectCompte(op.compte)}</label>` : ""}
      <label class="field"><span>Catégorie</span>${selectCategorie(op.categorie, op.type)}</label>
      <label class="field"><span>Sous-catégorie</span><select name="sous_categorie"></select></label>
      <label class="field j-large"><span>Commentaire</span><input type="text" name="commentaire" value="${echapper(op.commentaire)}"></label>
      <div class="j-coches">
        <label class="check"><input type="checkbox" name="budget" ${op.budget ? "checked" : ""}> Compte dans le budget</label>
        <label class="check"><input type="checkbox" name="recurrente" ${op.recurrente ? "checked" : ""}> Récurrente</label>
      </div>
      <p class="j-histoire">${op.type === "Dépense" && enTravail(op.montant) ? `Soit <b>${enTravail(op.montant)}</b> de ton travail. ` : ""}${echapper(histoire(op))}${op.partage ? `. Une part d'une opération de ${euros(op.montant_releve)}.` : op.saisie ? "" : op.banque ? ". Son relevé la complétera ; ton classement restera." : ". Date, libellé, montant et compte viennent du relevé."}</p>
      <div class="inline-actions">
        <button class="btn btn-primary" type="submit">Enregistrer</button>
        <button class="btn btn-ghost" type="button" data-fermer>Annuler</button>
        <a class="btn btn-ghost" data-regle href="#/reglages?section=classement&vue=regles&${new URLSearchParams({
          mot_cle: op.libelle, categorie: op.categorie === "À classer" ? "" : op.categorie, sous_categorie: op.sous_categorie === "À classer" ? "" : op.sous_categorie })}">${icone("tag")}Créer une règle</a>
        ${op.type === "Dépense" ? `<a class="btn btn-ghost" href="#/rappels?garantie=${op.id}">${icone("shield")}Garantie</a>` : ""}
        ${op.budget ? `<button class="btn btn-ghost" type="button" data-partager>${icone("split")}${op.partage ? "Modifier le partage" : "Partager"}</button>` : ""}
        ${op.partage ? "" : `<button class="btn btn-ghost btn-danger" type="button" data-supprimer>${icone("trash")}Supprimer</button>`}
      </div>
    </form>`;

  const selectCategorie = (valeur, type) => {
    const groupes = ["Dépense", "Revenu"].sort((a, b) => (a === type ? -1 : b === type ? 1 : 0)).concat("Revenu / Dépense");
    const titres = { Dépense: "Dépenses", Revenu: "Revenus", "Revenu / Dépense": "Revenus et dépenses" };
    const connue = !valeur || categories.some((c) => c.nom === valeur) || valeur === "À classer";
    return `<select name="categorie" required><option ${valeur === "À classer" ? "selected" : ""}>À classer</option>
      ${connue ? "" : `<option selected>${echapper(valeur)}</option>`}
      ${groupes.map((g) => `<optgroup label="${titres[g]}">${categories.filter((c) => c.type === g).map((c) =>
        `<option ${c.nom === valeur ? "selected" : ""}>${echapper(c.nom)}</option>`).join("")}</optgroup>`).join("")}</select>`;
  };
  const selectCompte = (valeur) => {
    const noms = comptes.map((c) => c.nom);
    if (valeur && !noms.includes(valeur)) noms.unshift(valeur);
    return `<select name="compte"><option value="">—</option>${noms.map((n) => `<option ${n === valeur ? "selected" : ""}>${echapper(n)}</option>`).join("")}</select>`;
  };

  const ouvrir = (id) => {
    etat.ouverte = etat.ouverte === id ? null : id;
    peindre();
    const f = conteneur.querySelector(`.j-form[data-op="${id}"]`);
    if (!f) return;
    const op = etat.resultat.lignes.find((l) => l.id === id);
    remplirSousCategories(f.sous_categorie, categories, op.categorie, op.sous_categorie, "—");
    f.categorie.addEventListener("change", () => remplirSousCategories(f.sous_categorie, categories, f.categorie.value, "", "—"));
    f.categorie.focus();
  };

  const enregistrer = async (f) => {
    const op = etat.resultat.lignes.find((l) => l.id === Number(f.dataset.op));
    const nouveau = { categorie: f.categorie.value, sous_categorie: f.sous_categorie.value, commentaire: f.commentaire.value,
      budget: f.budget.checked, recurrente: f.recurrente.checked };
    if (op.saisie && !op.partage) {
      const montant = versCentimes(f.montant.value);
      if (montant === null || Number.isNaN(montant)) { echec(new Error("Le montant n'est pas lisible.")); return; }
      Object.assign(nouveau, { date: f.date.value, type: f.type.value, libelle: f.libelle.value, montant: Math.abs(montant), compte: f.compte.value });
    }
    // n'envoyer que ce qui change : un classement inchangé ne doit pas marquer la ligne « classée à la main »
    const champs = Object.fromEntries(Object.entries(nouveau).filter(([k, v]) => v !== op[k]));
    if (!Object.keys(champs).length) { etat.ouverte = null; peindre(); return; }
    try {
      await api.patch(`/api/operations/${op.id}`, champs);
      api.toast("Opération enregistrée.", "ok");
      etat.ouverte = null;
      await charger();
      if (champs.date) await parametres.app.rafraichirMoi();
    } catch (err) { echec(err); }
  };

  // ----------------------------------------------------------- sélection
  const peindreSelection = () => {
    const boite = $("#j-selection");
    const n = etat.selection.size;
    boite.hidden = n === 0;
    boite.innerHTML = n ? `<b>${pluriel(n, "ligne")} sélectionnée${n > 1 ? "s" : ""}</b>
      <button class="btn btn-primary" type="button" data-pointer-selection="true">${icone("check")}Pointer</button>
      <button class="btn" type="button" data-pointer-selection="false">Dépointer</button>
      <button class="btn btn-ghost" type="button" data-deselectionner>Tout désélectionner</button>` : "";
  };
  const pointer = async (ids, pointee) => {
    try {
      const r = await api.post("/api/operations/pointer", { ids, pointee });
      if (ids.length > 1) api.toast(`${pluriel(r.lignes, "ligne")} ${pointee ? "pointée" : "dépointée"}${r.lignes > 1 ? "s" : ""}.`, "ok");
      etat.selection.clear();
      await charger();
    } catch (err) { echec(err); }
  };

  $("#j-tout-pointer").addEventListener("click", async () => {
    const n = etat.resultat.a_pointer;
    if (!window.confirm(`Pointer ${n > 1 ? `les ${n} opérations affichées` : "l'opération affichée"} par ces filtres, toutes pages comprises ?`)) return;
    try {
      const r = await api.post(`/api/operations/tout-pointer?${selection()}`);
      api.toast(`${pluriel(r.lignes, "ligne")} pointée${r.lignes > 1 ? "s" : ""}.`, "ok");
      etat.selection.clear();
      await charger();
    } catch (err) { echec(err); }
  });

  // ----------------------------------------------------------- événements
  const relire = () => { etat.page = 1; etat.selection.clear(); etat.ouverte = null; charger(); };
  const lireFiltres = () => {
    const el = filtres.elements;
    for (const f of FILTRES) etat.filtre[f] = f === "a_classer" ? (el.a_classer.checked ? "true" : "") : el[f].value.trim();
    etat.toutes = el.annee.value === "toutes";
  };
  filtres.addEventListener("submit", (e) => e.preventDefault());
  filtres.elements.texte.addEventListener("input", patient(() => { lireFiltres(); relire(); }));
  filtres.addEventListener("change", (e) => {
    if (e.target.name === "texte") return;
    if (e.target.name === "categorie") {
      remplirSousCategories(filtres.elements.sous_categorie, categories, e.target.value, "", "Toutes les sous-catégories");
    }
    lireFiltres();
    relire();
  });
  $("#j-effacer").addEventListener("click", () => {
    filtres.reset();
    for (const f of ["texte", "annee", "du", "au"]) filtres.elements[f].value = "";   // vidés, pas remis à ceux du lien
    remplirSousCategories(filtres.elements.sous_categorie, categories, "", "", "Toutes les sous-catégories");
    lireFiltres();
    relire();
  });

  $("#j-table").addEventListener("click", (e) => {
    const tri = e.target.closest("[data-tri]");
    if (tri) {
      const cle = tri.dataset.tri;
      etat.tri = etat.tri === `${cle}_desc` ? `${cle}_asc` : `${cle}_desc`;
      etat.page = 1;
      charger();
      return;
    }
    const tr = e.target.closest("tr[data-id]");
    const id = tr ? Number(tr.dataset.id) : null;
    if (e.target.closest("[data-pointer]")) {
      const op = etat.resultat.lignes.find((l) => l.id === id);
      pointer([id], !op.pointee);
    } else if (e.target.closest("[data-modifier]")) {
      ouvrir(id);
    } else if (e.target.closest("[data-fermer]")) {
      etat.ouverte = null;
      peindre();
    } else if (e.target.closest("[data-partager]")) {
      const f = e.target.closest(".j-form");
      const op = etat.resultat.lignes.find((l) => l.id === Number(f.dataset.op));
      monterPartage(f.parentElement, op, { choixCategorie: selectCategorie, echec,
        remplirSous: (select, categorie, valeur) => remplirSousCategories(select, categories, categorie, valeur, "—"),
        fini: async (message) => { api.toast(message, "ok"); etat.ouverte = null; await charger(); } });
    } else if (e.target.closest("[data-supprimer]")) {
      const f = e.target.closest(".j-form");
      const op = etat.resultat.lignes.find((l) => l.id === Number(f.dataset.op));
      if (!confirm(`Supprimer « ${op.libelle} » du ${dateCourte(op.date)} (${euros(signe(op), { signe: true })}) ?`)) return;
      api.del(`/api/operations/${op.id}`).then(async () => {
        api.toast("Opération supprimée.", "ok");
        etat.ouverte = null;
        await charger();
        await parametres.app.rafraichirMoi();
      }).catch(echec);
    }
  });
  $("#j-table").addEventListener("change", (e) => {
    if (e.target.id === "j-tout") {
      for (const l of etat.resultat.lignes) { if (e.target.checked) etat.selection.add(l.id); else etat.selection.delete(l.id); }
      conteneur.querySelectorAll("[data-choisir]").forEach((c) => { c.checked = e.target.checked; });
      peindreSelection();
    } else if (e.target.matches("[data-choisir]")) {
      const id = Number(e.target.closest("tr").dataset.id);
      if (e.target.checked) etat.selection.add(id); else etat.selection.delete(id);
      $("#j-tout").checked = etat.resultat.lignes.every((l) => etat.selection.has(l.id));
      peindreSelection();
    }
  });
  $("#j-table").addEventListener("submit", (e) => { e.preventDefault(); enregistrer(e.target); });
  $("#j-selection").addEventListener("click", (e) => {
    const b = e.target.closest("[data-pointer-selection]");
    if (b) pointer([...etat.selection], b.dataset.pointerSelection === "true");
    else if (e.target.closest("[data-deselectionner]")) { etat.selection.clear(); peindre(); }
  });
  $("#j-pages").addEventListener("click", (e) => {
    const b = e.target.closest("[data-page]");
    if (!b || b.disabled) return;
    etat.page = Number(b.dataset.page);
    etat.ouverte = null;
    charger().then(() => window.scrollTo(0, 0));
  });
  $("#j-pages").addEventListener("change", (e) => {
    if (e.target.id !== "j-par-page") return;
    etat.par_page = Number(e.target.value);
    relire();
  });

  // ------------------------------------------------------- saisie à la main
  const saisie = $("#j-saisie");
  $("#j-ajouter").addEventListener("click", () => {
    if (!saisie.hidden) { saisie.hidden = true; return; }
    const aujourdhui = new Date();
    const iso = new Date(aujourdhui.getTime() - aujourdhui.getTimezoneOffset() * 60000).toISOString().slice(0, 10);
    saisie.innerHTML = `<h2 class="j-titre">Ajouter une opération</h2>
      <div class="j-form">
        <label class="field"><span>Date</span><input type="date" name="date" value="${iso}" required></label>
        <label class="field"><span>Type</span><select name="type"><option>Dépense</option><option>Revenu</option></select></label>
        <label class="field j-large"><span>Libellé</span><input type="text" name="libelle" required placeholder="ESPECES MARCHE"></label>
        <label class="field"><span>Montant (€)</span><input type="text" name="montant" inputmode="decimal" required placeholder="12,50"></label>
        <label class="field"><span>Compte</span>${selectCompte(comptes.find((c) => c.nature === "courant")?.nom || "")}</label>
        <label class="field"><span>Catégorie</span><select name="categorie"><option value="">Selon les règles</option>${categories.map((c) =>
          `<option>${echapper(c.nom)}</option>`).join("")}</select></label>
        <label class="field"><span>Sous-catégorie</span><select name="sous_categorie"></select></label>
        <label class="field j-large"><span>Commentaire</span><input type="text" name="commentaire"></label>
        <div class="inline-actions"><button class="btn btn-primary" type="submit">Ajouter</button>
          <button class="btn btn-ghost" type="button" data-fermer>Annuler</button></div>
      </div>`;
    remplirSousCategories(saisie.sous_categorie, categories, "", "", "—");
    saisie.categorie.addEventListener("change", () => remplirSousCategories(saisie.sous_categorie, categories, saisie.categorie.value, "", "—"));
    saisie.querySelector("[data-fermer]").addEventListener("click", () => { saisie.hidden = true; });
    saisie.hidden = false;
    saisie.libelle.focus();
  });
  saisie.addEventListener("submit", async (e) => {
    e.preventDefault();
    const montant = versCentimes(saisie.montant.value);
    if (montant === null || Number.isNaN(montant)) { echec(new Error("Le montant n'est pas lisible.")); return; }
    const corps = { date: saisie.date.value, type: saisie.type.value, libelle: saisie.libelle.value, montant: Math.abs(montant),
      compte: saisie.compte.value, categorie: saisie.categorie.value, sous_categorie: saisie.sous_categorie.value,
      commentaire: saisie.commentaire.value };
    try {
      await api.post("/api/operations", corps);
      api.toast("Opération ajoutée.", "ok");
      saisie.hidden = true;
      await charger();
      await parametres.app.rafraichirMoi();
    } catch (err) { echec(err); }
  });

  await charger();
  if (q.get("ajouter")) $("#j-ajouter").click();
}

/** Sous-catégories de la catégorie choisie (cascade) ; la valeur courante est gardée même hors liste. */
function remplirSousCategories(select, categories, categorie, valeur, vide) {
  const cat = categories.find((c) => c.nom === categorie);
  const noms = (cat?.sous_categories || []).map((s) => s.nom);
  if (categorie === "À classer") noms.push("À classer");
  if (valeur && !noms.includes(valeur)) noms.unshift(valeur);
  select.innerHTML = `<option value="">${vide}</option>${noms.map((n) => `<option ${n === valeur ? "selected" : ""}>${echapper(n)}</option>`).join("")}`;
  select.disabled = !categorie && !valeur && vide !== "—";
}

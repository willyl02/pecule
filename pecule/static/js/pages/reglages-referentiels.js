// Réglages → Catégories, Comptes, Périodicités, Hypothèses : édition sur place, confirmation avant suppression.
import * as api from "../api.js";
import { echapper, euros, MOIS, pourChamp, versCentimes } from "../format.js";
import { icone } from "../icones.js";
import { brancherFormulaire, formulaire, listeTitulaires, supprimerLivret } from "./epargne.js";

export const SECTIONS_REFERENTIELS = [
  { id: "categories", titre: "Catégories", resume: "Et leurs sous-catégories, nature 50/30/20, budget variable", icone: "pie", afficher: categories },
  { id: "comptes", titre: "Comptes", resume: "Compte courant, cartes à débit différé, livrets", icone: "card", afficher: comptes },
  { id: "periodicites", titre: "Périodicités", resume: "Mensuel, trimestriel… et leur 1er mois", icone: "calendar", afficher: periodicites },
  { id: "hypotheses", titre: "Hypothèses", resume: "Taux et frais utilisés dans les calculs", icone: "trend", afficher: hypotheses },
];

const MIXTE = "Revenu / Dépense";   // catégorie qui reçoit les deux (virements internes, à classer…)
const operations = (n) => (n ? `${n} opération${n > 1 ? "s" : ""}` : "aucune opération");
const echec = (err) => api.toast(err.message, "erreur");

// ---------------------------------------------------------------- catégories
async function categories(boite) {
  const ouvertes = new Set();
  let filtre = "toutes";
  const peindre = async () => {
    const liste = await api.get("/api/categories");
    const visibles = liste.filter((c) => filtre === "toutes" || c.type === filtre || c.type === MIXTE);
    boite.innerHTML = `<p class="st-intro">Le classement des opérations. Le <b>type</b> dit si la catégorie reçoit des
        revenus ou des dépenses ; la <b>nature 50/30/20</b> sert aux Tendances ; <b>budget variable</b> en fait un poste
        de la Prévision (une catégorie de revenu cochée y a sa ligne à part). Renommer met à jour tout le journal.</p>
      <div class="inline-actions" style="margin-bottom:12px">
        <div class="segmented" id="filtre">${[["toutes", "Toutes"], ["Dépense", "Dépenses"], ["Revenu", "Revenus"]].map(([v, l]) =>
          `<button type="button" data-v="${v}" aria-pressed="${filtre === v}">${l}</button>`).join("")}</div>
        <button class="btn" type="button" id="nouvelle">${icone("plus")}Nouvelle catégorie</button>
      </div>
      <div class="cards" id="liste">${visibles.map(carteCategorie).join("") || '<p class="st-intro">Aucune catégorie pour l\'instant.</p>'}</div>`;
    boite.querySelectorAll("#filtre button").forEach((b) => b.addEventListener("click", () => { filtre = b.dataset.v; peindre(); }));
    boite.querySelector("#nouvelle").addEventListener("click", () => {
      const liste = boite.querySelector("#liste");
      liste.insertAdjacentHTML("afterbegin", carteCategorie({ id: null, nom: "", type: filtre === "Revenu" ? "Revenu" : "Dépense",
        nature: null, budget_variable: false, operations: 0, sous_categories: [] }, true));
      brancher(liste.firstElementChild);
      liste.querySelector("input[name=nom]").focus();
    });
    boite.querySelectorAll("#liste > details").forEach(brancher);
  };
  // Pour une catégorie de revenu, la case donne une ligne à part dans la Prévision (prevision.md, lignes 16 et 17).
  const libelleCase = (type) => (type === "Revenu" ? "Ligne à part dans la prévision" : "Budget variable");
  const carteCategorie = (c, ouverte = false) => `<details class="card ref" data-id="${c.id ?? ""}" ${ouverte || ouvertes.has(c.id) ? "open" : ""}>
    <summary><b>${echapper(c.nom || "Nouvelle catégorie")}</b>
      <span class="tag">${c.type}</span>${c.nature ? `<span class="tag">${c.nature}</span>` : ""}${c.budget_variable ? `<span class="tag">${c.type === "Revenu" ? "ligne de prévision" : "budget variable"}</span>` : ""}
      <small>${operations(c.operations)} · ${c.sous_categories.length} sous-catégorie${c.sous_categories.length > 1 ? "s" : ""}</small></summary>
    <form class="ref-form" data-cat>
      <label class="field"><span>Nom</span><input type="text" name="nom" value="${echapper(c.nom)}" required></label>
      <label class="field"><span>Type</span><select name="type">${["Dépense", "Revenu", MIXTE].map((t) => `<option ${c.type === t ? "selected" : ""}>${t}</option>`).join("")}</select></label>
      <label class="field"><span>Nature 50/30/20</span><select name="nature"><option value="">—</option>${["Besoin", "Envie", "Épargne"].map((n) =>
        `<option ${c.nature === n ? "selected" : ""}>${n}</option>`).join("")}</select></label>
      <label class="check ref-check"><input type="checkbox" name="budget_variable" ${c.budget_variable ? "checked" : ""}> <span data-libelle-bv>${libelleCase(c.type)}</span></label>
      <div class="inline-actions ref-actions"><button class="btn btn-primary" type="submit">Enregistrer</button>
        ${c.id ? `<button class="btn btn-ghost btn-danger" type="button" data-supprimer>${icone("trash")}Supprimer</button>` : ""}</div>
    </form>
    ${c.id ? `<div class="sc-liste">${c.sous_categories.map((s) => `<form class="sc" data-sc="${s.id}">
        <input type="text" name="nom" value="${echapper(s.nom)}" aria-label="Sous-catégorie" required>
        <small>${operations(s.operations)}</small>
        <button class="btn btn-ghost icon-btn" type="submit" title="Enregistrer" aria-label="Enregistrer">${icone("check")}</button>
        <button class="btn btn-ghost icon-btn btn-danger" type="button" data-supprimer-sc title="Supprimer" aria-label="Supprimer">${icone("trash")}</button>
      </form>`).join("")}
      <form class="sc" data-nouvelle-sc><input type="text" name="nom" placeholder="Nouvelle sous-catégorie" aria-label="Nouvelle sous-catégorie" required>
        <small></small><button class="btn" type="submit">${icone("plus")}Ajouter</button></form></div>` : ""}
  </details>`;
  const brancher = (carte) => {
    const id = carte.dataset.id ? Number(carte.dataset.id) : null;
    carte.addEventListener("toggle", () => { if (carte.open) ouvertes.add(id); else ouvertes.delete(id); });
    const f = carte.querySelector("[data-cat]");
    f.type.addEventListener("change", () => { f.querySelector("[data-libelle-bv]").textContent = libelleCase(f.type.value); });
    f.addEventListener("submit", async (e) => {
      e.preventDefault();
      try {
        const r = await api.post("/api/categories", { id, nom: f.nom.value, type: f.type.value, nature: f.nature.value || null,
          budget_variable: f.budget_variable.checked });
        ouvertes.add(r.id);
        api.toast(`« ${f.nom.value.trim()} » enregistrée.`, "ok");
        await peindre();
      } catch (err) { echec(err); }
    });
    f.querySelector("[data-supprimer]")?.addEventListener("click", async () => {
      if (!confirm(`Supprimer la catégorie « ${f.nom.value} » et ses sous-catégories ?`)) return;
      try { await api.del(`/api/categories/${id}`); await peindre(); } catch (err) { echec(err); }
    });
    carte.querySelectorAll("[data-sc]").forEach((s) => {
      s.addEventListener("submit", async (e) => {
        e.preventDefault();
        try { await api.post("/api/sous-categories", { id: Number(s.dataset.sc), categorie_id: id, nom: s.nom.value }); await peindre(); api.toast("Sous-catégorie enregistrée.", "ok"); } catch (err) { echec(err); }
      });
      s.querySelector("[data-supprimer-sc]").addEventListener("click", async () => {
        if (!confirm(`Supprimer la sous-catégorie « ${s.nom.value} » ?`)) return;
        try { await api.del(`/api/sous-categories/${s.dataset.sc}`); await peindre(); } catch (err) { echec(err); }
      });
    });
    carte.querySelector("[data-nouvelle-sc]")?.addEventListener("submit", async (e) => {
      e.preventDefault();
      try { await api.post("/api/sous-categories", { categorie_id: id, nom: e.target.nom.value }); await peindre(); } catch (err) { echec(err); }
    });
  };
  await peindre();
}

// ------------------------------------------------------------ listes simples
/** Une liste de fiches modifiables sur place : chaque élément est un formulaire, plus un bouton « Ajouter ». */
async function listeEditable(boite, { intro, url, cle = "id", titre, nouveau, champs, versCorps, ajouter, apres = () => {} }) {
  const peindre = async (enPlus = null) => {
    const liste = await api.get(url);
    const elements = enPlus ? [...liste, enPlus] : liste;
    boite.innerHTML = `<p class="st-intro">${intro}</p>
      <div class="cards">${elements.map((x) => `<form class="card ref-form ref-ligne" data-cle="${echapper(x[cle] ?? "")}">
        <div class="ref-titre"><b>${echapper(titre(x))}</b>${x.operations !== undefined ? `<small>${operations(x.operations)}</small>` : ""}</div>
        ${champs(x)}
        <div class="inline-actions ref-actions"><button class="btn btn-primary" type="submit">Enregistrer</button>
          ${x[cle] != null && x[cle] !== "" ? `<button class="btn btn-ghost btn-danger" type="button" data-supprimer>${icone("trash")}Supprimer</button>` : ""}</div>
      </form>`).join("") || '<p class="st-intro">Rien pour l\'instant.</p>'}</div>
      <p class="inline-actions" style="margin-top:14px"><button class="btn" type="button" data-ajouter>${icone("plus")}${ajouter}</button></p>`;
    boite.querySelector("[data-ajouter]").addEventListener("click", async () => {
      await peindre(nouveau());
      boite.querySelector("form:last-of-type input")?.focus();
    });
    boite.querySelectorAll("form").forEach((f) => {
      const ident = f.dataset.cle;
      f.addEventListener("submit", async (e) => {
        e.preventDefault();
        let corps;
        try { corps = versCorps(f, ident); } catch (err) { echec(err); return; }
        try { await api.post(url, corps); api.toast("Enregistré.", "ok"); apres(); await peindre(); } catch (err) { echec(err); }
      });
      f.querySelector("[data-supprimer]")?.addEventListener("click", async () => {
        if (!confirm(`Supprimer « ${titre(Object.fromEntries(new FormData(f)))} » ?`)) return;
        try { await api.del(`${url}/${encodeURIComponent(ident)}`); apres(); await peindre(); } catch (err) { echec(err); }
      });
    });
  };
  await peindre();
}

const texte = (nom, libelle, valeur, extra = "") => `<label class="field"><span>${libelle}</span>
  <input type="text" name="${nom}" value="${echapper(valeur ?? "")}" ${extra}></label>`;

const NATURES_COMPTE = [["courant", "Compte courant"], ["carte", "Carte à débit différé"], ["epargne", "Épargne"], ["autre", "Autre"]];

async function comptes(boite, parametres) {
  boite.innerHTML = '<div></div><section id="st-livrets"></section>';
  await Promise.all([listeComptes(boite.firstElementChild, parametres), livrets(boite.lastElementChild, parametres)]);
}

/** Les livrets de la page Épargne, avec le même formulaire : ce sont les mêmes, modifiés ici ou là-bas. */
async function livrets(zone, parametres) {
  const e = await api.get(`/api/epargne?${new URLSearchParams({ annee: parametres.annee })}`);
  const apres = () => { parametres.app.rafraichirLivrets(); livrets(zone, parametres).catch(echec); };
  const supprimer = `<button class="btn btn-ghost btn-danger" type="button" data-supprimer-livret>${icone("trash")}Supprimer</button>`;
  zone.innerHTML = `<h3>Tes livrets</h3>
    <p class="st-intro">Les mêmes que dans <a href="#/epargne">Épargne</a> : ajouté, modifié ou supprimé ici, un livret l'est aussi là-bas,
      et inversement. Leurs soldes se saisissent dans Épargne.</p>
    ${listeTitulaires(e)}
    <div class="cards">${e.livrets.map((l) => `<div class="card" data-livret="${l.id}">
      <div class="ref-titre"><b>${echapper(l.nom || l.titulaire)}</b><small><a href="#/livret?id=${l.id}">estimé à ${euros(l.solde_estime)}</a></small></div>
      ${formulaire(e, l, { id: `st-livret-${l.id}`, second: supprimer })}</div>`).join("") || '<p class="st-intro">Aucun livret pour l\'instant.</p>'}
      <div class="card"><div class="ref-titre"><b>Ajouter un livret</b></div>${formulaire(e, null, { id: "st-livret-ajouter" })}</div></div>`;
  zone.querySelectorAll("form").forEach((f) => brancherFormulaire(f, e, apres));
  zone.querySelectorAll("[data-supprimer-livret]").forEach((b) => b.addEventListener("click", () =>
    supprimerLivret(e.livrets.find((l) => String(l.id) === b.closest("[data-livret]").dataset.livret), apres)));
}

function listeComptes(boite, parametres) {
  return listeEditable(boite, {
    apres: parametres.app.rafraichirLivrets,      // le menu suit
    intro: `Les comptes du journal. Pour une <b>carte à débit différé</b>, ses 4 chiffres de fin : ce sont eux qui, dans le
      nom d'un fichier d'export, disent à quel compte il appartient. Renommer un compte met à jour tout le journal.
      Tes livrets sont plus bas.`,
    url: "/api/comptes", titre: (x) => x.nom || "Nouveau compte", ajouter: "Ajouter un compte",
    nouveau: () => ({ id: null, nom: "", nature: "courant", numero_compte: "", numero_carte: "", decouvert: 0 }),
    // « Épargne » ne se propose plus : un livret s'ajoute avec les livrets ; un ancien compte garde sa nature
    champs: (x) => `${x.nature === "epargne" && !x.operations ? `<p class="an-note ref-epargne-vide">${icone("info")}<span>Ce compte n'a aucune
        opération et n'est relié à aucun livret. Tes livrets sont plus bas : tu peux le supprimer.</span></p>` : ""}
      ${texte("nom", "Nom", x.nom, "required")}
      <label class="field"><span>Nature</span><select name="nature">${NATURES_COMPTE.filter(([v]) => v !== "epargne" || x.nature === v).map(([v, l]) =>
        `<option value="${v}" ${x.nature === v ? "selected" : ""}>${l}</option>`).join("")}</select></label>
      ${texte("numero_compte", "Numéro de compte", x.numero_compte, 'autocomplete="off"')}
      ${texte("numero_carte", "Carte : 4 chiffres de fin", x.numero_carte, 'inputmode="numeric" maxlength="4" autocomplete="off"')}
      ${texte("decouvert", "Découvert autorisé (€)", pourChamp(x.decouvert), 'inputmode="decimal"')}`,
    versCorps: (f, ident) => {
      const decouvert = versCentimes(f.decouvert.value);
      if (Number.isNaN(decouvert)) throw new Error("Le découvert autorisé n'est pas un montant.");
      return { id: ident ? Number(ident) : null, nom: f.nom.value, nature: f.nature.value, numero_compte: f.numero_compte.value || null,
        numero_carte: f.numero_carte.value || null, decouvert: Math.abs(decouvert ?? 0) };
    },
  });
}

function periodicites(boite) {
  return listeEditable(boite, {
    intro: `Comment reviennent les charges et les revenus. <b>Mois consécutifs</b> : les échéances se suivent d'un mois sur
      l'autre à partir du 1er mois (un abonnement de 10 mois, de septembre à juin) ; sinon elles sont réparties sur l'année
      (4 par an : tous les 3 mois).`,
    url: "/api/periodicites", titre: (x) => x.nom || "Nouvelle périodicité", ajouter: "Ajouter une périodicité",
    nouveau: () => ({ id: null, nom: "", occurrences: 12, premier_mois: null, mois_consecutifs: false }),
    champs: (x) => `${texte("nom", "Nom", x.nom, "required")}
      ${texte("occurrences", "Échéances par an", x.occurrences, 'inputmode="numeric"')}
      <label class="field"><span>1er mois</span><select name="premier_mois"><option value="">—</option>${MOIS.map((m, i) =>
        `<option value="${i + 1}" ${x.premier_mois === i + 1 ? "selected" : ""}>${m}</option>`).join("")}</select></label>
      <label class="check ref-check"><input type="checkbox" name="mois_consecutifs" ${x.mois_consecutifs ? "checked" : ""}> Mois consécutifs</label>`,
    versCorps: (f, ident) => {
      const occurrences = Number(f.occurrences.value);
      if (!Number.isInteger(occurrences)) throw new Error("Le nombre d'échéances par an est un nombre entier.");
      return { id: ident ? Number(ident) : null, nom: f.nom.value, occurrences,
        premier_mois: f.premier_mois.value ? Number(f.premier_mois.value) : null, mois_consecutifs: f.mois_consecutifs.checked };
    },
  });
}

function hypotheses(boite) {
  return listeEditable(boite, {
    intro: `Les taux et frais que les calculs utilisent (frais de gestion des taxes, revalorisation des bases, taux du Livret A…).
      Note la source dans le commentaire : tu sauras d'où vient le chiffre l'an prochain. Un taux s'écrit en décimal (3 % = 0,03).`,
    url: "/api/hypotheses", cle: "cle", titre: (x) => x.libelle || x.cle || "Nouvelle hypothèse", ajouter: "Ajouter une hypothèse",
    nouveau: () => ({ cle: "", libelle: "", valeur: null, commentaire: "" }),
    champs: (x) => `${x.cle ? `<input type="hidden" name="cle" value="${echapper(x.cle)}">` : texte("cle", "Clé (ex. taux_livret_a)", "", "required")}
      ${texte("libelle", "Libellé", x.libelle)}
      ${texte("valeur", "Valeur", x.valeur === null || x.valeur === undefined ? "" : String(x.valeur).replace(".", ","), 'inputmode="decimal"')}
      ${texte("commentaire", "Source, commentaire", x.commentaire)}`,
    versCorps: (f) => {
      const brut = f.valeur.value.trim().replace(/\s/g, "").replace(",", ".");
      const valeur = brut === "" ? null : Number(brut);
      if (Number.isNaN(valeur)) throw new Error("La valeur n'est pas un nombre.");
      return { cle: f.cle.value.trim(), libelle: f.libelle.value, valeur, commentaire: f.commentaire.value };
    },
  });
}


// Paiements en plusieurs fois (docs/reference/recurrent.md § 3) : un formulaire avec l'aperçu en direct et le premier
// contrôle qui échoue, puis les plans en cours et terminés. Chaque plan alimente l'échéancier jusqu'à sa dernière
// échéance, puis en sort tout seul.
import * as api from "../api.js";
import { dateCourte, echapper, euros, pourChamp, versCentimes } from "../format.js";
import { icone } from "../icones.js";

const lire = (texte) => `<details class="tb-lire"><summary>${icone("info")}Comment lire</summary>${texte}</details>`;
const STATUTS = { "En cours": "ec-en-cours", "À venir": "ec-a-venir", "Soldé": "ec-solde" };

/** Les contrôles de la feuille, dans son ordre (les mêmes que le serveur) : le premier qui échoue, ou null. */
function controler(v) {
  if (!v.marchand) return "Indique le marchand.";
  if (!(Number.isInteger(v.montant_total) && v.montant_total > 0)) return "Le montant total doit être positif.";
  if (!(Number.isInteger(v.echeances) && v.echeances >= 2 && v.echeances <= 24)) return "Le nombre d'échéances va de 2 à 24.";
  if (!/^\d{4}-\d{2}-\d{2}$/.test(v.premiere_echeance)) return "Indique la date de la 1re échéance.";
  if (!v.categorie) return "Choisis une catégorie.";
  return null;
}

function tuiles(t) {
  const tuile = (cle, titre, valeur, brut, note = "") => `<div class="tb-tuile" data-indicateur="${cle}" ${brut !== undefined ? `data-valeur="${brut}"` : ""}>
      <span class="tb-titre">${titre}</span><b class="tb-valeur montant">${echapper(valeur)}</b>${note ? `<small>${note}</small>` : ""}</div>`;
  return tuile("total", "Montant total des plans", euros(t.total), t.total)
    + tuile("reste", "Reste à payer", euros(t.reste), t.reste,
      t.avancement === null || t.avancement === undefined ? "" : `${Math.round(t.avancement * 100)} % déjà payé`)
    + tuile("mensualites", "Mensualités en cours", euros(t.mensualites_en_cours), t.mensualites_en_cours,
      `${t.en_cours} plan${t.en_cours > 1 ? "s" : ""} en cours`)
    + tuile("prochaine", "Prochaine échéance", t.prochaine ? dateCourte(t.prochaine) : "–");
}

function carte(p) {
  const pourcent = Math.round((p.avancement || 0) * 100);
  return `<article class="card ec-plan" data-id="${p.id}">
    <div class="ec-tete"><b>${echapper(p.marchand)}</b><span class="tag ${STATUTS[p.statut] || ""}">${p.statut}</span></div>
    <div class="ec-sous">${euros(p.montant_total)} en ${p.echeances} fois · ${euros(p.montant_echeance)} par échéance${
  p.paye_via ? ` · via ${echapper(p.paye_via)}` : ""}</div>
    <div class="ec-barre" role="progressbar" aria-valuemin="0" aria-valuemax="${p.echeances}" aria-valuenow="${p.payees}"
      aria-label="Échéances payées"><span style="width:${pourcent}%"></span></div>
    <dl class="ec-chiffres">
      <div><dt>Payées</dt><dd>${p.payees} / ${p.echeances}</dd></div>
      <div><dt>Reste</dt><dd class="montant">${euros(p.reste)}</dd></div>
      <div><dt>${p.prochaine ? "Prochaine" : "Dernière"}</dt><dd>${dateCourte(p.prochaine || p.derniere)}</dd></div>
      <div><dt>Catégorie</dt><dd>${echapper(p.categorie)}${p.sous_categorie ? ` / ${echapper(p.sous_categorie)}` : ""}</dd></div>
    </dl>
    <div class="inline-actions">
      <button class="btn btn-ghost" type="button" data-modifier="${p.id}">${icone("pencil")}Modifier</button>
      <button class="btn btn-ghost btn-danger" type="button" data-supprimer="${p.id}">${icone("trash")}Supprimer</button>
    </div>
  </article>`;
}

export async function afficher(conteneur) {
  conteneur.innerHTML = `<div class="head"><div><h1>En plusieurs fois</h1>
      <div class="head-sub">Les paiements en plusieurs fois : chacun compte dans l'échéancier jusqu'à sa dernière échéance,
        puis en sort tout seul.</div></div></div>
    <section class="tb-tuiles" id="ec-totaux" aria-label="Totaux"></section>
    <div class="ec-grille">
      <section class="card tb-carte ec-saisie"><h2 id="ec-titre">Ajouter un paiement</h2><form id="ec-formulaire" autocomplete="off"></form></section>
      <div class="ec-plans" id="ec-plans"></div>
    </div>
    ${lire(`<p>Le montant par échéance est le total divisé par le nombre d'échéances, arrondi au centime : la somme des
      échéances peut différer du total de quelques centimes. Les échéances tombent chaque mois à la date anniversaire
      de la première ; une échéance est comptée payée dès que son jour est atteint.</p>`)}`;

  const formulaire = conteneur.querySelector("#ec-formulaire");
  const [categories, comptes] = await Promise.all([api.get("/api/categories"), api.get("/api/comptes")]);
  const depenses = categories.filter((c) => c.type !== "Revenu");
  let plans = [];
  let modifie = null;     // le plan en cours de modification

  const optionsSous = (categorie, choisie = "") => `<option value="">—</option>${(depenses.find((c) => c.nom === categorie)?.sous_categories || [])
    .map((s) => `<option ${s.nom === choisie ? "selected" : ""}>${echapper(s.nom)}</option>`).join("")}`;

  function remplir(p = {}) {
    formulaire.innerHTML = `<div class="ec-champs">
        <label class="field ec-large"><span>Marchand</span><input type="text" name="marchand" value="${echapper(p.marchand || "")}"></label>
        <label class="field"><span>Montant total (€)</span><input type="text" name="montant_total" inputmode="decimal" value="${pourChamp(p.montant_total)}"></label>
        <label class="field"><span>Nombre d'échéances</span><input type="number" name="echeances" min="2" max="24" value="${p.echeances ?? ""}"></label>
        <label class="field"><span>1<sup>re</sup> échéance</span><input type="date" name="premiere_echeance" value="${p.premiere_echeance || ""}"></label>
        <label class="field"><span>Payé via</span><select name="paye_via"><option value="">—</option>${comptes.map((c) => `<option ${
  c.nom === p.paye_via ? "selected" : ""}>${echapper(c.nom)}</option>`).join("")}</select></label>
        <label class="field"><span>Catégorie</span><select name="categorie"><option value="">—</option>${depenses.map((c) => `<option ${
  c.nom === p.categorie ? "selected" : ""}>${echapper(c.nom)}</option>`).join("")}</select></label>
        <label class="field"><span>Sous-catégorie</span><select name="sous_categorie">${optionsSous(p.categorie, p.sous_categorie)}</select></label>
      </div>
      <div class="ec-apercu" id="ec-apercu" aria-live="polite"></div>
      <p class="ec-controle" aria-live="polite"></p>
      <div class="inline-actions">
        <button class="btn btn-primary" type="submit">${modifie ? "Enregistrer" : "Ajouter le paiement"}</button>
        ${modifie ? '<button class="btn" type="button" data-annuler>Annuler</button>' : ""}
      </div>`;
    conteneur.querySelector("#ec-titre").textContent = modifie ? `Modifier « ${p.marchand} »` : "Ajouter un paiement";
    verifier();
  }

  function valeurs() {
    const f = new FormData(formulaire);
    const n = f.get("echeances");
    return {
      marchand: String(f.get("marchand") || "").trim(), montant_total: versCentimes(f.get("montant_total")),
      echeances: n === "" || n === null ? null : Number(n), premiere_echeance: f.get("premiere_echeance") || "",
      categorie: f.get("categorie") || "", sous_categorie: f.get("sous_categorie") || "", paye_via: f.get("paye_via") || "",
    };
  }

  let demande = 0;
  async function verifier() {
    const v = valeurs();
    const echec = controler(v);
    formulaire.querySelector(".ec-controle").innerHTML = echec ? `${icone("warning")}${echec}` : "";
    formulaire.querySelector("[type=submit]").disabled = Boolean(echec);
    const apercu = formulaire.querySelector("#ec-apercu");
    const calculable = v.montant_total > 0 && v.echeances >= 2 && v.echeances <= 24 && v.premiere_echeance;
    if (!calculable) {
      apercu.innerHTML = '<span class="ec-vide">L\'aperçu s\'affiche dès que le montant, le nombre d\'échéances et la date sont donnés.</span>';
      return;
    }
    const numero = ++demande;
    try {
      const a = await api.get(`/api/echelonnes/apercu?montant_total=${v.montant_total}&echeances=${v.echeances}&premiere=${v.premiere_echeance}`);
      if (numero !== demande) return;   // une frappe plus récente a déjà répondu
      apercu.innerHTML = `<div><span>Par échéance</span><b class="montant">${euros(a.montant_echeance)}</b></div>
        <div><span>Dernière échéance</span><b>${dateCourte(a.derniere)}</b></div>
        ${a.montant_echeance * v.echeances !== v.montant_total ? `<small>${v.echeances} × ${euros(a.montant_echeance)} = ${
  euros(a.montant_echeance * v.echeances)} : l'arrondi au centime</small>` : ""}`;
    } catch (err) {
      if (numero === demande) apercu.textContent = "";
    }
  }

  async function recharger() {
    const d = await api.get("/api/echelonnes");
    plans = d.plans;
    conteneur.querySelector("#ec-totaux").innerHTML = tuiles(d.totaux);
    const ouverts = plans.filter((p) => p.statut !== "Soldé");
    const soldes = plans.filter((p) => p.statut === "Soldé");
    conteneur.querySelector("#ec-plans").innerHTML = `<h2 class="ec-h2">En cours et à venir</h2>
      ${ouverts.length ? ouverts.map(carte).join("") : '<p class="tb-vide">Aucun paiement en cours.</p>'}
      ${soldes.length ? `<h2 class="ec-h2">Terminés</h2>${soldes.map(carte).join("")}` : ""}`;
  }

  formulaire.addEventListener("input", verifier);
  formulaire.addEventListener("change", (e) => {
    if (e.target.name === "categorie") formulaire.sous_categorie.innerHTML = optionsSous(e.target.value);
    verifier();
  });
  formulaire.addEventListener("click", (e) => {
    if (e.target.closest("[data-annuler]")) { modifie = null; remplir(); }
  });
  formulaire.addEventListener("submit", async (e) => {
    e.preventDefault();
    const v = valeurs();
    if (controler(v)) return;
    try {
      if (modifie) await api.put(`/api/echelonnes/${modifie}`, v);
      else await api.post("/api/echelonnes", v);
      api.toast(modifie ? "Paiement enregistré." : "Paiement ajouté : il compte dans l'échéancier.", "ok");
      modifie = null;
      remplir();
      await recharger();
    } catch (err) {
      api.toast(err.message, "erreur");
    }
  });

  conteneur.querySelector("#ec-plans").addEventListener("click", async (e) => {
    const bouton = e.target.closest("[data-modifier], [data-supprimer]");
    if (!bouton) return;
    const p = plans.find((x) => x.id === Number(bouton.dataset.modifier || bouton.dataset.supprimer));
    if (!p) return;
    if (bouton.dataset.modifier) {
      modifie = p.id;
      remplir(p);
      formulaire.scrollIntoView({ block: "center", behavior: "smooth" });
      return;
    }
    if (!confirm(`Supprimer le paiement « ${p.marchand} » ? Ses échéances quittent l'échéancier.`)) return;
    try {
      await api.del(`/api/echelonnes/${p.id}`);
      api.toast("Paiement supprimé.", "ok");
      if (modifie === p.id) { modifie = null; remplir(); }
      await recharger();
    } catch (err) {
      api.toast(err.message, "erreur");
    }
  });

  remplir();
  await recharger();
}

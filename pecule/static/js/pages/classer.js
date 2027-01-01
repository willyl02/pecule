// À classer : une opération à la fois, ses propositions, et la suivante arrive toute seule. Au clavier : 1, 2, 3, S pour
// passer, Z pour revenir en arrière ; au doigt : glisser à droite prend la première proposition, à gauche passe.
import * as api from "../api.js";
import { dateCourte, echapper, euros } from "../format.js";
import { icone } from "../icones.js";

const GLISSE = 90;   // pixels
let ecoute = null;   // les touches de la page affichée : coupées dès qu'elle est redessinée ou quittée

export async function afficher(conteneur, parametres) {
  const categories = await api.get("/api/categories");
  const passees = new Set();
  ecoute?.abort();
  const page = ecoute = new AbortController();
  addEventListener("hashchange", () => page.abort(), { once: true });
  let depart = 0, donnees, op, derniere = null, occupe = false;

  const nom = (x) => `${echapper(x.categorie)}${x.sous_categorie ? ` <small>/ ${echapper(x.sous_categorie)}</small>` : ""}`;
  const charger = async () => {
    donnees = await api.get(`/api/a-classer?limite=${40 + passees.size}`);
    depart = Math.max(depart, donnees.total);
    op = donnees.lignes.find((l) => !passees.has(l.id)) || null;
    peindre();
  };

  const choixCategorie = () => {
    const groupes = [[op.type, op.type === "Dépense" ? "Dépenses" : "Revenus"], ["Revenu / Dépense", "Revenus et dépenses"],
      op.type === "Dépense" ? ["Revenu", "Revenus"] : ["Dépense", "Dépenses"]];
    return `<select name="categorie" required aria-label="Catégorie"><option value="">Catégorie…</option>${groupes.map(([type, titre]) =>
      `<optgroup label="${titre}">${categories.filter((c) => c.type === type).map((c) => `<option>${echapper(c.nom)}</option>`).join("")}</optgroup>`).join("")}</select>`;
  };

  const fiche = () => `<article class="card cs-fiche" id="cs-fiche">
      <div class="cs-quoi"><b>${echapper(op.libelle)}</b><span class="montant${op.type === "Revenu" ? " revenu" : ""}">${
  euros(op.type === "Dépense" ? -op.montant : op.montant, { signe: true })}</span></div>
      <small>${dateCourte(op.date)} · ${echapper(op.compte)}${op.commentaire ? ` · ${echapper(op.commentaire)}` : ""}</small></article>
    <div class="cs-choix">${op.propositions.map((x, i) => `<button type="button" class="cs-proposition" data-choix="${i}">
      <kbd>${i + 1}</kbd><span><b>${nom(x)}</b><small>${echapper(x.raison)}</small></span>${icone("check")}</button>`).join("")}</div>
    <label class="check cs-retenir"><input type="checkbox" id="cs-retenir"> Retenir pour « ${echapper(op.mot_cle)} »${op.semblables
  ? ` : ${op.semblables > 1 ? `les ${op.semblables} autres` : "l'autre"} et les prochaines` : " : les prochaines se classeront seules"}</label>
    <form class="cs-autre" id="cs-autre">${choixCategorie()}<select name="sous_categorie" aria-label="Sous-catégorie" disabled><option value="">Sous-catégorie…</option></select>
      <button class="btn" type="submit" disabled>Classer</button></form>
    <div class="cs-gestes"><button class="btn" type="button" data-passer>Passer ${icone("right")}</button></div>`;

  const peindre = () => {
    const faits = depart - donnees.total;
    conteneur.innerHTML = `<div class="head"><div><h1>À classer</h1>
        <div class="head-sub" aria-live="polite">${donnees.total ? `${donnees.total} opération${donnees.total > 1 ? "s" : ""} à classer` : "Tout est classé."}</div></div></div>
      <div class="cs-page">
        ${depart ? `<div class="cs-avance" role="progressbar" aria-valuemin="0" aria-valuemax="${depart}" aria-valuenow="${faits}"
          aria-label="Opérations classées"><i style="width:${Math.round((faits / depart) * 100)}%"></i></div>` : ""}
        ${op ? fiche() : donnees.total ? `<div class="card cs-fin"><p>Tu as passé les ${donnees.total} opérations qui restent.</p>
          <button class="btn btn-primary" type="button" data-revoir>Les revoir</button></div>`
    : `<div class="card cs-fin">${icone("check")}<p>Rien à classer. Tes totaux sont complets.</p><a class="btn" href="#/journal">Ouvrir le Journal</a></div>`}
        ${derniere ? `<button class="btn btn-ghost cs-annuler" type="button" data-annuler>Annuler : ${echapper(derniere.texte)}</button>` : ""}
      </div>`;
    brancher();
  };

  const classer = async (choix) => {
    if (occupe || !op) return;
    occupe = true;
    try {
      const retenir = conteneur.querySelector("#cs-retenir").checked;
      const r = await api.post(`/api/a-classer/${op.id}`, { categorie: choix.categorie, sous_categorie: choix.sous_categorie || "", retenir });
      derniere = { ids: r.ids, regle_id: r.regle_id, texte: `« ${op.libelle} » dans ${choix.categorie}${r.ids.length > 1 ? `, avec ${r.ids.length - 1} autre${r.ids.length > 2 ? "s" : ""}` : ""}` };
      await charger();
      parametres.app.rafraichirMoi().catch(() => { /* le nombre du menu attendra */ });
    } catch (err) { api.toast(err.message, "erreur"); } finally { occupe = false; }
  };
  const passer = () => { if (op) { passees.add(op.id); op = donnees.lignes.find((l) => !passees.has(l.id)) || null; if (op) peindre(); else charger(); } };
  const annuler = async () => {
    if (occupe || !derniere) return;
    occupe = true;
    try {
      await api.post("/api/a-classer/annuler", { ids: derniere.ids, regle_id: derniere.regle_id });
      derniere.ids.forEach((id) => passees.delete(id));
      derniere = null;
      await charger();
      parametres.app.rafraichirMoi().catch(() => { /* le nombre du menu attendra */ });
    } catch (err) { api.toast(err.message, "erreur"); } finally { occupe = false; }
  };

  const brancher = () => {
    conteneur.querySelectorAll("[data-choix]").forEach((b) => b.addEventListener("click", () => classer(op.propositions[Number(b.dataset.choix)])));
    conteneur.querySelector("[data-passer]")?.addEventListener("click", passer);
    conteneur.querySelector("[data-annuler]")?.addEventListener("click", annuler);
    conteneur.querySelector("[data-revoir]")?.addEventListener("click", () => { passees.clear(); charger(); });
    const autre = conteneur.querySelector("#cs-autre");
    autre?.categorie.addEventListener("change", () => {
      const sous = categories.find((c) => c.nom === autre.categorie.value)?.sous_categories || [];
      autre.sous_categorie.innerHTML = `<option value="">${sous.length ? "Sous-catégorie…" : "—"}</option>${sous.map((s) => `<option>${echapper(s.nom)}</option>`).join("")}`;
      autre.sous_categorie.disabled = !sous.length;
      autre.querySelector("button").disabled = !autre.categorie.value;
    });
    autre?.addEventListener("submit", (e) => { e.preventDefault(); classer({ categorie: autre.categorie.value, sous_categorie: autre.sous_categorie.value }); });
    const carte = conteneur.querySelector("#cs-fiche");
    let x0 = null;
    carte?.addEventListener("pointerdown", (e) => { if (e.pointerType !== "mouse") { x0 = e.clientX; carte.setPointerCapture(e.pointerId); } });
    carte?.addEventListener("pointermove", (e) => { if (x0 !== null) carte.style.transform = `translateX(${e.clientX - x0}px)`; });
    for (const fin of ["pointerup", "pointercancel"]) {
      carte?.addEventListener(fin, (e) => {
        if (x0 === null) return;
        const dx = fin === "pointerup" ? e.clientX - x0 : 0;
        x0 = null;
        carte.style.transform = "";
        if (dx > GLISSE && op.propositions.length) classer(op.propositions[0]); else if (dx < -GLISSE) passer();
      });
    }
  };

  document.addEventListener("keydown", (e) => {
    const ecrit = ["INPUT", "SELECT", "TEXTAREA"].includes(e.target.tagName) && e.target.type !== "checkbox";
    if (e.defaultPrevented || ecrit || e.ctrlKey || e.metaKey || e.altKey || document.querySelector("dialog[open], .palette:not([hidden])")) return;
    const touche = e.key.toLowerCase();
    if (["1", "2", "3"].includes(touche) && op?.propositions[Number(touche) - 1]) classer(op.propositions[Number(touche) - 1]);
    else if (touche === "s" || e.key === "ArrowRight") passer();
    else if (touche === "z") annuler();
  }, { signal: page.signal });

  await charger();
}

// Les virements de compte à compte ou avec un livret : le formulaire, la liste et ses boutons, pour les pages Comptes,
// Compte, Livret et À vérifier. Un virement noté attend sa ligne au relevé : rien n'est écrit au journal d'avance.
import * as api from "./api.js";
import { dateCourte, echapper, euros, versCentimes } from "./format.js";
import { icone } from "./icones.js";

const echec = (err) => api.toast(err.message, "erreur");
const aujourdhui = () => {
  const d = new Date();
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
};
const STATUTS = {
  "attendu": ["clock", "cr-neutre", "Attendu au relevé"],
  "à moitié": ["clock", "cr-neutre", "Vu sur un relevé, attendu sur l'autre"],
  "pas retrouvé": ["warning", "cr-alerte", "Pas retrouvé au relevé"],
  "à la banque": ["bank", "cr-ok", "Vu à la banque"],
  "retrouvé": ["check", "cr-ok", "Retrouvé"],
};
const SENS = { depart: "Sortie de", arrivee: "Arrivée sur" };

function cote(v, c) {
  const o = c.operation;
  if (o) {
    return `<p class="vi-cote">${icone("check")}<span>${SENS[c.cote]} ${echapper(c.compte)} : <b>${echapper(o.libelle)}</b>, le ${dateCourte(o.date)}${o.banque ? ", lu à la banque" : ""}</span>
      <button type="button" class="btn btn-ghost ma-petit" data-vi="detacher" data-cote="${c.cote}" title="Ce n'est pas la bonne ligne">Pas celle-ci</button></p>`;
  }
  const annonce = c.banque ? `<p class="vi-cote" data-banque="${c.cote}">${icone("bank")}<span>${SENS[c.cote]} ${echapper(c.compte)}, lu à la banque :
      <b>${echapper(c.banque.libelle)}</b>, le ${dateCourte(c.banque.date)}${c.banque.passee ? "" : " (annoncé)"}.</span></p>` : "";
  return annonce + c.propositions.map((p) => `<p class="vi-cote vi-doute">${icone("help")}<span>${SENS[c.cote]} ${echapper(c.compte)}, même montant :
      <b>${echapper(p.libelle)}</b>, le ${dateCourte(p.date)}</span>
      <button type="button" class="btn ma-petit" data-vi="relier" data-cote="${c.cote}" data-operation="${p.id}">C'est celle-ci</button>
      <button type="button" class="btn btn-ghost ma-petit" data-vi="ecarter" data-operation="${p.id}" title="Ne plus proposer cette ligne pour ce virement">Pas celle-ci</button></p>`).join("");
}

function ligne(v) {
  const [ico, classe, texte] = STATUTS[v.statut];
  return `<li class="vi-ligne" data-virement="${v.id}">
    <div class="vi-tete"><span class="lv-date">${dateCourte(v.date)}</span>
      <span class="vi-trajet"><b>${echapper(v.de)}</b>${icone("right")}<b>${echapper(v.vers)}</b>${v.note ? `<small>${echapper(v.note)}</small>` : ""}</span>
      <b class="montant">${euros(v.montant)}</b>
      <span class="cr-statut ${classe}" data-statut="${v.statut}">${icone(ico)}${texte}</span>
      <button type="button" class="btn btn-ghost btn-icone btn-danger" data-vi="supprimer" title="Supprimer ce virement">${icone("trash", "Supprimer")}</button></div>
    ${v.cotes.map((c) => cote(v, c)).join("")}</li>`;
}

/** Ceux qui attendent, puis les retrouvés repliés. */
export function liste(virements) {
  const attente = virements.filter((v) => v.statut !== "retrouvé");
  const faits = virements.filter((v) => v.statut === "retrouvé");
  return `${attente.length ? `<ul class="vi-liste">${attente.map(ligne).join("")}</ul>`
    : `<p class="an-note vi-vide">${icone("info")}<span>Aucun virement en attente.</span></p>`}
    ${faits.length ? `<details class="vi-faits"><summary>${faits.length} virement${faits.length > 1 ? "s" : ""} retrouvé${faits.length > 1 ? "s" : ""}</summary>
      <ul class="vi-liste">${faits.map(ligne).join("")}</ul></details>` : ""}`;
}

/** Les boutons de la liste ; `redessiner` relit la page après chaque geste. */
export function brancher(zone, redessiner) {
  zone.addEventListener("click", async (ev) => {
    const b = ev.target.closest("[data-vi]");
    if (!b) return;
    const url = `/api/virements/${b.closest("[data-virement]").dataset.virement}`;
    if (b.dataset.vi === "supprimer" && !confirm("Supprimer ce virement ? Les lignes du journal ne changent pas.")) return;
    try {
      if (b.dataset.vi === "supprimer") await api.del(url);
      if (b.dataset.vi === "detacher") await api.del(`${url}/operation/${b.dataset.cote}`);
      if (b.dataset.vi === "relier") await api.post(`${url}/operation`, { cote: b.dataset.cote, operation_id: Number(b.dataset.operation) });
      if (b.dataset.vi === "ecarter") {
        const ecart = `${url}/ecarts/${b.dataset.operation}`;
        await api.put(ecart);
        api.toast("Ligne écartée : le virement attend toujours la bonne.", "info", { texte: "Annuler", faire: async () => {
          try { await api.del(ecart); await redessiner(); } catch (err) { echec(err); }
        } });
      }
      await redessiner();
    } catch (err) { echec(err); }
  });
}

/** Ouvre le formulaire dans une fenêtre ; `de` ou `vers` déjà choisis (« compte:3 »). */
export async function ouvrir(redessiner, { de = "", vers = "" } = {}) {
  let bouts;
  try { ({ bouts } = await api.get("/api/mes-comptes")); } catch (err) { echec(err); return; }
  const options = (choisi) => ["compte", "livret"].map((genre) => {
    const siens = bouts.filter((b) => b.genre === genre);
    return siens.length ? `<optgroup label="${genre === "compte" ? "Comptes" : "Livrets d'épargne"}">${siens.map((b) =>
      `<option value="${b.ref}"${b.ref === choisi ? " selected" : ""}>${echapper(b.nom)}</option>`).join("")}</optgroup>` : "";
  }).join("");
  const dialogue = document.createElement("dialog");
  dialogue.className = "ma-dialogue";
  dialogue.id = "vi-dialogue";
  dialogue.innerHTML = `<form class="ma-form" id="vi-form"><h2>Nouveau virement</h2>
    <div class="ma-champs">
      <label class="field"><span>De</span><select name="de" required><option value="">Choisir…</option>${options(de)}</select></label>
      <label class="field"><span>Vers</span><select name="vers" required><option value="">Choisir…</option>${options(vers)}</select></label>
      <label class="field"><span>Montant (€)</span><input type="text" name="montant" inputmode="decimal" autocomplete="off" required placeholder="ex. 200"></label>
      <label class="field"><span>Date</span><input type="date" name="date" required value="${aujourdhui()}"></label>
    </div>
    <label class="field"><span>Note (facultatif)</span><input type="text" name="note" maxlength="120" autocomplete="off"></label>
    <p class="cr-aide">Rubaro ne fait pas le virement : fais-le aussi chez ta banque. Il le guette à la banque, si elle est reliée, et
      dans tes prochains relevés, puis le classe tout seul. Les soldes changent quand la ligne arrive.</p>
    <p class="ma-erreur" role="alert"></p>
    <div class="inline-actions"><button class="btn btn-primary" type="submit">Noter ce virement</button>
      <button class="btn btn-ghost" type="button" data-fermer>Annuler</button></div></form>`;
  document.body.append(dialogue);
  dialogue.addEventListener("close", () => dialogue.remove());
  dialogue.querySelector("[data-fermer]").addEventListener("click", () => dialogue.close());
  const f = dialogue.querySelector("form");
  f.addEventListener("submit", async (ev) => {
    ev.preventDefault();
    const erreur = f.querySelector(".ma-erreur");
    const montant = versCentimes(f.elements.montant.value);
    if (!Number.isInteger(montant) || montant <= 0) { erreur.textContent = "Montant illisible : écris par exemple 200."; return; }
    if (f.elements.de.value === f.elements.vers.value) { erreur.textContent = "Le départ et l'arrivée sont le même compte."; return; }
    const bouton = f.querySelector("[type=submit]");
    bouton.disabled = true;
    try {
      await api.post("/api/virements", { de: f.elements.de.value, vers: f.elements.vers.value, montant,
        date: f.elements.date.value, note: f.elements.note.value });
      dialogue.close();
      api.toast("Virement noté : il sera guetté à ta banque, si elle est reliée, et dans tes prochains relevés.");
      await redessiner();
    } catch (err) { erreur.textContent = err.message; bouton.disabled = false; }
  });
  dialogue.showModal();
}

// Le solde et les mouvements d'un livret tels que la banque les donne : saisir un solde avec sa date, importer les CSV des
// livrets. Pour les pages Épargne et Livret (docs/reference/epargne.md).
import * as api from "./api.js";
import { dateCourte, echapper, euros, versCentimes } from "./format.js";
import { icone } from "./icones.js";

const echec = (err) => api.toast(err.message, "erreur");
const aujourdhui = () => {
  const d = new Date();
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
};

function fenetre(id, contenu) {
  const dialogue = document.createElement("dialog");
  dialogue.className = "ma-dialogue";
  dialogue.id = id;
  dialogue.innerHTML = contenu;
  document.body.append(dialogue);
  dialogue.addEventListener("close", () => dialogue.remove());
  dialogue.addEventListener("click", (ev) => { if (ev.target.closest("[data-action=fermer]")) dialogue.close(); });
  dialogue.showModal();
  return dialogue;
}

/** Le solde affiché par la banque, et le jour où il l'était ; les soldes déjà saisis dessous. */
export function saisirSolde(livret, apres) {
  const saisis = livret.soldes_vus.map((s) => `<li>${dateCourte(s.date)} : <span class="montant">${euros(s.solde)}</span>
      <button type="button" class="btn btn-ghost btn-icone btn-danger" data-action="retirer-solde" data-date="${s.date}" title="Retirer ce solde">${icone("trash", "Retirer")}</button></li>`).join("");
  const d = fenetre("ep-dialogue", `<form class="ma-form" id="ep-solde-date"><h2>Solde à la banque : ${echapper(livret.nom || livret.titulaire)}</h2>
    <div class="ma-champs">
      <label class="field"><span>Solde affiché (€)</span><input type="text" name="solde" inputmode="decimal" autocomplete="off" required placeholder="ex. 1 234,56"></label>
      <label class="field"><span>À la date du</span><input type="date" name="date" value="${aujourdhui()}" max="${aujourdhui()}" required></label>
    </div>
    <p class="cr-aide">Ce solde fait foi : Pécule repart de lui et y ajoute les mouvements suivants. Saisi début janvier, il donne aussi
      le solde au 31 décembre, intérêts compris.</p>
    ${saisis ? `<div><b>Déjà saisis</b><ul class="ep-soldes-dates">${saisis}</ul></div>` : ""}
    ${livret.releve_jusqu_au ? `<p class="cr-aide">Relevés de la banque importés jusqu'au ${dateCourte(livret.releve_jusqu_au)}.
      <button type="button" class="btn btn-ghost ma-petit" data-action="oublier">Retirer ces relevés</button></p>` : ""}
    <p class="ma-erreur" role="alert"></p>
    <div class="inline-actions"><button class="btn btn-primary" type="submit">Enregistrer</button>
      <button class="btn btn-ghost" type="button" data-action="fermer">Annuler</button></div></form>`);
  const f = d.querySelector("form");
  const erreur = d.querySelector(".ma-erreur");
  const envoyer = async (date, solde) => {
    try {
      await api.put(`/api/livrets/${livret.id}/solde-a-date`, { date, solde });
      d.close();
      api.toast(solde === null ? "Solde retiré." : `Solde du ${dateCourte(date)} enregistré.`, "ok");
      apres();
    } catch (err) { erreur.textContent = err.message; }
  };
  f.addEventListener("submit", (ev) => {
    ev.preventDefault();
    const solde = versCentimes(f.elements.solde.value);
    if (solde === null || Number.isNaN(solde)) { erreur.textContent = "Montant illisible : écris par exemple 1 234,56."; return; }
    envoyer(f.elements.date.value, solde);
  });
  f.addEventListener("click", async (ev) => {
    const retirer = ev.target.closest("[data-action=retirer-solde]");
    if (retirer) envoyer(retirer.dataset.date, null);
    if (ev.target.closest("[data-action=oublier]")
      && confirm("Retirer les relevés importés de ce livret ? Ses mouvements reviendront du journal ; les soldes saisis restent.")) {
      try { await api.del(`/api/livrets/${livret.id}/releves`); d.close(); api.toast("Relevés retirés.", "ok"); apres(); } catch (err) { erreur.textContent = err.message; }
    }
  });
  f.elements.solde.focus();
}

function fichier(x, i, livrets) {
  if (x.erreur) return `<li class="ep-releve erreur"><b>${echapper(x.nom)}</b><p class="im-erreur">${icone("warning")}${echapper(x.erreur)}</p></li>`;
  const options = livrets.map((l) => `<option value="${l.id}"${l.id === x.livret_id ? " selected" : ""}>${echapper([l.nom, l.titulaire, l.type].filter(Boolean).join(" · "))}</option>`).join("");
  const contenu = x.mouvements
    ? `${x.mouvements} mouvement${x.mouvements > 1 ? "s" : ""} : <span class="montant">+${euros(x.entrees)}</span>, <span class="montant">−${euros(x.sorties)}</span>`
    : "aucun mouvement sur la période";
  return `<li class="ep-releve" data-fichier="${i}"><div><b>Livret n° ${echapper(x.numero)}</b>
      <small>du ${dateCourte(x.debut)} au ${dateCourte(x.fin)} · ${contenu}</small></div>
    ${x.lignes.length ? `<details><summary>Derniers mouvements</summary><ul class="ep-releve-lignes">${x.lignes.map((l) => `<li><span>${dateCourte(l.date)}</span>
      <span>${echapper(l.libelle)}</span><span class="montant">${euros(l.montant, { signe: true })}</span></li>`).join("")}</ul></details>` : ""}
    <div class="ma-champs ep-releve-champs">
      <label class="field"><span>C'est le livret</span><select name="livret"><option value="">Choisir…</option>${options}</select></label>
      <label class="field"><span>Solde affiché (facultatif)</span><input type="text" name="solde" inputmode="decimal" autocomplete="off" placeholder="ex. 1 234,56"></label>
      <label class="field"><span>À la date du</span><input type="date" name="date" value="${aujourdhui()}" max="${aujourdhui()}"></label>
    </div></li>`;
}

/** Fait lire les CSV choisis, montre à quel livret va chacun (retenu la fois suivante), puis importe. */
export async function importerReleves(fichiers, livrets, apres) {
  if (!fichiers.length) return;
  let lu;
  try { lu = await api.faireLire("/api/livrets/releves/apercu", fichiers); } catch (err) { echec(err); return; }
  const lisibles = lu.fichiers.some((x) => !x.erreur);
  const d = fenetre("ep-releves", `<form class="ma-form"><h2>Relevés de tes livrets</h2>
    <p class="cr-aide">Dis à quel livret va chaque fichier : Pécule s'en souviendra grâce au numéro. Le fichier de la banque ne donne pas le
      solde : recopie celui qu'elle affiche, et tout tombera juste.</p>
    <ul class="ep-releves-liste">${lu.fichiers.map((x, i) => fichier(x, i, livrets)).join("")}</ul>
    <p class="ma-erreur" role="alert"></p>
    <div class="inline-actions"><button class="btn btn-primary" type="submit"${lisibles ? "" : " disabled"}>Importer</button>
      <button class="btn btn-ghost" type="button" data-action="fermer">Annuler</button></div></form>`);
  const f = d.querySelector("form");
  const erreur = d.querySelector(".ma-erreur");
  f.addEventListener("input", () => { erreur.textContent = ""; });
  f.addEventListener("submit", async (ev) => {
    ev.preventDefault();
    const choix = [];
    for (let i = 0; i < lu.fichiers.length; i++) {
      const li = f.querySelector(`[data-fichier="${i}"]`);
      if (!li) { choix.push({ livret_id: null }); continue; }
      const livret = li.querySelector("[name=livret]");
      const solde = versCentimes(li.querySelector("[name=solde]").value);
      if (Number.isNaN(solde)) { erreur.textContent = "Solde illisible : écris par exemple 1 234,56."; li.querySelector("[name=solde]").focus(); return; }
      if (!livret.value && solde !== null) { erreur.textContent = "Choisis le livret de ce solde."; livret.focus(); return; }
      choix.push({ livret_id: livret.value ? Number(livret.value) : null, solde, date: li.querySelector("[name=date]").value || null });
    }
    const bouton = f.querySelector("[type=submit]");
    bouton.disabled = true;
    try {
      const r = await api.post(`/api/livrets/releves/${encodeURIComponent(lu.id)}`, { choix });
      const n = r.reduce((s, x) => s + x.nouvelles, 0);
      d.close();
      api.toast(`${r.length} relevé${r.length > 1 ? "s" : ""} importé${r.length > 1 ? "s" : ""} : ${n ? `${n} mouvement${n > 1 ? "s" : ""} en plus` : "rien de nouveau"}.`, "ok");
      apres();
    } catch (err) { erreur.textContent = err.message; bouton.disabled = false; }
  });
}

/** Le bouton de choix des fichiers ; à brancher avec `brancherImport`. */
export const boutonImport = (classe = "btn btn-primary") => `<label class="${classe} ep-importer">${icone("upload")}Importer les relevés de la banque
  <input type="file" multiple accept=".csv,.tsv,.txt,.ofx,.qfx,.qif,.xml,.xlsx,text/csv"></label>`;

export function brancherImport(zone, livrets, apres) {
  const choix = zone.querySelector(".ep-importer input");
  choix?.addEventListener("change", () => { importerReleves(choix.files, livrets, apres); choix.value = ""; });
}

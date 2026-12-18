// La carte « Projets d'épargne » d'Épargne (lot 10), aussi copiable sur le Tableau de bord : chaque projet, ce qui
// est mis de côté, ce qu'il reste, combien mettre de côté par mois pour tenir l'échéance et, rattaché à un livret,
// quand il sera atteint au rythme du livret. La saisie marche aussi depuis la copie.
import * as api from "../api.js";
import { MOIS, echapper, euros, pourChamp, versCentimes } from "../format.js";
import { icone } from "../icones.js";
import { enregistrer } from "./index.js";

const lire = (texte) => `<details class="tb-lire"><summary>${icone("info")}Comment lire</summary>${texte}</details>`;

/** « 2028-06 » → « juin 2028 ». */
export const nomMois = (m) => (m ? `${MOIS[Number(m.slice(5, 7)) - 1]} ${m.slice(0, 4)}` : "");

const STATUTS = {
  atteint: ["pj-atteint", "check", "Atteint"],
  "dans les temps": ["pj-ok", "check", "Dans les temps"],
  "en retard": ["pj-retard", "warning", "En retard"],
  passé: ["pj-retard", "warning", "Échéance passée"],
};

function statut(p) {
  const s = STATUTS[p.statut];
  return s ? `<span class="pj-statut ${s[0]}">${icone(s[1])}${s[2]}</span>` : "";
}

function details(p) {
  const lignes = [];
  if (p.reste > 0 && p.mensuel !== null) {
    lignes.push(`<b class="montant">${euros(p.mensuel)}</b> par mois ${p.mois_restants > 0 ? `pendant ${p.mois_restants} mois` : "ce mois-ci"}
      pour ${nomMois(p.echeance)}`);
  }
  if (p.livret !== null && p.reste > 0) {
    lignes.push(p.atteint_le
      ? `au rythme du livret (<span class="montant">${euros(p.rythme)}</span> par mois) : atteint vers <b>${nomMois(p.atteint_le)}</b>`
      : "rien n'arrive sur le livret en ce moment : pas de date en vue");
  }
  if (p.reste > 0 && p.statut === "passé") lignes.push(`il manquait <span class="montant">${euros(p.reste)}</span> en ${nomMois(p.echeance)}`);
  return lignes.map((l) => `<li>${l}</li>`).join("");
}

function projet(p, i) {
  const pourcent = Math.round(p.progression * 100);
  const source = p.livret ? `sur ${echapper(p.livret)}` : "mis de côté à la main";
  return `<li class="pj-projet" data-id="${p.id}">
    <div class="pj-tete"><h3>${echapper(p.nom)}</h3>${statut(p)}
      <span class="pj-actions">${i ? `<button type="button" class="btn btn-ghost btn-icone" data-action="monter" data-id="${p.id}"
        title="Passer avant le précédent">${icone("up", "Passer avant le précédent")}</button>` : ""}
        <button type="button" class="btn btn-ghost btn-icone" data-action="modifier" data-id="${p.id}" title="Modifier">${icone("pencil", "Modifier")}</button>
        <button type="button" class="btn btn-ghost btn-icone btn-danger" data-action="supprimer" data-id="${p.id}" title="Supprimer">${icone("trash", "Supprimer")}</button></span></div>
    <div class="pj-barre" role="progressbar" aria-valuemin="0" aria-valuemax="100" aria-valuenow="${pourcent}"
      aria-label="${echapper(p.nom)} : ${pourcent} %"><span style="width:${pourcent}%"></span></div>
    <p class="pj-chiffres"><span><b class="montant">${euros(p.mis_de_cote)}</b> sur <span class="montant">${euros(p.cible)}</span>
      (${pourcent} %) ${source}</span>${p.reste > 0 ? `<span>reste <b class="montant">${euros(p.reste)}</b>${p.echeance ? ` pour ${nomMois(p.echeance)}` : ""}</span>` : ""}</p>
    ${p.reste > 0 ? `<ul class="pj-details">${details(p)}</ul>` : ""}
  </li>`;
}

function carteProjets(d) {
  const t = d.totaux;
  const tuile = (titre, valeur, note) => `<div class="tb-tuile"><span class="tb-titre">${titre}</span>
    <b class="tb-valeur"><span class="montant">${valeur}</span></b>${note ? `<small>${note}</small>` : ""}</div>`;
  const tuiles = d.projets.length ? `<div class="tb-tuiles" id="pj-tuiles">
      ${tuile("À réunir", euros(t.cible), `${d.projets.length} projet${d.projets.length > 1 ? "s" : ""}`)}
      ${tuile("Déjà de côté", euros(t.mis_de_cote), t.cible ? `${Math.round((100 * t.mis_de_cote) / t.cible)} %` : "")}
      ${tuile("Reste", euros(t.reste))}
      ${tuile("À mettre de côté par mois", euros(t.mensuel), "pour tenir les échéances")}</div>` : "";
  return `${lire(`<p>Un projet, c'est un montant à réunir et, si tu veux, une échéance (un mois). Pécule dit combien
      mettre de côté chaque mois pour y arriver à temps, arrondi à l'euro au-dessus.</p>
      <p>Rattaché à un <b>livret</b>, un projet prend sa part du solde du livret aujourd'hui ; plusieurs projets sur
      un même livret se servent dans leur ordre (la flèche fait passer un projet avant le précédent). Pécule estime alors
      quand il sera atteint au rythme du livret (ce qui y arrive par mois, d'habitude), sans compter les intérêts :
      <b>dans les temps</b> si c'est avant l'échéance, <b>en retard</b> sinon. Sans livret, ce qui est mis de côté se
      saisit à la main.</p>
      <p>Pour voir l'effet d'un versement sur ton compte, ajoute-le dans <a href="#/prevision">la Prévision</a>, rubrique
      « Et si… ».</p>`)}
    ${tuiles}
    ${d.projets.length ? `<ol class="pj-liste" id="pj-liste">${d.projets.map(projet).join("")}</ol>`
    : '<p class="tb-vide" id="pj-liste">Aucun projet : une voiture, des vacances, des travaux… ajoute ce que tu veux réunir.</p>'}
    <div class="inline-actions"><button type="button" class="btn" id="pj-ajouter">${icone("plus")}Ajouter un projet</button></div>
    <dialog class="ma-dialogue" id="pj-dialogue"></dialog>`;
}

function formulaire(d, p = null) {
  const livrets = d.livrets.map((l) => `<option value="${l.id}"${p?.livret_id === l.id ? " selected" : ""}>${echapper(l.nom)}</option>`).join("");
  return `<form class="ma-form" id="pj-form"${p ? ` data-id="${p.id}"` : ""}><h2>${p ? `Modifier « ${echapper(p.nom)} »` : "Ajouter un projet"}</h2>
    <div class="ma-champs">
      <label class="field"><span>Nom</span><input type="text" name="nom" required maxlength="60" autocomplete="off"
        value="${echapper(p?.nom || "")}" placeholder="ex. Voiture, Vacances"></label>
      <label class="field"><span>Montant à réunir (€)</span><input type="text" name="cible" inputmode="decimal" required autocomplete="off"
        value="${p ? pourChamp(p.cible) : ""}" placeholder="ex. 8 000"></label>
      <label class="field"><span>Échéance, facultative</span><input type="month" name="echeance" value="${p?.echeance || ""}"></label>
      <label class="field"><span>Livret</span><select name="livret">
        <option value="">Aucun : je saisis ce qui est de côté</option>${livrets}</select></label>
      <label class="field" data-mis><span>Déjà mis de côté (€)</span><input type="text" name="mis" inputmode="decimal" autocomplete="off"
        value="${p ? pourChamp(p.saisi) : ""}" placeholder="0"></label>
    </div>
    <p class="ma-erreur" role="alert"></p>
    <div class="inline-actions"><button class="btn btn-primary" type="submit">Enregistrer</button>
      <button class="btn btn-ghost" type="button" data-action="fermer">Annuler</button></div></form>`;
}

async function envoyer(f) {
  const cible = versCentimes(f.elements.cible.value);
  if (cible === null || Number.isNaN(cible)) throw new Error("Montant illisible : écris par exemple 8 000.");
  const livret = f.elements.livret.value ? Number(f.elements.livret.value) : null;
  const mis = livret === null ? versCentimes(f.elements.mis.value) : 0;
  if (Number.isNaN(mis)) throw new Error("Montant mis de côté illisible : écris par exemple 1 500.");
  const corps = { nom: f.elements.nom.value, cible, echeance: f.elements.echeance.value || null, livret_id: livret,
    mis_de_cote: mis ?? 0 };
  if (f.dataset.id) await api.put(`/api/projets/${f.dataset.id}`, corps);
  else await api.post("/api/projets", corps);
}

function brancher(racine, d, recharger) {
  const dialogue = racine.querySelector("#pj-dialogue");
  const ouvrir = (p) => {
    dialogue.innerHTML = formulaire(d, p);
    const f = dialogue.querySelector("#pj-form");
    const montrer = () => { f.querySelector("[data-mis]").hidden = Boolean(f.elements.livret.value); };
    montrer();
    f.elements.livret.addEventListener("change", montrer);
    f.querySelector("[data-action=fermer]").addEventListener("click", () => dialogue.close());
    f.addEventListener("submit", async (ev) => {
      ev.preventDefault();
      try {
        await envoyer(f);
        dialogue.close();
        api.toast(p ? "Projet modifié." : "Projet ajouté.", "ok");
        recharger();
      } catch (err) { f.querySelector(".ma-erreur").textContent = err.message; }
    });
    dialogue.showModal();
    f.elements.nom.focus();
  };
  racine.addEventListener("click", async (ev) => {
    if (ev.target.closest("#pj-ajouter")) { ouvrir(null); return; }
    const b = ev.target.closest("[data-action][data-id]");
    const p = b && d.projets.find((x) => String(x.id) === b.dataset.id);
    if (!p) return;
    try {
      if (b.dataset.action === "modifier") { ouvrir(p); return; }
      if (b.dataset.action === "monter") await api.post(`/api/projets/${p.id}/monter`, {});
      if (b.dataset.action === "supprimer") {
        if (!confirm(`Supprimer le projet « ${p.nom} » ? L'argent mis de côté ne bouge pas.`)) return;
        await api.del(`/api/projets/${p.id}`);
        api.toast("Projet supprimé.", "ok");
      }
      recharger();
    } catch (err) { api.toast(err.message, "erreur"); }
  });
}

enregistrer({
  id: "projets", titre: "Projets d'épargne", page: "epargne", classe: "pj-carte",
  async afficher(corps, ctx) {
    const d = await ctx.charger("/api/projets");
    corps.innerHTML = carteProjets(d);
    brancher(corps, d, () => ctx.recharger());
  },
});

// La carte « Budgets du mois » : pour chaque catégorie à budget, ce qui est dépensé, ce qu'il reste et si le rythme
// tient. Les budgets se règlent ici aussi (ce sont ceux de la Prévision).
import * as api from "../api.js";
import { MOIS, dateCourte, echapper, euros, pourChamp, versCentimes } from "../format.js";
import { icone } from "../icones.js";
import { enregistrer } from "./index.js";

const lire = (texte) => `<details class="tb-lire"><summary>${icone("info")}Comment lire</summary>${texte}</details>`;
const nomMois = (m) => `${MOIS[Number(m.slice(5, 7)) - 1]} ${m.slice(0, 4)}`;
const decaler = (m, n) => {
  const t = Number(m.slice(0, 4)) * 12 + Number(m.slice(5, 7)) - 1 + n;
  return `${Math.floor(t / 12)}-${String((t % 12) + 1).padStart(2, "0")}`;
};

const ETATS = {
  depasse: ["bd-depasse", "warning", "Dépassé"],
  vite: ["bd-vite", "warning", "Ça part vite"],
  ok: ["bd-ok", "check", "Ça tient"],
};

function phrase(l, d) {
  if (l.etat === "sans") return `Pas de budget${l.moyenne ? ` · d'habitude <span class="montant">${euros(l.moyenne)}</span> par mois` : ""}`;
  if (l.etat === "attente") return "Rien de relevé pour l'instant";
  if (l.etat === "depasse") return `<b class="montant">${euros(-l.reste)}</b> de trop`;
  const reste = d.statut === "passe" ? "non dépensés" : "encore à dépenser";
  return `<b class="montant">${euros(l.reste)}</b> ${reste}${l.par_jour ? `, soit <span class="montant">${euros(l.par_jour)}</span> par jour` : ""}`;
}

function ligne(l, d) {
  const e = ETATS[l.etat];
  const part = l.budget ? Math.min(100, Math.round(l.part * 100)) : 0;
  const repere = d.statut === "en_cours" && d.releve > 0 && d.releve < 1 && l.budget
    ? `<i class="bd-repere" style="left:${Math.round(d.releve * 100)}%" title="Où en est le mois au dernier relevé"></i>` : "";
  return `<li class="bd-ligne ${e?.[0] || ""}" data-categorie="${echapper(l.categorie)}">
    <div class="bd-tete"><h3>${echapper(l.categorie)}</h3>
      ${e && d.statut !== "a_venir" ? `<span class="bd-etat">${icone(e[1])}${l.etat === "ok" && d.statut === "passe" ? "Tenu" : e[2]}</span>` : ""}
      <span class="bd-montants"><b class="montant">${euros(l.depense)}</b>${l.budget ? ` sur <span class="montant">${euros(l.budget)}</span>` : ""}</span>
      <button type="button" class="btn btn-ghost btn-icone" data-budget title="Régler ce budget">${icone("pencil", `Régler le budget ${echapper(l.categorie)}`)}</button></div>
    ${l.budget ? `<div class="bd-barre" role="progressbar" aria-valuemin="0" aria-valuemax="100" aria-valuenow="${part}"
      aria-label="${echapper(l.categorie)} : ${Math.round(l.part * 100)} % du budget"><span style="width:${part}%"></span>${repere}</div>` : ""}
    <p class="bd-phrase">${phrase(l, d)}</p></li>`;
}

function entete(d) {
  const t = d.totaux;
  const jours = d.statut === "en_cours" ? `${d.jours_restants} jour${d.jours_restants > 1 ? "s" : ""} restant${d.jours_restants > 1 ? "s" : ""}` : "";
  const releve = d.statut === "en_cours" && d.au ? `au relevé du ${dateCourte(d.au)}` : "";
  return `<div class="bd-haut"><span class="tb-nav">
      <button type="button" class="tb-nav-btn" data-nav="-1" aria-label="Mois précédent">${icone("left")}</button>
      <span class="tb-nav-libelle" aria-live="polite">${nomMois(d.mois)}</span>
      <button type="button" class="tb-nav-btn" data-nav="1" aria-label="Mois suivant">${icone("right")}</button>
      ${d.statut === "en_cours" ? "" : '<button type="button" class="tb-nav-retour" data-nav="0">Aujourd\'hui</button>'}</span>
    ${t.budget ? `<p class="bd-total"><b class="montant">${euros(t.depense)}</b> sur <span class="montant">${euros(t.budget)}</span>,
      ${t.reste >= 0 ? `il reste <b class="montant">${euros(t.reste)}</b>` : `<b class="montant">${euros(-t.reste)}</b> de trop`}
      <small>${[jours, releve].filter(Boolean).join(" · ")}</small></p>` : ""}</div>`;
}

const AIDE = lire(`<p>Les budgets sont ceux de <a href="#/prevision">la Prévision</a> : le crayon change le même réglage, pour toute
    l'année (ou pour ce mois seulement s'il a sa propre saisie). Les dépenses sont celles du journal, en vision budget :
    un achat par carte compte à sa date d'achat.</p>
    <p>Le petit trait sur la barre dit où en est le mois au dernier relevé. <b>Ça part vite</b> : la part dépensée dépasse
    ce trait de plus de dix points. Le « par jour » répartit ce qui reste sur les jours pas encore relevés.</p>
    <p>Une catégorie sans budget montre sa moyenne des six derniers mois, pour t'aider à le fixer. Pour ajouter une
    catégorie ici, coche « budget variable » dans <a href="#/reglages/referentiels">Réglages → Listes</a>.</p>`);

enregistrer({
  id: "budgets-mois", titre: "Budgets du mois", page: "budget",
  async afficher(corps, ctx) {
    let d = await ctx.charger("/api/budgets-du-mois");
    const courant = d.statut === "en_cours" ? d.mois : null;
    const dessiner = () => {
      const avec = d.lignes.filter((l) => l.budget), sans = d.lignes.filter((l) => !l.budget);
      corps.innerHTML = `${entete(d)}
        ${d.statut === "en_cours" && !d.releve ? `<p class="tb-attention">${icone("info")}<span>${d.au
    ? `Le journal s'arrête au ${dateCourte(d.au)} : rien n'est encore compté pour ${nomMois(d.mois)}.` : "Le journal est vide."}
          <a href="#/importer">Importer le relevé</a>, ou regarde le mois précédent avec la flèche.</span></p>` : ""}
        ${avec.length ? `<ul class="bd-liste">${avec.map((l) => ligne(l, d)).join("")}</ul>`
    : `<p class="tb-vide">Aucun budget pour ${nomMois(d.mois)} : règle-les ici avec le crayon, ou dans <a href="#/prevision">la Prévision</a>.</p>`}
        ${sans.length ? `<details class="bd-sans"${avec.length ? "" : " open"}><summary>Sans budget (${sans.length})</summary>
          <ul class="bd-liste">${sans.map((l) => ligne(l, d)).join("")}</ul></details>` : ""}
        ${AIDE}`;
    };
    const charger = async (mois) => { d = await api.get(`/api/budgets-du-mois${mois ? `?mois=${mois}` : ""}`); dessiner(); };
    dessiner();
    const editer = (li) => {
      const l = d.lignes.find((x) => x.categorie === li.dataset.categorie);
      li.querySelector(".bd-phrase").innerHTML = `<span class="bd-saisie"><label>${l.saisie ? `Budget de ${nomMois(d.mois)}` : `Budget par mois, ${d.mois.slice(0, 4)}`} (€)
        <input type="text" inputmode="decimal" autocomplete="off" value="${l.budget ? pourChamp(l.budget) : ""}" placeholder="${l.moyenne ? pourChamp(l.moyenne) : "0"}"></label>
        <button type="button" class="btn btn-primary" data-garder>Enregistrer</button>
        <button type="button" class="btn btn-ghost" data-annuler>Annuler</button></span>`;
      const champ = li.querySelector(".bd-saisie input");
      champ.focus();
      champ.select();
      champ.addEventListener("keydown", (e) => {
        if (e.key === "Enter") li.querySelector("[data-garder]").click();
        if (e.key === "Escape") dessiner();
      });
    };
    corps.addEventListener("click", async (ev) => {
      const nav = ev.target.closest("[data-nav]"), li = ev.target.closest(".bd-ligne");
      try {
        if (nav) await charger(nav.dataset.nav === "0" ? courant : decaler(d.mois, Number(nav.dataset.nav)));
        else if (li && ev.target.closest("[data-budget]")) editer(li);
        else if (li && ev.target.closest("[data-annuler]")) dessiner();
        else if (li && ev.target.closest("[data-garder]")) {
          const valeur = versCentimes(li.querySelector(".bd-saisie input").value);
          if (Number.isNaN(valeur) || valeur < 0) throw new Error("Montant illisible : écris par exemple 450.");
          const l = d.lignes.find((x) => x.categorie === li.dataset.categorie);
          const [annee, mois] = d.mois.split("-").map(Number);
          const cible = { annee, poste: "budget", categorie: l.categorie, valeur };
          if (l.saisie) await api.put("/api/prevision/saisie", { ...cible, mois });
          else await api.put("/api/prevision/reglage", cible);
          api.toast(`Budget « ${l.categorie} » enregistré.`, "ok");
          await charger(d.mois);
        }
      } catch (err) { api.toast(err.message, "erreur"); }
    });
  },
});

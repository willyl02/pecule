// Charges récurrentes : le tableau (contrôle doublon compris), l'assistant des récurrences détectées dans le journal,
// et la synthèse de l'année (total, répartition par catégorie, les douze plus lourdes). docs/reference/recurrent.md.
import * as api from "../api.js";
import { dateCourte, echapper, euros } from "../format.js";
import { icone } from "../icones.js";
import { afficherTable } from "./recurrent-table.js";
import { contexte } from "../cartes/index.js";
import { afficherZone, outilsVue } from "../cartes/vue.js";
import "../cartes/charges.js";

const lire = (texte) => `<details class="tb-lire"><summary>${icone("info")}Comment lire</summary>${texte}</details>`;

// ------------------------------------------------------------------ synthèse
function synthese(s) {
  return `<section class="tb-tuiles rc-tuiles" aria-label="Synthèse">
      <div class="tb-tuile" data-indicateur="total_annuel"><span class="tb-titre">Charges de l'année</span>
        <b class="tb-valeur montant">${euros(s.total_annuel)}</b><small>échelonnés compris</small></div>
      <div class="tb-tuile" data-indicateur="total_mensuel"><span class="tb-titre">Par mois</span>
        <b class="tb-valeur montant">${euros(s.total_mensuel)}</b><small>le socle des charges fixes</small></div>
    </section>`;
}

// ------------------------------------------------------------------ crédits à suivre
const PAGES_CREDITS = { immobilier: "credits-immobilier", banque: "credits-banque", organisme: "credits-organismes" };

/** Les crédits qu'on ne verrait pas dans le tableau (aucune charge ne les paie) ou qui s'arrêtent. */
function creditsASuivre(liste) {
  if (!liste.length) return "";
  const etat = (c) => (c.etat === "soldé" ? ["cr-ok", "check", `Soldé le ${dateCourte(c.solde_le)}`]
    : c.etat === "dernier" ? ["cr-neutre", "clock", `Plus qu'un prélèvement : ${euros(c.dernier.montant)} le ${dateCourte(c.dernier.date)}, puis soldé`]
      : ["cr-neutre", "repeat", `${euros(c.mensualite)} par mois`]);
  const charges = (c) => (c.charges.length ? `Charge : ${c.charges.map((x) => `${echapper(x.libelle)}${x.en_pause ? " (en pause)" : ""}`).join(", ")}`
    : c.etat === "soldé" ? "Sans charge à son nom : il ne compte plus." : "Sans charge à son nom : Pécule le compte tout seul jusqu'à sa fin.");
  return `<section class="card tb-carte rc-credits" id="rc-credits"><h2>Crédits soldés, bientôt soldés ou sans charge</h2><ul>${liste.map((c) => {
    const [classe, ic, texte] = etat(c);
    return `<li data-credit="${c.id}" data-etat="${c.etat}"><a href="#/${PAGES_CREDITS[c.rubrique] || "credits"}?credit=${c.id}">${echapper(c.nom)}</a>
      <span class="cr-statut ${classe}">${icone(ic)}${echapper(texte)}</span><small>${charges(c)}</small></li>`;
  }).join("")}</ul></section>`;
}

// ------------------------------------------------------------------ récurrences détectées
function plan(pl) {
  const groupe = (g) => `<small>${echapper(g.libelle)} · ${g.nombre} fois · ${echapper(g.periodicite)}, le ${g.jour}</small>`;
  const valeur = (champ, v) => (champ === "montant" ? euros(v) : champ === "jour" ? `le ${v ?? "–"}` : echapper(v || "–"));
  const NOMS_CHAMPS = { montant: "montant", periodicite: "périodicité", jour: "jour" };
  // un groupe hors budget (règlement de carte, virement) n'est pas coché : ses achats sont déjà comptés un par un
  const case_ = (g) => `<input type="checkbox" data-libelle="${echapper(g.libelle)}" ${g.hors_budget ? "" : "checked"}>`;
  const horsBudget = (g) => (g.hors_budget
    ? ' <span class="tag rc-hors-budget" title="Ses lignes sont hors budget : les achats sont déjà comptés un par un">hors budget</span>' : "");
  const section = (titre, liste, rendu, aide = "") => (liste.length ? `<h3 class="tb-h3">${titre} <span class="tag">${liste.length}</span></h3>
    ${aide ? `<p class="rc-aide">${aide}</p>` : ""}<ul class="rc-plan-liste">${liste.map(rendu).join("")}</ul>` : "");
  const vide = !pl.a_mettre_a_jour.length && !pl.a_creer.length && !pl.a_jour.length;
  return `<h2>Récurrences détectées</h2>
    <p class="rc-aide">Les dépenses revenues au moins trois fois à intervalle régulier sur les douze derniers mois du journal,
      et celles qui reviennent chaque année ou tous les six mois, à peu près au même montant (deux fois suffisent).
      Une charge existante est reconnue d'abord par son libellé bancaire. Rien n'est écrit avant « Appliquer ».</p>
    ${section("À mettre à jour", pl.a_mettre_a_jour, (x) => `<li class="rc-maj"><label class="check">${case_(x.groupe)}<span>
        <b>${echapper(x.charge_libelle)}</b> ${Object.entries(x.changements).map(([c, [avant, apres]]) => `<span class="rc-changement">${
  NOMS_CHAMPS[c]} : ${valeur(c, avant)} → <b>${valeur(c, apres)}</b></span>`).join("")}${groupe(x.groupe)}</span></label></li>`)}
    ${section("À créer", pl.a_creer, (x) => `<li class="rc-cree"><label class="check">${case_(x.groupe)}<span>
        <b>${echapper(x.charge.libelle)}</b>${horsBudget(x.groupe)} <span class="rc-changement">${euros(x.charge.montant)}, ${echapper(x.charge.periodicite)}${
  x.charge.categorie ? `, ${echapper(x.charge.categorie)}` : ""}</span>${groupe(x.groupe)}</span></label></li>`)}
    ${section("Déjà à jour", pl.a_jour, (x) => `<li class="rc-ajour"><label class="check">${case_(x.groupe)}<span>
        <b>${echapper(x.charge_libelle)}</b>${groupe(x.groupe)}</span></label></li>`, "Cochées, leurs lignes du journal sont seulement marquées « récurrentes ».")}
    ${section("Laissées de côté", pl.laisses, (x) => `<li class="rc-laisse">${icone("info")}<span><b>${echapper(x.groupe.libelle)}</b>
        <small>${echapper(x.raison)}</small></span></li>`)}
    ${vide ? '<p class="tb-vide">Rien à proposer : aucune dépense ne revient assez régulièrement.</p>' : ""}
    <div class="inline-actions rc-plan-actions">
      ${vide ? "" : '<button class="btn btn-primary" type="button" id="rc-appliquer">Appliquer</button>'}
      <button class="btn" type="button" id="rc-fermer">Fermer</button>
    </div>`;
}

// ------------------------------------------------------------------ page
export async function afficher(conteneur, parametres) {
  const annee = parametres.annee;
  conteneur.innerHTML = `<div class="head"><div><h1>Charges</h1>
      <div class="head-sub">Le socle des dépenses qui reviennent, avec leur coût sur l'année et un contrôle des doublons.</div></div>
      <div class="head-tools">
        <button class="btn" type="button" id="rc-recurrences">${icone("repeat")}Récurrences détectées</button>
        <button class="btn btn-ghost" type="button" id="rc-reafficher">Réafficher les alertes écartées</button>
      </div></div>
    <section class="card rc-plan" id="rc-plan" hidden></section>
    <div id="rc-synthese-haut"></div>
    <div class="carte-grille" id="rc-cartes-haut"></div>
    <div id="rc-tableau"></div>
    <div id="rc-suivi"></div>
    ${lire(`<p>Le <b>coût annuel</b> d'une charge est son montant multiplié par le nombre d'échéances de sa périodicité ; le
      mensualisé le divise par douze. Une charge sans jour reste hors de la projection du mois. Le <b>contrôle
      doublon</b> compare chaque paire de charges (libellés identiques ou presque, mots en commun, même montant et même
      catégorie) ; « C'est voulu » écarte l'alerte, « Réafficher les alertes écartées » les remet toutes.</p>`)}
    <div id="rc-synthese-bas"></div>`;

  const haut = conteneur.querySelector("#rc-synthese-haut");
  const panneau = conteneur.querySelector("#rc-plan");

  async function majSynthese() {
    const ctx = contexte({ annee, page: "charges" });
    const [s, suivi] = await Promise.all([ctx.charger(`/api/charges/synthese?annee=${annee}`), api.get("/api/credits/suivi")]);
    haut.innerHTML = synthese(s);
    conteneur.querySelector("#rc-suivi").innerHTML = creditsASuivre(suivi);
    afficherZone(conteneur.querySelector("#rc-synthese-bas"), "charges-lourdes", ctx);   // sans l'attendre
  }

  outilsVue(conteneur, "charges", () => afficher(conteneur, parametres));
  afficherZone(conteneur.querySelector("#rc-cartes-haut"), "charges-haut",
    contexte({ annee, page: "charges", query: parametres.query }));
  const table = await afficherTable(conteneur.querySelector("#rc-tableau"), { quoi: "charges", texte: parametres.query.get("texte") || "", apresChangement: majSynthese });
  await majSynthese();

  conteneur.querySelector("#rc-reafficher").addEventListener("click", async () => {
    try {
      const r = await api.post("/api/charges/doublons/reafficher");
      api.toast(r.charges ? `${r.charges} alerte${r.charges > 1 ? "s" : ""} réaffichée${r.charges > 1 ? "s" : ""}.`
        : "Aucune alerte n'était écartée.", "ok");
      await table.recharger();
    } catch (err) { api.toast(err.message, "erreur"); }
  });

  conteneur.querySelector("#rc-recurrences").addEventListener("click", async () => {
    panneau.innerHTML = '<p class="msg">Recherche dans le journal…</p>';
    panneau.hidden = false;
    try {
      panneau.innerHTML = plan(await api.get("/api/charges/recurrences"));
    } catch (err) {
      panneau.hidden = true;
      api.toast(err.message, "erreur");
    }
    panneau.scrollIntoView({ block: "start", behavior: "smooth" });
  });
  if (parametres.query.get("recurrences")) conteneur.querySelector("#rc-recurrences").click();   // depuis « À traiter »

  panneau.addEventListener("click", async (e) => {
    if (e.target.closest("#rc-fermer")) { panneau.hidden = true; panneau.innerHTML = ""; return; }
    if (!e.target.closest("#rc-appliquer")) return;
    const libelles = [...panneau.querySelectorAll("input[data-libelle]:checked")].map((x) => x.dataset.libelle);
    if (!libelles.length) { api.toast("Coche au moins une ligne.", "erreur"); return; }
    try {
      const r = await api.post("/api/charges/recurrences", { libelles });
      api.toast(`${r.mis_a_jour} charge${r.mis_a_jour > 1 ? "s" : ""} mise${r.mis_a_jour > 1 ? "s" : ""} à jour, ${r.crees} créée${
        r.crees > 1 ? "s" : ""}.`, "ok");
      panneau.hidden = true;
      panneau.innerHTML = "";
      await table.recharger();
      await majSynthese();
    } catch (err) { api.toast(err.message, "erreur"); }
  });
}

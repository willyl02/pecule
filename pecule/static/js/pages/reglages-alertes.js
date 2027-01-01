// Réglages → Alertes : jusqu'à quand prévenir d'un découvert, et ce que « À traiter », la cloche et les bandeaux signalent.
import * as api from "../api.js";
import { charger as rafraichirCloche } from "../cartes/a-traiter.js";

const DECOUVERT = [["0", "Seulement le mois en cours"], ["1", "Le mois en cours et le suivant"], ["3", "Les trois mois qui viennent"],
  ["12", "Toute l'année à venir"], ["jamais", "Jamais"]];
const GENRES = [
  ["import", "Relevés en retard", "le bandeau du Tableau de bord compris"],
  ["classer", "Opérations à classer", ""],
  ["attendues", "Charges qui ne sont pas passées", ""],
  ["ecart", "Prélèvements qui augmentent ou baissent", ""],
  ["abonnement", "Abonnements absents de tes charges", ""],
  ["depense", "Dépenses prévues : « c'est payé ? »", ""],
  ["solde", "Crédits soldés dont la charge compte encore", ""],
  ["patrimoine", "Patrimoine à mettre à jour", "une valeur de plus d'un an, une dette à préciser"],
  ["banque", "Accès à ta banque bientôt fini", ""],
];

async function alertes(boite, parametres) {
  let etat = { decouvert: "1", masquees: [] };
  try { etat = { ...etat, ...JSON.parse(parametres.moi.preferences?.alertes || "{}") }; } catch { /* illisible : d'origine */ }
  const choix = (type, name, valeur, coche, texte) => `<label class="bq-choix${coche ? " choisi" : ""}"><input type="${type}" name="${name}"
    value="${valeur}"${coche ? " checked" : ""}><span>${texte}</span></label>`;
  boite.innerHTML = `<p class="st-intro">Choisis ce qui mérite de te déranger. Ces choix sont les tiens : chaque personne du foyer a les siens.</p>
    <form class="card tel-carte" id="al-form">
      <fieldset class="bq-reglage bq-rythme"><legend>Découvert prévu : prévenir s'il tombe dans…</legend>${DECOUVERT.map(([v, t]) =>
    choix("radio", "decouvert", v, etat.decouvert === v, t)).join("")}</fieldset>
      <fieldset class="bq-reglage bq-rythme"><legend>Le reste : « À traiter », la cloche et les bandeaux</legend>${GENRES.map(([v, t, d]) =>
    choix("checkbox", "genre", v, !etat.masquees.includes(v), `${t}${d ? `<small>${d}</small>` : ""}`)).join("")}</fieldset>
      <p class="tel-note">Les rappels que tu écris et les fins de garantie s'affichent toujours. Le délai avant « relevé en retard » se règle dans
        <a href="#/importer">Importer</a>.</p></form>`;
  const form = boite.querySelector("#al-form");
  form.addEventListener("submit", (ev) => ev.preventDefault());
  form.addEventListener("change", async () => {
    const valeur = { decouvert: form.elements.decouvert.value,
      masquees: [...form.querySelectorAll("[name=genre]:not(:checked)")].map((x) => x.value) };
    form.querySelectorAll(".bq-choix").forEach((l) => l.classList.toggle("choisi", l.querySelector("input").checked));
    try {
      await parametres.app.definirPreference("alertes", JSON.stringify(valeur));
      api.toast("Alertes enregistrées.", "ok");
      await rafraichirCloche();
    } catch (err) { api.toast(err.message, "erreur"); }
  });
}

export const SECTION_ALERTES = { id: "alertes", titre: "Alertes", resume: "Découvert prévu, retards, ce qui te prévient", icone: "bell", afficher: alertes };

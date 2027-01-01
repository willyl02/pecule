// Réglages : rubriques à gauche, contenu à droite (sur téléphone : la liste, puis la rubrique).
// Les lots suivants ajoutent leurs rubriques à SECTIONS.
import * as api from "../api.js";
import { echapper, pourChamp, versCentimes } from "../format.js";
import { icone } from "../icones.js";
import { apparence } from "./reglages-apparence.js";
import { SECTION_ALERTES } from "./reglages-alertes.js";
import { SECTION_BANQUE } from "./reglages-banque.js";
import { SECTION_CLASSEMENT } from "./reglages-classement.js";
import { SECTION_CLAUDE } from "./reglages-claude.js";
import { SECTION_LOGO } from "./reglages-logo.js";
import { SECTION_MISES_A_JOUR } from "./reglages-mises-a-jour.js";
import { SECTIONS_REFERENTIELS } from "./reglages-referentiels.js";
import { SECTION_REPRISE } from "./reglages-reprise.js";
import { SECTION_SAUVEGARDES } from "./reglages-sauvegardes.js";
import { SECTION_TELEPHONE } from "./reglages-telephone.js";

export const SECTIONS = [
  ...SECTIONS_REFERENTIELS,
  SECTION_BANQUE,
  SECTION_CLASSEMENT,
  { id: "personnes", titre: "Personnes et accès", resume: "Qui est qui sur Tailscale, qui est « ce PC »", icone: "users", afficher: personnes },
  SECTION_TELEPHONE,
  SECTION_SAUVEGARDES,
  { id: "affichage", titre: "Affichage", resume: "Thème, densité, centimes, page d'ouverture", icone: "palette", afficher: affichage },
  SECTION_ALERTES,
  SECTION_LOGO,
  SECTION_CLAUDE,
  SECTION_MISES_A_JOUR,
  SECTION_REPRISE,
];

export async function afficher(conteneur, parametres) {
  const voulue = parametres.query.get("section");
  const section = SECTIONS.find((s) => s.id === voulue) || SECTIONS[0];
  conteneur.innerHTML = `<div class="head"><div><h1>Réglages</h1></div></div>
    <div class="st-shell" data-mode="${voulue ? "detail" : "liste"}">
      <nav class="st-side" aria-label="Rubriques des réglages">${SECTIONS.map((s) => `
        <a class="st-theme${s.discret ? " st-discret" : ""}" href="#/reglages?section=${s.id}" ${s.id === section.id ? 'aria-current="page"' : ""}>
          ${icone(s.icone)}<span><b>${echapper(s.titre)}</b><small>${echapper(s.resume)}</small></span></a>`).join("")}
      </nav>
      <div class="st-main">
        <a class="btn btn-ghost st-back" href="#/reglages">${icone("left")}Réglages</a>
        <h2 class="st-title">${icone(section.icone)}${echapper(section.titre)}</h2>
        <div id="st-contenu"></div>
      </div>
    </div>`;
  await section.afficher(conteneur.querySelector("#st-contenu"), parametres);
}

// ------------------------------------------------------------- personnes
async function personnes(boite, parametres) {
  const liste = await api.get("/api/personnes");
  const moi = parametres.moi;
  const ou = moi.login ? `par Tailscale, avec l'identité <code>${echapper(moi.login)}</code>` : "directement sur ce PC";
  boite.innerHTML = `<p class="st-intro">Tu es connecté en tant que <b>${echapper(moi.nom)}</b>, ${ou}.
      Depuis un téléphone, Pécule reconnaît chacun à son <b>identité Tailscale</b> (l'adresse du compte, visible
      dans l'appli Tailscale). Sur le PC lui-même, c'est la personne « ce PC ».</p>
    <div class="cards" id="personnes"></div>
    <p class="inline-actions" style="margin-top:14px"><button class="btn" type="button" id="ajouter">${icone("plus")}Ajouter une personne</button></p>`;
  const cartes = boite.querySelector("#personnes");
  const carte = (p) => `<form class="card personne" data-id="${p.id ?? ""}">
      <div class="personne-head"><b>${echapper(p.nom || "Nouvelle personne")}</b>
        ${p.id && !p.ce_pc ? `<button class="btn btn-ghost btn-danger" type="button" data-supprimer>${icone("trash")}Retirer</button>` : ""}</div>
      <div class="grille">
        <label class="field"><span>Nom affiché</span><input type="text" name="nom" value="${echapper(p.nom)}" required></label>
        <label class="field"><span>Identités Tailscale</span><input type="text" name="logins" value="${echapper(p.logins.join(", "))}"
          placeholder="prenom@exemple.fr"><small>Plusieurs ? Sépare-les par des virgules.</small></label>
      </div>
      <label class="check"><input type="radio" name="ce_pc" ${p.ce_pc ? "checked" : ""}> C'est la personne de ce PC</label>
      <div class="inline-actions"><button class="btn btn-primary" type="submit">Enregistrer</button></div>
    </form>`;
  const peindre = (personnesAffichees) => {
    cartes.innerHTML = personnesAffichees.map(carte).join("");
    cartes.querySelectorAll("form").forEach((f) => {
      f.addEventListener("submit", async (e) => {
        e.preventDefault();
        const corps = {
          id: f.dataset.id ? Number(f.dataset.id) : null,
          nom: f.nom.value,
          logins: f.logins.value.split(/[,;\s]+/).filter(Boolean),
          ce_pc: f.ce_pc.checked,
        };
        try {
          await api.post("/api/personnes", corps);
          api.toast(`${corps.nom.trim()} : enregistré.`, "ok");
          await parametres.app.rafraichirMoi();
          await personnes(boite, { ...parametres, moi: await api.get("/api/moi") });
        } catch (err) { api.toast(err.message, "erreur"); }
      });
      f.querySelector("[data-supprimer]")?.addEventListener("click", async () => {
        if (!confirm(`Retirer ${f.nom.value} de Pécule ? Ses identités Tailscale ne donneront plus accès.`)) return;
        try {
          await api.del(`/api/personnes/${f.dataset.id}`);
          await personnes(boite, parametres);
        } catch (err) { api.toast(err.message, "erreur"); }
      });
    });
  };
  peindre(liste);
  boite.querySelector("#ajouter").addEventListener("click", () => {
    peindre([...liste, { id: null, nom: "", logins: [], ce_pc: false }]);
    cartes.querySelector("form:last-child input[name=nom]").focus();
  });
}

// ------------------------------------------------------------- affichage
async function affichage(boite, parametres) {
  const prefs = parametres.moi.preferences || {};
  let travail = {};
  try { travail = JSON.parse(prefs.temps_travail || "{}"); } catch (e) { /* illisible : vide */ }
  const pagesDe = (g) => g.pages.filter((p) => p.pret).map((p) => `<option value="${p.id}"${prefs.page_ouverture === p.id ? " selected" : ""}>${echapper(p.complet)}</option>`).join("");
  const choix = (cle, options, defaut) => `<div class="segmented" data-cle="${cle}">${options.map(([v, l]) =>
    `<button type="button" data-valeur="${v}" aria-pressed="${(prefs[cle] || defaut) === v}">${l}</button>`).join("")}</div>`;
  boite.innerHTML = `<p class="st-intro">Ces choix sont les tiens : chaque personne du foyer a les siens, sur tous ses appareils.</p>
    <section><h3>Thème</h3>${choix("theme", [["auto", "Automatique"], ["clair", "Clair"], ["sombre", "Sombre"]], "auto")}</section>
    <section><h3>Densité des tableaux</h3>${choix("densite", [["confortable", "Confortable"], ["compacte", "Compacte"]], "confortable")}</section>
    <section><h3>Centimes</h3>${choix("centimes", [["oui", "Afficher"], ["non", "Arrondir à l'euro"]], "oui")}
      <p class="st-intro" style="margin-top:8px">Pour montrer l'écran à quelqu'un sans montrer tes montants : l'œil en haut de la page, ou la touche M.</p></section>
    <section><h3>Une dépense en temps de travail</h3>
      <p class="st-intro">Donne ton salaire : en ouvrant une dépense du Journal, tu verras combien de temps de travail elle représente.</p>
      <form id="st-travail" class="st-travail"><label class="field"><span>Ton salaire net par mois (€)</span>
          <input type="text" name="salaire" inputmode="decimal" autocomplete="off" value="${travail.salaire ? pourChamp(travail.salaire) : ""}"></label>
        <label class="field"><span>Tes heures par semaine</span><input type="text" name="heures" inputmode="decimal" autocomplete="off" value="${String(travail.heures || 35).replace(".", ",")}"></label>
        <button class="btn" type="submit">Enregistrer</button></form></section>
    <section><h3>Palette des graphiques</h3>
      <div class="st-palettes" id="st-palettes" data-cle="palette">${(parametres.moi.palettes || []).map((x) => `<button type="button"
        data-valeur="${x.id}" aria-pressed="${(prefs.palette || "pecule") === x.id}"><span class="st-nuancier">${(prefs.theme === "sombre" ? x.sombre : x.clair)
  .map((c) => `<span style="background:${c}"></span>`).join("")}</span>${echapper(x.libelle)}</button>`).join("")}</div>
      <p class="st-intro" style="margin-top:8px">Chaque palette est vérifiée en clair et en sombre : ses couleurs restent distinctes, y compris
        pour un daltonien. « Contraste élevé » ressort le plus sur le fond.</p></section>
    <section><h3>Apparence</h3>
      <p class="st-intro">Un style pour le thème clair, un autre pour le sombre. Le style du thème qui n'est pas affiché se voit
        dans son aperçu ; choisis « Clair » ou « Sombre » ci-dessus pour le voir en grand.</p>
      ${["clair", "sombre"].map((mode) => `<h4 class="st-sous-titre">Thème ${mode}</h4>
      <div class="st-styles" id="st-style-${mode}" data-mode="${mode}"></div>
      <div class="st-perso" id="st-perso-${mode}" hidden></div>`).join("")}</section>
    <section><h3>Page d'ouverture</h3>
      <select id="page-ouverture" aria-label="Page d'ouverture">${parametres.menu.map((g) => (g.groupe ? `<optgroup label="${echapper(g.groupe)}">${pagesDe(g)}</optgroup>` : pagesDe(g))).join("")}</select></section>`;
  boite.querySelector("#st-travail").addEventListener("submit", async (e) => {
    e.preventDefault();
    const salaire = versCentimes(e.target.salaire.value);
    const heures = Number(e.target.heures.value.replace(",", "."));
    try {
      if (Number.isNaN(salaire) || salaire < 0) throw new Error("Le salaire n'est pas lisible.");
      if (salaire && !(heures > 0 && heures <= 80)) throw new Error("Donne tes heures par semaine, entre 1 et 80.");
      await parametres.app.definirPreference("temps_travail", salaire ? JSON.stringify({ salaire, heures }) : null);
      api.toast(salaire ? "Enregistré : ouvre une dépense du Journal." : "Équivalence retirée.", "ok");
    } catch (err) { api.toast(err.message, "erreur"); }
  });
  boite.querySelectorAll(".segmented, .st-palettes").forEach((groupe) => groupe.addEventListener("click", async (e) => {
    const bouton = e.target.closest("[data-valeur]");
    if (!bouton) return;
    try {
      await parametres.app.definirPreference(groupe.dataset.cle, bouton.dataset.valeur);
      groupe.querySelectorAll("button").forEach((b) => b.setAttribute("aria-pressed", String(b === bouton)));
    } catch (err) { api.toast(err.message, "erreur"); }
  }));
  apparence(boite, parametres);
  boite.querySelector("#page-ouverture").addEventListener("change", async (e) => {
    try {
      await parametres.app.definirPreference("page_ouverture", e.target.value);
      api.toast("Page d'ouverture enregistrée.", "ok");
    } catch (err) { api.toast(err.message, "erreur"); }
  });
}

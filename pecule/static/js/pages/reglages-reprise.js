// Réglages → Reprise du classeur (discrète, en bas) : ne sert qu'à la bascule depuis le classeur Excel.
// Choisir le classeur, voir ce qu'il contient et ce qui sera remplacé, reprendre, puis le rapport.
import * as api from "../api.js";
import { dateCourte, echapper } from "../format.js";
import { icone } from "../icones.js";
import { afficherComparaison } from "./reglages-comparaison.js";

export const SECTION_REPRISE = {
  id: "reprise", titre: "Reprise du classeur", resume: "Une seule fois, pour quitter Excel", icone: "upload",
  afficher: reprise, discret: true,
};

const ENTITES = [
  ["operations", "opération", "opérations"], ["imports", "import au journal", "imports au journal"],
  ["paypal", "ligne PayPal", "lignes PayPal"], ["categories", "catégorie", "catégories"],
  ["sous_categories", "sous-catégorie", "sous-catégories"], ["comptes", "compte", "comptes"],
  ["periodicites", "périodicité", "périodicités"], ["regles", "règle de classement", "règles de classement"],
  ["correspondances", "correspondance bancaire", "correspondances bancaires"],
  ["hypotheses", "hypothèse de calcul", "hypothèses de calcul"],
  ["charges", "charge récurrente", "charges récurrentes"], ["revenus", "revenu récurrent", "revenus récurrents"],
  ["echelonnes", "paiement en plusieurs fois", "paiements en plusieurs fois"],
  ["saisies_prevision", "saisie de prévision", "saisies de prévision"],
  ["blocs_budget", "bloc forcé du budget", "blocs forcés du budget"],
  ["livrets", "livret d'épargne", "livrets d'épargne"],
  ["factures", "facture d'eau et d'électricité", "factures d'eau et d'électricité"],
  ["taxe_fonciere", "avis de taxe foncière", "avis de taxe foncière"],
  ["dechets", "année de déchets", "années de déchets"], ["impot_revenu", "avis d'impôt", "avis d'impôt"],
];
const MONTRES = 40;
const nombre = (n) => n.toLocaleString("fr-FR");
const heure = (iso) => `${dateCourte(iso)} à ${iso.slice(11, 16).replace(":", " h ")}`;

function chiffres(comptes) {
  return `<ul class="rp-chiffres">${ENTITES.map(([cle, un, plusieurs]) =>
    `<li><b>${nombre(comptes[cle] ?? 0)}</b> ${(comptes[cle] ?? 0) > 1 ? plusieurs : un}</li>`).join("")}</ul>`;
}

function liste(titre, lignes, classe = "") {
  if (!lignes.length) return "";
  const vues = lignes.slice(0, MONTRES).map((l) => `<li>${echapper(l)}</li>`).join("");
  const reste = lignes.length > MONTRES ? `<li class="cl-vide">… et ${nombre(lignes.length - MONTRES)} autres.</li>` : "";
  return `<details class="rp-liste ${classe}" ${lignes.length <= 8 ? "open" : ""}>
      <summary>${titre}</summary><ul>${vues}${reste}</ul></details>`;
}

async function reprise(boite, parametres) {
  const { reprise_le: derniere } = await api.get("/api/reprise");
  boite.innerHTML = `<p class="st-intro">Cette page ne sert qu'à la <b>bascule</b> : elle reprend dans Pécule tout ce que
      contient le classeur Excel (journal des opérations, journal des imports, PayPal, catégories, comptes, règles…).
      Le classeur est lu sur une copie, il n'est jamais modifié. Tant que la bascule n'est pas faite, on peut
      reprendre autant de fois qu'on veut : chaque reprise <b>remplace</b> toutes ces données. Les personnes, leurs
      accès et leurs préférences sont gardés, et Pécule fait une sauvegarde juste avant.</p>
    <p class="rp-derniere">${derniere ? `${icone("clock")}Dernière reprise le <b>${heure(derniere)}</b>.`
      : `${icone("info")}Aucune reprise pour l'instant.`}</p>
    <div class="inline-actions"><label class="btn sv-fichier">${icone("upload")}Choisir le classeur…
      <input type="file" accept=".xlsm,.xlsx" hidden></label>
      <button class="btn btn-ghost" type="button" id="rp-comparer" ${derniere ? "" : "hidden"}>${icone("bars")}Comparer avec le classeur</button></div>
    <div id="rp-suite" aria-live="polite"></div>`;
  const suite = boite.querySelector("#rp-suite");
  const choix = boite.querySelector("input[type=file]");
  const comparer = boite.querySelector("#rp-comparer");
  comparer.addEventListener("click", async () => {
    comparer.disabled = true;
    await afficherComparaison(suite);
    comparer.disabled = false;
  });

  choix.addEventListener("change", async () => {
    const fichier = choix.files[0];
    choix.value = "";
    if (!fichier) return;
    suite.innerHTML = `<p class="cl-vide rp-lecture">Lecture de «&nbsp;${echapper(fichier.name)}&nbsp;»…</p>`;
    const envoi = new FormData();
    envoi.append("fichier", fichier, fichier.name);
    let a;
    try {
      a = await api.envoyer("/api/reprise/apercu", envoi);
    } catch (e) {
      suite.innerHTML = "";
      api.toast(e.message, "erreur");
      return;
    }
    const modifs = a.modifie_depuis.map((m) =>
      `${heure(m.quand)} — ${m.personne || "Pécule"} : ${m.quoi}${m.detail ? ` (${m.detail})` : ""}`);
    suite.innerHTML = `<div class="card rp-apercu">
        <h3>${icone("list")}Ce que contient «&nbsp;${echapper(a.fichier)}&nbsp;»</h3>
        ${chiffres(a.comptes)}
        ${a.anomalies.length ? `<p class="im-attention">${icone("warning")}<span>${nombre(a.anomalies.length)} ligne${
          a.anomalies.length > 1 ? "s demandent" : " demande"} un coup d'œil (reprise${a.anomalies.length > 1 ? "s" : ""} quand même, comme indiqué).</span></p>
          ${liste("Voir les anomalies", a.anomalies)}` : `<p class="rp-ok">${icone("check")}Aucune anomalie dans le classeur.</p>`}
        ${modifs.length ? `<div class="rp-avertir">
          <p>${icone("warning")}<span><b>${a.reprise_le ? `Pécule a été modifié depuis la dernière reprise (le ${heure(a.reprise_le)})`
            : "Pécule a déjà été utilisé"}</b> : ${nombre(modifs.length)} action${modifs.length > 1 ? "s" : ""} — la reprise les remplacera
            par le contenu du classeur.</span></p>${liste("Voir ce qui a été fait", modifs, "rp-modifs")}</div>` : ""}
        <div class="inline-actions"><button class="btn btn-primary" type="button" data-oui>Reprendre le classeur</button>
          <button class="btn btn-ghost" type="button" data-non>Annuler</button></div>
      </div>`;
    suite.querySelector("[data-non]").addEventListener("click", () => { suite.innerHTML = ""; });
    const oui = suite.querySelector("[data-oui]");
    oui.addEventListener("click", async () => {
      oui.disabled = true;
      oui.textContent = "Reprise…";
      try {
        rapport(suite, await api.post(`/api/reprise/${encodeURIComponent(a.id)}/executer`));
        parametres.app.rafraichirMoi().catch(() => {});   // le badge « Journal à jour au »
        const quand = boite.querySelector(".rp-derniere");
        quand.innerHTML = `${icone("clock")}Dernière reprise : à l'instant.`;
        comparer.hidden = false;
      } catch (e) {
        api.toast(e.message, "erreur");
        oui.disabled = false;
        oui.textContent = "Reprendre le classeur";
      }
    });
  });
}

function rapport(suite, r) {
  const nomSauvegarde = r.sauvegarde.split(/[\\/]/).pop();
  suite.innerHTML = `<div class="card im-rapport rp-rapport">
      <h2>${icone("check")}Classeur repris</h2>
      ${chiffres(r.comptes)}
      <p class="rp-sauvegarde">L'état d'avant est dans la sauvegarde <b>${echapper(nomSauvegarde)}</b>
        (Réglages → Sauvegardes, «&nbsp;Avant la reprise&nbsp;»).</p>
      ${r.hors_liste.length ? `<p class="im-attention">${icone("warning")}<span>Des opérations portent un classement absent
        des réglages : ajoute-le dans Réglages → Catégories, ou reclasse ces opérations.</span></p>
        ${liste("Classements absents des réglages", r.hors_liste)}` : ""}
      ${r.anomalies.length ? liste(`${nombre(r.anomalies.length)} anomalie${r.anomalies.length > 1 ? "s" : ""} du classeur`, r.anomalies) : ""}
      <p class="rp-sauvegarde">Vérifie ensuite que Pécule retrouve les chiffres du classeur : «&nbsp;Comparer avec le classeur&nbsp;».</p>
      <div class="inline-actions"><a class="btn btn-primary" href="#/journal">Voir le journal</a></div>
    </div>`;
  api.toast("Classeur repris.", "ok");
}

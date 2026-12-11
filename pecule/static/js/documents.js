// Lire un PDF (lot 8) : le fichier part vers Pécule, qui le lit en mémoire et n'écrit rien ; l'aperçu dit ce qui a été
// reconnu ; « Vérifier et enregistrer » garde la saisie le temps d'aller à sa page, qui ouvre son formulaire pré-rempli.
import * as api from "./api.js";
import { echapper } from "./format.js";
import { icone } from "./icones.js";

const PREFIXE = "pecule-lecture-";
const memoire = new Map();   // si sessionStorage est refusé (navigation privée stricte)

/** Envoie les PDF à lire ; rend un document par fichier (statut, titre, message, saisies, contrôles). */
export async function lirePdf(fichiers) {
  const formulaire = new FormData();
  for (const f of fichiers) formulaire.append("fichiers", f, f.name);
  return (await api.envoyer("/api/documents/lire", formulaire)).documents;
}

/** Garde une saisie le temps d'ouvrir sa page ; rend le jeton qui la reprend. */
export function garder(saisie) {
  const jeton = Math.random().toString(36).slice(2, 10);
  try { sessionStorage.setItem(PREFIXE + jeton, JSON.stringify(saisie)); } catch { memoire.set(jeton, saisie); }
  return jeton;
}

/** Reprend la saisie gardée (une seule fois : elle est effacée) ; null si le jeton est inconnu. */
export function reprendre(jeton) {
  if (!jeton) return null;
  if (memoire.has(jeton)) {
    const saisie = memoire.get(jeton);
    memoire.delete(jeton);
    return saisie;
  }
  try {
    const texte = sessionStorage.getItem(PREFIXE + jeton);
    sessionStorage.removeItem(PREFIXE + jeton);
    return texte ? JSON.parse(texte) : null;
  } catch { return null; }
}

/** L'adresse de la page où vérifier une saisie. */
export function adresse(saisie, jeton) {
  if (saisie.page === "fiscalite") return `#/fiscalite?onglet=${saisie.onglet.replace("_", "-")}&lecture=${jeton}`;
  return `#/${saisie.page}?lecture=${jeton}`;
}

const ICONES = { pret: "check", rien: "info", inconnu: "warning" };

function libelleSaisie(d, s) {
  if (d.saisies.length < 2) return s.existant !== null ? "Vérifier et modifier" : "Vérifier et enregistrer";
  const annee = s.champs.annee ? ` l'année ${s.champs.annee}` : "";
  return `Vérifier et enregistrer${annee}`;
}

/** L'aperçu : une ligne par fichier (ce qui a été reconnu ou pourquoi rien), ses contrôles, ses boutons. */
export function apercu(documents) {
  return `<div class="card lp-apercu"><div class="lp-tete"><h2>${icone("receipt")}Lecture de ${documents.length > 1 ? `${documents.length} PDF` : "ton PDF"}</h2>
      <button type="button" class="btn btn-ghost btn-icone" data-lp-fermer title="Fermer l'aperçu">${icone("close", "Fermer")}</button></div>
    <ul class="lp-documents">${documents.map((d, i) => `
      <li class="lp-document lp-${d.statut}">
        <div class="lp-titre">${icone(ICONES[d.statut] || "warning")}<b>${echapper(d.titre)}</b>${d.titre !== d.fichier ? `<small>${echapper(d.fichier)}</small>` : ""}</div>
        ${d.message ? `<p class="lp-message">${echapper(d.message)}</p>` : ""}
        ${d.controles.length ? `<ul class="lp-controles">${d.controles.map((c) => `<li>${icone("warning")}${echapper(c)}</li>`).join("")}</ul>` : ""}
        ${d.saisies.length ? `<div class="inline-actions">${d.saisies.map((s, j) => `<button type="button" class="btn ${j ? "btn-ghost" : "btn-primary"}" data-verifier="${i}.${j}">${libelleSaisie(d, s)}</button>`).join("")}</div>` : ""}
      </li>`).join("")}</ul></div>`;
}

/** Montre l'aperçu dans `zone` et branche ses boutons : chaque saisie part vers le formulaire de sa page. */
export function montrer(zone, documents) {
  zone.innerHTML = apercu(documents);
  zone.querySelector("[data-lp-fermer]").addEventListener("click", () => { zone.innerHTML = ""; });
  zone.querySelectorAll("[data-verifier]").forEach((b) => b.addEventListener("click", () => {
    const [i, j] = b.dataset.verifier.split(".").map(Number);
    const saisie = documents[i].saisies[j];
    saisie.controles = documents[i].controles;
    location.hash = adresse(saisie, garder(saisie));
  }));
}

/** Le bouton « Lire un PDF » et son champ fichier caché. */
export function bouton() {
  return `<button type="button" class="btn btn-ghost" data-action="lire-pdf">${icone("upload")}Lire un PDF</button>
    <input type="file" data-lire-pdf accept=".pdf,application/pdf" multiple hidden>`;
}

/** Branche le bouton de `racine` : les PDF choisis sont lus et leur aperçu s'affiche dans `zone`. */
export function brancher(racine, zone) {
  const champ = racine.querySelector("[data-lire-pdf]");
  racine.querySelector("[data-action='lire-pdf']").addEventListener("click", () => champ.click());
  champ.addEventListener("change", async () => {
    const fichiers = [...champ.files];
    champ.value = "";
    if (!fichiers.length) return;
    zone.innerHTML = `<p class="msg">Lecture de ${fichiers.length > 1 ? `${fichiers.length} PDF` : "ton PDF"}…</p>`;
    try {
      montrer(zone, await lirePdf(fichiers));
    } catch (err) {
      zone.innerHTML = "";
      api.toast(err.message, "erreur");
    }
  });
}

/** Le formulaire pré-rempli : pose les valeurs lues (`valeurs` : nom du champ → texte), marque chaque champ lu
 * « lu dans le PDF » et chaque champ manquant « à saisir », met les contrôles en tête ; l'envoi dira `depuis_pdf`. */
export function preremplir(form, valeurs, saisie) {
  form.classList.add("lu-depuis-pdf");
  form.dataset.pdf = "1";
  const marquer = (nom, classe, texte) => {
    const etiquette = form.querySelector(`[data-champ="${nom}"]`);
    if (!etiquette || etiquette.classList.contains(classe)) return;
    etiquette.classList.add(classe);
    etiquette.querySelector("span").insertAdjacentHTML("beforeend", ` <em class="lp-marque">${texte}</em>`);
  };
  for (const [nom, valeur] of Object.entries(valeurs)) {
    const champ = form.elements[nom];
    if (!champ || champ.closest("[hidden]")) continue;
    champ.value = valeur ?? "";
    marquer(nom, "lu-pdf", "lu dans le PDF");
  }
  for (const nom of saisie.manquants || []) marquer(nom.replace("montants.", ""), "a-saisir", "à saisir");
  const titre = form.querySelector("h2");
  const controles = saisie.controles || [];
  titre.insertAdjacentHTML("afterend", `<p class="lp-note">${icone("receipt")}Pré-rempli d'après le PDF : vérifie avant d'enregistrer.</p>
    ${controles.length ? `<ul class="lp-controles">${controles.map((c) => `<li>${icone("warning")}${echapper(c)}</li>`).join("")}</ul>` : ""}`);
}

/** L'envoi d'un formulaire pré-rempli le dit au serveur. */
export const depuisPdf = (form) => form.dataset.pdf === "1";

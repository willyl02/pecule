// La tuile « Demander à Claude » (0.9.3) : une messagerie, comme celle du coach de Foulée, pour poser à Claude des
// questions sur l'épargne, les revenus, les dépenses, les imports… Claude lit les données de Pécule avec les outils
// du connecteur ; chaque personne a sa conversation. Le modèle se choisit dans Réglages → Claude.
import * as api from "../api.js";
import { echapper } from "../format.js";
import { icone } from "../icones.js";
import { ouvrirClaudeDesktop } from "../raccourci-claude.js";
import { enregistrer } from "./index.js";

const REGLAGES = "#/reglages?section=claude";
const SUGGESTIONS = [
  "Combien avons-nous épargné cette année ?",
  "Quelles dépenses ont le plus augmenté ce mois-ci ?",
  "Nos revenus sont-ils en hausse par rapport à l'an dernier ?",
  "Jusqu'à quelle date vont les relevés importés ?",
];

/** Le texte de Claude en HTML sûr : paragraphes, listes (« - », « 1. »), **gras**, `code`. Tout est échappé d'abord. */
export function miseEnForme(texte) {
  const enLigne = (s) => echapper(s)
    .replace(/\*\*([^*]+)\*\*/g, "<b>$1</b>")
    .replace(/`([^`]+)`/g, "<code>$1</code>");
  return String(texte || "").replace(/\r/g, "").split(/\n{2,}/).map((bloc) => {
    const lignes = bloc.split("\n").filter((l) => l.trim());
    if (!lignes.length) return "";
    if (lignes.every((l) => /^\s*[-*•]\s+/.test(l))) {
      return `<ul>${lignes.map((l) => `<li>${enLigne(l.replace(/^\s*[-*•]\s+/, ""))}</li>`).join("")}</ul>`;
    }
    if (lignes.every((l) => /^\s*\d+[.)]\s+/.test(l))) {
      return `<ol>${lignes.map((l) => `<li>${enLigne(l.replace(/^\s*\d+[.)]\s+/, ""))}</li>`).join("")}</ol>`;
    }
    // un titre en markdown devient une ligne en gras ; une liste précédée d'une phrase garde sa phrase
    const debutListe = lignes.findIndex((l) => /^\s*[-*•]\s+/.test(l));
    if (debutListe > 0 && lignes.slice(debutListe).every((l) => /^\s*[-*•]\s+/.test(l))) {
      return `<p>${lignes.slice(0, debutListe).map((l) => enLigne(l)).join("<br>")}</p><ul>${lignes.slice(debutListe)
        .map((l) => `<li>${enLigne(l.replace(/^\s*[-*•]\s+/, ""))}</li>`).join("")}</ul>`;
    }
    return `<p>${lignes.map((l) => (/^#{1,6}\s+/.test(l) ? `<b>${enLigne(l.replace(/^#{1,6}\s+/, ""))}</b>` : enLigne(l)))
      .join("<br>")}</p>`;
  }).join("");
}

const heure = (iso) => (iso ? iso.slice(11, 16) : "");

function bulle(m) {
  if (m.role === "user") {
    return `<div class="cl-msg moi"><p>${echapper(m.texte).replace(/\n/g, "<br>")}</p><small>${heure(m.cree_le)}</small></div>`;
  }
  return `<div class="cl-msg claude"><span class="cl-qui">${echapper(m.nom_modele || "Claude")}</span>${miseEnForme(m.texte)}
    <small>${heure(m.cree_le)}</small></div>`;
}

function accueil(etat) {
  if (!etat.cle.configuree) {
    const d = etat.desktop || {};
    const desktop = d.installe
      ? `<div class="cl-desktop"><p><b>Avec ton abonnement Claude, sans rien payer de plus :</b> pose tes questions dans
          Claude Desktop, ${d.relie ? "déjà relié à Pécule" : "une fois relié à Pécule"}.</p>
          <div class="inline-actions">${d.relie
    ? `<button type="button" class="btn btn-primary" data-action="desktop">${icone("claude")}Ouvrir Claude Desktop</button>`
    : `<a class="btn btn-primary" href="${REGLAGES}">${icone("claude")}Relier Pécule à Claude Desktop</a>`}</div></div>`
      : "";
    return `<div class="cl-vide"><p><b>Pose tes questions à Claude sur vos finances</b>, directement ici : épargne, revenus,
      dépenses, imports, factures, impôts…</p>
      ${desktop}
      <p>${d.installe ? "Ou, pour discuter ici, ajoute" : "Il faut d'abord"} une clé d'API Claude (facturée à l'usage par
      Anthropic, à part de l'abonnement) ${etat.local ? "" : "depuis le PC, "}dans
      <a href="${REGLAGES}">Réglages → Claude</a>.</p></div>`;
  }
  return `<div class="cl-vide"><p>Pose ta question sur vos finances : Claude va chercher les chiffres dans Pécule pour
      te répondre.</p>
    <div class="cl-suggestions">${SUGGESTIONS.map((s) => `<button type="button" class="cl-suggestion" data-suggestion="${
  echapper(s)}">${echapper(s)}</button>`).join("")}</div></div>`;
}

async function afficher(corps) {
  let etat;
  try {
    etat = await api.get("/api/assistant");
  } catch (e) {
    corps.innerHTML = `<p class="msg">${echapper(e.message)}</p>`;
    return;
  }
  const pret = etat.cle.configuree;
  corps.innerHTML = `<div class="cl-tete">
      <a class="cl-modele" href="${REGLAGES}" title="Changer de modèle dans Réglages → Claude">${icone("chat")}<span>${
  echapper(etat.nom_modele)}</span></a>
      <button type="button" class="btn btn-ghost cl-nouvelle" data-action="nouvelle"${etat.messages.length ? "" : " hidden"}>
        ${icone("plus")}Nouvelle conversation</button>
    </div>
    <div class="cl-fil" role="log" aria-live="polite" aria-label="Conversation avec Claude">${
  etat.messages.length ? etat.messages.map(bulle).join("") : accueil(etat)}</div>
    <form class="cl-ecrire">
      <textarea name="texte" rows="1" maxlength="4000" placeholder="${pret ? "Pose ta question à Claude…"
    : "Ajoute d'abord une clé d'API dans Réglages → Claude"}" aria-label="Ta question à Claude"${pret ? "" : " disabled"}></textarea>
      <button type="submit" class="btn btn-primary cl-envoyer" aria-label="Envoyer"${pret ? "" : " disabled"}>${icone("send")}</button>
    </form>
    <p class="cl-note">Claude lit les données utiles à ta question ; elles partent dans la conversation. Sa réponse peut
      se tromper : vérifie les chiffres importants dans Pécule.</p>`;

  const fil = corps.querySelector(".cl-fil");
  const formulaire = corps.querySelector(".cl-ecrire");
  const zone = formulaire.querySelector("textarea");
  const bouton = formulaire.querySelector("button");
  const nouvelle = corps.querySelector("[data-action=nouvelle]");
  const enBas = () => { fil.scrollTop = fil.scrollHeight; };
  const ajuster = () => { zone.style.height = "auto"; zone.style.height = `${Math.min(zone.scrollHeight, 160)}px`; };
  enBas();

  async function envoyer(texte) {
    texte = texte.trim();
    if (!texte || zone.disabled) return;
    fil.querySelector(".cl-vide")?.remove();
    fil.querySelector(".cl-msg.erreur")?.remove();
    fil.insertAdjacentHTML("beforeend", bulle({ role: "user", texte, cree_le: "" }));
    const provisoire = fil.lastElementChild;
    fil.insertAdjacentHTML("beforeend", `<div class="cl-msg claude cl-attente"><span class="cl-points" aria-hidden="true">
        <i></i><i></i><i></i></span>Claude réfléchit…</div>`);
    zone.value = "";
    ajuster();
    zone.disabled = bouton.disabled = true;
    enBas();
    try {
      const r = await api.post("/api/assistant/messages", { texte });
      fil.querySelector(".cl-attente")?.remove();
      provisoire?.remove();
      fil.insertAdjacentHTML("beforeend", r.messages.map(bulle).join(""));
      nouvelle.hidden = false;
    } catch (e) {
      fil.querySelector(".cl-attente")?.remove();
      provisoire?.remove();
      fil.insertAdjacentHTML("beforeend", `<div class="cl-msg erreur" role="alert">${icone("warning")}<span>${
        echapper(e.message)}</span></div>`);
      zone.value = texte;   // la question n'est pas perdue
      ajuster();
    } finally {
      zone.disabled = bouton.disabled = false;
      if (corps.isConnected) zone.focus();
      enBas();
    }
  }

  formulaire.addEventListener("submit", (ev) => { ev.preventDefault(); envoyer(zone.value); });
  zone.addEventListener("input", ajuster);
  zone.addEventListener("keydown", (ev) => {
    if (ev.key === "Enter" && !ev.shiftKey && !ev.isComposing) { ev.preventDefault(); envoyer(zone.value); }
  });
  fil.addEventListener("click", (ev) => {
    const s = ev.target.closest("[data-suggestion]");
    if (s) envoyer(s.dataset.suggestion);
    if (ev.target.closest("[data-action=desktop]")) ouvrirClaudeDesktop();
  });
  nouvelle.addEventListener("click", async () => {
    if (!window.confirm("Effacer cette conversation et en commencer une nouvelle ?")) return;
    try {
      await api.del("/api/assistant/messages");
      await afficher(corps);
    } catch (e) {
      api.toast(e.message, "erreur");
    }
  });
}

enregistrer({
  id: "assistant", titre: "Demander à Claude", page: "tableau-de-bord", largeur: "pleine", classe: "cl-carte",
  indice: "Une messagerie pour poser tes questions à Claude sur vos finances.",
  afficher,
});

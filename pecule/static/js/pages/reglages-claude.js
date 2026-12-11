// Réglages → Claude : relier Pécule à Claude Desktop (ou l'en retirer). Claude lit alors les données de Pécule,
// sans rien pouvoir modifier, sauf écrire l'analyse du bilan du mois. Depuis le PC seulement (Claude Desktop y est installé), jamais en démonstration.
import * as api from "../api.js";
import { echapper } from "../format.js";
import { icone } from "../icones.js";

export const SECTION_CLAUDE = {
  id: "claude", titre: "Claude", resume: "Poser tes questions à Claude Desktop", icone: "chat", afficher: claude,
};

const EXEMPLES = [
  "Combien avons-nous dépensé en courses ce trimestre, par rapport à l'an dernier ?",
  "Quelles catégories ont le plus augmenté cette année ?",
  "Est-ce qu'on tient la règle 50/30/20 ?",
];

function ligne(fait, texte, detail = "") {
  return `<li class="tel-etape${fait ? " fait" : ""}"><span class="tel-puce">${fait ? icone("check") : ""}</span>
      <span><b>${texte}</b>${detail ? `<small>${detail}</small>` : ""}</span></li>`;
}

function actions(etat) {
  if (etat.demo) {
    return `<button class="btn btn-primary" type="button" data-action="relier" disabled>${icone("chat")}Relier à Claude Desktop</button>
      <p class="tel-note">En démonstration, Pécule ne touche pas à Claude Desktop.</p>`;
  }
  if (!etat.local) {
    return `<p class="tel-ailleurs">${icone("info")}<span>À faire depuis le PC, où Pécule et Claude Desktop sont
      installés.</span></p>`;
  }
  if (etat.config_invalide) return "";
  return etat.relie
    ? `<button class="btn btn-ghost btn-danger" type="button" data-action="retirer">${icone("trash")}Retirer de Claude Desktop</button>`
    : `<button class="btn btn-primary" type="button" data-action="relier"${etat.installe ? "" : " disabled"}>
        ${icone("chat")}Relier à Claude Desktop</button>`;
}

async function claude(boite, parametres) {
  let etat;
  try {
    etat = await api.get("/api/claude");
  } catch (e) {
    boite.innerHTML = `<p class="im-erreur">${icone("warning")}<span>${echapper(e.message)}</span></p>`;
    return;
  }
  const installe = etat.installe
    ? ligne(true, "Claude Desktop est installé")
    : ligne(false, "Claude Desktop n'est pas installé", "Installe-le depuis claude.ai, ouvre-le une fois, puis reviens ici.");
  const relie = etat.relie
    ? ligne(true, "Pécule est relié", "Claude Desktop lance le connecteur de Pécule à son ouverture.")
    : ligne(false, "Pécule n'est pas encore relié");
  boite.innerHTML = `<p class="st-intro">Relié à Claude Desktop, Pécule répond aux questions que tu poses à Claude sur vos
      finances&nbsp;: il lit le journal, la prévision et les analyses, <b>sans rien pouvoir modifier, sauf écrire l'analyse
      du bilan du mois</b> (page Bilan).</p>
    <section class="card tel-carte${etat.relie ? " tel-ouvert" : ""}" id="cl-etat">
      <h3>${icone("chat")}Claude Desktop</h3>
      <ul class="tel-etapes">${installe}${relie}</ul>
      ${etat.config_invalide ? `<p class="im-erreur" role="alert">${icone("warning")}<span>Le fichier de configuration de
        Claude Desktop n'est pas un JSON valide : Pécule n'y touche pas. Corrige-le (ou supprime-le), puis reviens ici.<br>
        <code>${echapper(etat.chemin)}</code></span></p>` : ""}
      <div class="inline-actions" id="cl-actions">${actions(etat)}</div>
    </section>
    <section class="card tel-carte">
      <h3>${icone("info")}Bon à savoir</h3>
      <p class="tel-note"><b>Claude lit tes données pour répondre : ce qu'il lit part dans la conversation.</b>
        Il ne lit que ce que sa question demande ; les montants lui arrivent en centimes et il les écrit en euros.</p>
      <p class="tel-note">Pour essayer, demande-lui par exemple :</p>
      <ul class="cl-exemples">${EXEMPLES.map((q) => `<li>« ${echapper(q)} »</li>`).join("")}</ul>
    </section>`;

  boite.querySelectorAll("#cl-actions [data-action]").forEach((bouton) => bouton.addEventListener("click", async () => {
    const action = bouton.dataset.action;
    bouton.disabled = true;
    const envoyer = (fermer) => api.post("/api/claude", { action, fermer });
    try {
      try {
        await envoyer(false);
      } catch (e) {
        // Claude Desktop réécrit sa configuration en se fermant : il doit être fermé pendant la modification
        if (e.statut !== 409 || !window.confirm("Claude Desktop est ouvert : le fermer et continuer ?")) throw e;
        await envoyer(true);
      }
      api.toast(action === "relier"
        ? "Pécule est relié : ouvre Claude Desktop et pose ta question."
        : "Pécule est retiré de Claude Desktop.", "ok");
    } catch (e) {
      if (e.statut !== 409) api.toast(e.message, "erreur");
    }
    await claude(boite, parametres);
  }));
}

// Réglages → Claude : Claude dans Pécule (0.9.3 : la clé d'API, le modèle de la messagerie du Tableau de bord, la
// fréquence de l'analyse du bilan), puis relier Pécule à Claude Desktop (ou l'en retirer). Claude lit alors les données
// de Pécule, sans rien pouvoir modifier, sauf écrire l'analyse du bilan du mois. Desktop : depuis le PC seulement,
// jamais en démonstration.
import * as api from "../api.js";
import { echapper } from "../format.js";
import { icone } from "../icones.js";

export const SECTION_CLAUDE = {
  id: "claude", titre: "Claude", resume: "Messagerie, modèle, analyse du bilan, Claude Desktop", icone: "chat", afficher: claude,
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

const MODES = [
  ["jamais", "Jamais d'elle-même", "Tu la demandes quand tu veux (bouton ci-dessous, ou à Claude dans la messagerie)."],
  ["import", "Dès qu'un mois complet est importé", "Pécule la fait juste après l'import du relevé qui termine le mois."],
  ["mois", "Chaque mois, à partir du jour choisi", "Pour le dernier mois complet, s'il n'a pas encore d'analyse."],
];

function dateEnMots(iso) {
  return iso ? `${iso.slice(8, 10)}/${iso.slice(5, 7)}/${iso.slice(0, 4)} à ${iso.slice(11, 16)}` : "";
}

function carteCle(a) {
  const c = a.cle;
  const etat = c.configuree
    ? ligne(true, `Clé enregistrée (…${echapper(c.fin)})`, c.source === "environnement"
      ? "Lue dans la variable d'environnement ANTHROPIC_API_KEY." : "Rangée sur ce PC, hors de la base : elle ne part pas dans les sauvegardes.")
    : ligne(false, "Pas encore de clé d'API", "Crée-la sur console.anthropic.com → API Keys, puis colle-la ici.");
  const saisie = !a.local
    ? `<p class="tel-ailleurs">${icone("info")}<span>La clé se règle depuis le PC où Pécule est installé.</span></p>`
    : `<form class="cl-cle-ligne" id="cl-cle">
        <input type="password" name="cle" autocomplete="off" spellcheck="false" placeholder="sk-ant-…" aria-label="Clé d'API Claude">
        <button class="btn btn-primary" type="submit">${c.configuree ? "Remplacer" : "Enregistrer"}</button>
        ${c.configuree && c.source === "fichier" ? `<button class="btn btn-ghost btn-danger" type="button" data-action="oublier">
          ${icone("trash")}Retirer</button>` : ""}
      </form>`;
  return `<ul class="tel-etapes">${etat}</ul>${saisie}
    <p class="tel-note">L'usage de l'API est facturé par Anthropic sur ce compte, à part d'un abonnement Claude : quelques
      centimes par question en général, selon le modèle.</p>`;
}

function cartePecule(a) {
  return `<section class="card tel-carte tel-ouvert" id="cl-pecule">
      <h3>${icone("chat")}Claude dans Pécule</h3>
      <p class="tel-note">La tuile <b>Demander à Claude</b>, en tête du Tableau de bord : une messagerie pour poser tes
        questions sur votre épargne, vos revenus, vos dépenses, vos imports… Chaque personne a sa conversation.</p>
      ${carteCle(a)}
      <h4>Modèle</h4>
      <div class="cl-modeles" role="radiogroup" aria-label="Modèle de Claude">${a.modeles.map((m) => `<label>
        <input type="radio" name="modele" value="${m.id}"${m.id === a.modele ? " checked" : ""}>
        <b>${echapper(m.nom)}</b><small>${echapper(m.detail)} · ${echapper(m.prix)}</small></label>`).join("")}</div>
      <h4>Analyse du bilan du mois</h4>
      <p class="tel-note">Claude écrit l'analyse du dernier mois complet ; elle s'affiche en tête de la page Bilan, pour
        les deux personnes du foyer. Elle complète la messagerie.</p>
      <div class="cl-analyse" role="radiogroup" aria-label="Quand faire l'analyse">${MODES.map(([id, titre, detail]) => `<label>
        <input type="radio" name="mode" value="${id}"${id === a.analyse.mode ? " checked" : ""}>
        <span><b>${titre}</b>${id === "mois" ? ` — le <input type="number" name="jour" min="1" max="28" value="${a.analyse.jour}"
          aria-label="Jour du mois"> du mois` : ""}<br><small>${detail}</small></span></label>`).join("")}</div>
      ${a.analyse.erreur ? `<p class="im-erreur" role="alert">${icone("warning")}<span>Dernier essai le ${
  dateEnMots(a.analyse.essai_le)} : ${echapper(a.analyse.erreur)} Pécule réessaiera dans quelques heures.</span></p>` : ""}
      <div class="inline-actions"><button class="btn" type="button" data-action="analyser"${a.cle.configuree ? "" : " disabled"}>
        ${icone("chart")}Faire l'analyse maintenant</button></div>
    </section>`;
}

function brancherPecule(boite, parametres) {
  const carte = boite.querySelector("#cl-pecule");
  const regler = async (corps, message) => {
    try {
      await api.put("/api/assistant/reglages", corps);
      api.toast(message, "ok");
    } catch (e) {
      api.toast(e.message, "erreur");
      await claude(boite, parametres);
    }
  };
  carte.querySelectorAll("input[name=modele]").forEach((r) => r.addEventListener("change", () =>
    regler({ modele: r.value }, `La messagerie utilise maintenant ${r.closest("label").querySelector("b").textContent}.`)));
  carte.querySelectorAll("input[name=mode]").forEach((r) => r.addEventListener("change", () =>
    regler({ mode: r.value }, "Fréquence de l'analyse enregistrée.")));
  carte.querySelector("input[name=jour]")?.addEventListener("change", (ev) => {
    const jour = Number(ev.target.value);
    if (!Number.isInteger(jour) || jour < 1 || jour > 28) { api.toast("Choisis un jour du 1er au 28.", "erreur"); return; }
    regler({ jour, mode: "mois" }, `L'analyse se fera chaque mois à partir du ${jour === 1 ? "1er" : jour}.`);
    carte.querySelector("input[name=mode][value=mois]").checked = true;
  });
  carte.querySelector("#cl-cle")?.addEventListener("submit", async (ev) => {
    ev.preventDefault();
    const champ = ev.target.querySelector("input[name=cle]");
    try {
      await api.put("/api/assistant/cle", { cle: champ.value });
      champ.value = "";
      api.toast("Clé enregistrée : pose ta question dans le Tableau de bord.", "ok");
      await claude(boite, parametres);
    } catch (e) {
      api.toast(e.message, "erreur");
    }
  });
  carte.querySelector("[data-action=oublier]")?.addEventListener("click", async () => {
    if (!window.confirm("Retirer la clé d'API de ce PC ? La messagerie ne pourra plus interroger Claude.")) return;
    try {
      await api.del("/api/assistant/cle");
      await claude(boite, parametres);
    } catch (e) {
      api.toast(e.message, "erreur");
    }
  });
  carte.querySelector("[data-action=analyser]").addEventListener("click", async (ev) => {
    const bouton = ev.currentTarget;
    bouton.disabled = true;
    bouton.lastChild.textContent = "Claude écrit l'analyse…";
    try {
      const r = await api.post("/api/assistant/analyse", {});
      api.toast(`L'analyse de ${r.mois} est en tête de la page Bilan.`, "ok");
    } catch (e) {
      api.toast(e.message, "erreur");
    }
    if (bouton.isConnected) { bouton.disabled = false; bouton.lastChild.textContent = "Faire l'analyse maintenant"; }
  });
}

async function claude(boite, parametres) {
  let etat;
  let a;
  try {
    [etat, a] = await Promise.all([api.get("/api/claude"), api.get("/api/assistant")]);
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
  boite.innerHTML = `${cartePecule(a)}
    <p class="st-intro">Relié à Claude Desktop, Pécule répond aux questions que tu poses à Claude sur vos
      finances&nbsp;: il lit le journal, la prévision et les analyses, <b>sans rien pouvoir modifier, sauf écrire l'analyse
      du bilan du mois</b> (page Bilan).</p>
    <section class="card tel-carte${etat.relie ? " tel-ouvert" : ""}" id="cl-etat">
      <h3>${icone("chat")}Claude Desktop</h3>
      <ul class="tel-etapes">${installe}${relie}</ul>
      ${etat.config_invalide ? `<p class="im-erreur" role="alert">${icone("warning")}<span>Le fichier de configuration de
        Claude Desktop n'est pas un JSON valide : Pécule n'y touche pas. Corrige-le (ou supprime-le), puis reviens ici.<br>
        <code>${echapper(etat.chemin)}</code></span></p>` : ""}
      <div class="inline-actions" id="cl-actions">${actions(etat)}</div>
      <label class="cl-coche"><input type="checkbox" id="cl-raccourci"${
  parametres.moi?.preferences?.raccourci_claude === "non" ? "" : " checked"}>
        <span><b>Afficher le raccourci Claude Desktop</b> à côté du titre Pécule, en haut à gauche<br><small>Un clic
        ouvre Claude Desktop, sur le PC où il est installé.</small></span></label>
    </section>
    <section class="card tel-carte">
      <h3>${icone("info")}Bon à savoir</h3>
      <p class="tel-note"><b>Claude lit tes données pour répondre : ce qu'il lit part dans la conversation.</b>
        Il ne lit que ce que sa question demande ; les montants lui arrivent en centimes et il les écrit en euros.</p>
      <p class="tel-note">Pour essayer, demande-lui par exemple :</p>
      <ul class="cl-exemples">${EXEMPLES.map((q) => `<li>« ${echapper(q)} »</li>`).join("")}</ul>
    </section>`;

  brancherPecule(boite, parametres);
  boite.querySelector("#cl-raccourci").addEventListener("change", async (ev) => {
    try {
      await parametres.app.definirPreference("raccourci_claude", ev.target.checked ? "oui" : "non");
      api.toast(ev.target.checked ? "Le raccourci Claude Desktop est affiché." : "Le raccourci Claude Desktop est masqué.", "ok");
    } catch (e) {
      ev.target.checked = !ev.target.checked;
      api.toast(e.message, "erreur");
    }
  });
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

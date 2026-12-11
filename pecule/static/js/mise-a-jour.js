// L'alerte « Une nouvelle version est disponible ! » (reprise de Foulée), dans le bandeau en haut à droite : le
// serveur ne demande à GitHub que toutes les 3 heures, l'interface redemande toutes les 30 minutes et au retour sur
// l'onglet. Un clic ouvre une fenêtre : la version, sa date, ses nouveautés, et « Installer maintenant » (sur le PC où
// Pécule est installé ; ailleurs, la fenêtre dit où le faire). L'installation est celle de Réglages → Mises à jour.
import * as api from "./api.js";
import { echapper, MOIS } from "./format.js";
import { icone } from "./icones.js";

const DEMANDER_TOUS_LES = 30 * 60 * 1000;
const REGLAGES = "#/reglages?section=mises-a-jour";
const attendre = (ms) => new Promise((r) => setTimeout(r, ms));

let zone = null;
let derniere = null;
let demandeeLe = 0;
let installation = false;

/** Attend que Pécule, relancé par l'installateur, réponde de nouveau ; puis recharge la page. */
export async function attendreLeRetour(tant = () => true) {
  await attendre(4000);
  const limite = Date.now() + 3 * 60 * 1000;
  while (Date.now() < limite && tant()) {
    try {
      await api.get("/api/moi");
      window.location.reload();
      return;
    } catch { await attendre(2000); }
  }
}

/** Démarre l'alerte dans `boite` : une première demande, puis toutes les 30 minutes et au retour sur l'onglet. */
export function demarrerAlerte(boite) {
  zone = boite;
  rafraichirAlerte();
  setInterval(rafraichirAlerte, DEMANDER_TOUS_LES);
  document.addEventListener("visibilitychange", () => {
    if (document.visibilityState === "visible" && Date.now() - demandeeLe > DEMANDER_TOUS_LES) rafraichirAlerte();
  });
}

/** Redemande l'état (après une vérification ou un changement de canal dans les Réglages). */
export async function rafraichirAlerte() {
  if (!zone) return;
  demandeeLe = Date.now();
  try {
    derniere = await api.get("/api/mises-a-jour/alerte");
  } catch {
    return;   // Pécule occupé : l'alerte attendra la prochaine fois
  }
  peindre();
}

function peindre() {
  if (!derniere?.nouvelle) {
    zone.hidden = true;
    zone.innerHTML = "";
    return;
  }
  zone.hidden = false;
  zone.innerHTML = `<button class="mj-pastille" type="button" aria-haspopup="dialog"
      title="Pécule ${echapper(derniere.version)}${derniere.beta ? " (bêta)" : ""} : voir les nouveautés et installer">
    <span class="mj-point" aria-hidden="true"></span>${icone("download")}<span>Une nouvelle version est disponible !</span></button>`;
  zone.querySelector("button").addEventListener("click", ouvrir);
}

function dateLongue(iso) {
  const [a, m, j] = (iso || "").split("-").map(Number);
  return a && m && j ? `${j === 1 ? "1er" : j} ${MOIS[m - 1]} ${a}` : "";
}

function dialogue() {
  let d = document.querySelector("#mj-dialogue");
  if (!d) {
    d = document.createElement("dialog");
    d.className = "ma-dialogue mj-dialogue";
    d.id = "mj-dialogue";
    d.setAttribute("aria-labelledby", "mj-titre");
    // Échap ne ferme pas la fenêtre pendant l'installation
    d.addEventListener("cancel", (ev) => { if (installation) ev.preventDefault(); });
    document.body.append(d);
  }
  return d;
}

function ouvrir() {
  const info = derniere;
  if (!info?.nouvelle) return;
  const d = dialogue();
  const date = dateLongue(info.publiee_le);
  let action;
  if (info.peut_installer) {
    action = `<p class="tel-note">Une sauvegarde est faite d'abord ; Pécule se ferme une minute environ, s'installe et
      se relance tout seul. Tes données et tes réglages sont conservés.</p>`;
  } else if (info.mode !== "exe") {
    action = `<p class="tel-note">Pécule tourne depuis le code source : mets-le à jour avec <code>git pull</code>.</p>`;
  } else {
    action = `<p class="tel-note">La mise à jour s'installe depuis le PC où Pécule est installé : ouvre Pécule sur ce
      PC, puis clique sur l'alerte.</p>`;
  }
  d.innerHTML = `<div class="mj-fenetre">
      <h2 id="mj-titre">${icone("download")}Pécule ${echapper(info.version)} est disponible${info.beta ? ' <span class="mj-beta">bêta</span>' : ""}</h2>
      <p class="mj-sous-titre">Tu as la version ${echapper(info.installee)}${date ? ` · publiée le ${date}` : ""}</p>
      ${info.nouveautes.length ? `<p class="mj-lead">Les nouveautés</p>
        <ul class="mj-nouveautes">${info.nouveautes.map((n) => `<li>${echapper(n)}</li>`).join("")}</ul>` : ""}
      ${action}
      <p class="mj-progression" role="status" aria-live="polite" hidden></p>
      <div class="inline-actions">
        <button type="button" class="btn btn-ghost" data-mj="plus-tard">Plus tard</button>
        <a class="btn btn-ghost" href="${REGLAGES}" data-mj="reglages">Voir dans les Réglages</a>
        ${info.peut_installer ? `<button type="button" class="btn btn-primary" data-mj="installer">${icone("download")}Installer maintenant</button>` : ""}
      </div></div>`;
  d.querySelector("[data-mj=plus-tard]").addEventListener("click", () => d.close());
  d.querySelector("[data-mj=reglages]").addEventListener("click", () => d.close());
  d.querySelector("[data-mj=installer]")?.addEventListener("click", () => installer(d, info));
  d.showModal();
}

async function installer(d, info) {
  if (!confirm(`Installer Pécule ${info.version} maintenant ? Pécule se fermera une minute environ.`)) return;
  const progression = d.querySelector(".mj-progression");
  const boutons = d.querySelectorAll(".inline-actions [data-mj]");
  const dire = (texte, erreur = false) => {
    progression.hidden = false;
    progression.classList.toggle("mj-erreur", erreur);
    progression.innerHTML = erreur ? `${icone("warning")}<span>${echapper(texte)}</span>`
      : `<span class="mj-roue" aria-hidden="true"></span><span>${echapper(texte)}</span>`;
  };
  const occupe = (oui) => {
    installation = oui;
    boutons.forEach((b) => { b.toggleAttribute("disabled", oui); b.setAttribute("aria-disabled", String(oui)); });
  };
  occupe(true);
  dire("C'est parti…");
  try {
    await api.post("/api/mises-a-jour", { action: "installer" });
  } catch (err) {
    occupe(false);
    dire(err.message, true);
    return;
  }
  const limite = Date.now() + 20 * 60 * 1000;
  while (Date.now() < limite && d.isConnected) {
    await attendre(1000);
    let travail;
    try { travail = (await api.get("/api/mises-a-jour")).travail; } catch { continue; }
    if (!travail) continue;
    if (travail.statut === "erreur") {
      occupe(false);
      dire(travail.message, true);
      return;
    }
    if (travail.statut === "termine") {
      dire("Pécule se ferme, s'installe et se relance tout seul : cette page se rechargera d'elle-même (une minute environ).");
      await attendreLeRetour(() => d.isConnected);
      return;
    }
    dire(travail.message);
  }
}

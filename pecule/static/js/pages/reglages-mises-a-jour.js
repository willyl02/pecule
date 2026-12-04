// Réglages → Mises à jour : la version installée, le canal (stable ou bêta), vérifier, puis installer sur le PC.
// L'installation fait une sauvegarde, remplace le programme et relance Pécule : la page attend son retour.
import * as api from "../api.js";
import { echapper } from "../format.js";
import { icone } from "../icones.js";

export const SECTION_MISES_A_JOUR = {
  id: "mises-a-jour", titre: "Mises à jour", resume: "Version installée, canal stable ou bêta", icone: "download",
  afficher: misesAJour,
};

const SONDAGE = 1000;   // ms
const attendre = (ms) => new Promise((r) => setTimeout(r, ms));

function resultat(etat) {
  const t = etat.travail;
  if (!t) return "";
  if (t.statut === "en_cours" || t.statut === "termine") {
    return `<p class="mj-etat" role="status"><span class="mj-roue" aria-hidden="true"></span>${echapper(t.message)}</p>`;
  }
  if (t.statut === "erreur") {
    return `<p class="im-erreur" role="alert">${icone("warning")}<span>${echapper(t.message)}</span></p>`;
  }
  const nouveautes = t.retard && t.nouveautes?.length
    ? `<ul class="mj-nouveautes">${t.nouveautes.map((n) => `<li>${echapper(n)}</li>`).join("")}</ul>` : "";
  let installer = "";
  if (t.retard) {
    if (etat.mode !== "exe") {
      installer = `<p class="tel-note">Pécule tourne depuis le code source : mets-le à jour avec <code>git pull</code>.</p>`;
    } else if (!etat.ici) {
      installer = `<p class="tel-note">La mise à jour s'installe depuis le PC où Pécule est installé.</p>`;
    } else {
      installer = `<div class="inline-actions"><button class="btn btn-primary" type="button" data-installer>
          ${icone("download")}Installer la version ${echapper(t.disponible)}</button></div>
        <p class="tel-note">Une sauvegarde est faite d'abord ; Pécule se ferme, s'installe et se relance tout seul
          (moins d'une minute).</p>`;
    }
  }
  return `<div class="mj-resultat${t.retard ? " mj-dispo" : ""}" role="status">
      <p>${icone(t.retard ? "download" : "check")}<span>${echapper(t.message)}</span></p>${nouveautes}${installer}</div>`;
}

async function attendreLeRetour(boite) {
  // Pécule se ferme puis se relance : on attend qu'il réponde à nouveau, puis on recharge la page.
  await attendre(4000);
  const limite = Date.now() + 3 * 60 * 1000;
  while (Date.now() < limite && boite.isConnected) {
    try {
      await api.get("/api/moi");
      window.location.reload();
      return;
    } catch { await attendre(2000); }
  }
}

async function misesAJour(boite, parametres) {
  let etat;
  try {
    etat = await api.get("/api/mises-a-jour");
  } catch (e) {
    boite.innerHTML = `<p class="im-erreur">${icone("warning")}<span>${echapper(e.message)}</span></p>`;
    return;
  }
  const enCours = etat.travail?.statut === "en_cours";
  boite.innerHTML = `<p class="st-intro">Pécule vérifie sur GitHub s'il existe une version plus récente. Rien ne part de
      chez vous : la demande ne contient que le numéro de version.</p>
    <section class="card tel-carte">
      <h3>${icone("info")}Version installée : ${echapper(etat.installee)}</h3>
      <p class="tel-note">${etat.mode === "exe" ? "Installée par Pecule-Setup.exe." : "Lancée depuis le code source."}</p>
      <fieldset class="mj-canaux"><legend>Canal</legend>
        <label><input type="radio" name="mj-canal" value="stable"${etat.canal === "stable" ? " checked" : ""}>
          <span><b>Stable</b><small>Les versions éprouvées.</small></span></label>
        <label><input type="radio" name="mj-canal" value="beta"${etat.canal === "beta" ? " checked" : ""}>
          <span><b>Bêta</b><small>Les nouveautés plus tôt, avec un risque de défauts.</small></span></label>
      </fieldset>
      <div class="inline-actions"><button class="btn btn-ghost" type="button" data-verifier${enCours ? " disabled" : ""}>
        Vérifier maintenant</button></div>
      ${resultat(etat)}
    </section>`;

  boite.querySelectorAll("input[name=mj-canal]").forEach((r) => r.addEventListener("change", async () => {
    try {
      await api.put("/api/mises-a-jour", { canal: r.value });
      api.toast(r.value === "beta" ? "Canal bêta choisi." : "Canal stable choisi.", "ok");
    } catch (e) { api.toast(e.message, "erreur"); }
    await misesAJour(boite, parametres);
  }));
  const lancer = async (action) => {
    try {
      await api.post("/api/mises-a-jour", { action });
    } catch (e) { api.toast(e.message, "erreur"); }
    await misesAJour(boite, parametres);
  };
  boite.querySelector("[data-verifier]")?.addEventListener("click", () => lancer("verifier"));
  boite.querySelector("[data-installer]")?.addEventListener("click", (ev) => {
    ev.currentTarget.disabled = true;
    lancer("installer");
  });

  if (etat.travail?.statut === "termine") {
    attendreLeRetour(boite);
  } else if (enCours) {
    await attendre(SONDAGE);
    if (boite.isConnected) await misesAJour(boite, parametres);
  }
}

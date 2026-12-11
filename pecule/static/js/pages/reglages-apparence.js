// Réglages › Affichage › Apparence (lot 9) : un style pour le thème clair, un pour le sombre, prêts ou personnalisés.
// Un style personnalisé est vérifié par le serveur (/api/apparence/verifier) avant de pouvoir être enregistré.
import * as api from "../api.js";
import { baseDe, CHAMPS, jetons } from "../apparence.js";
import { echapper } from "../format.js";

const MODES = ["clair", "sombre"];
const LIBELLES = { page: "Fond de la page", surface: "Cartes", ink: "Texte", accent: "Accent" };
const PERSO = { id: "perso", libelle: "Personnalisé", indice: "Tes quatre couleurs, vérifiées pour rester lisibles." };

function lire(valeur) {
  try { return valeur ? JSON.parse(valeur) : {}; } catch (e) { return {}; }
}

/** Un petit écran : le fond, une carte avec deux traits de texte et un trait d'accent. */
function apercu(base, sombre) {
  const j = jetons(base, sombre);
  return `<span class="st-apercu" style="--ap-page:${j["--page"]};--ap-surface:${j["--surface"]};--ap-ink:${j["--ink"]};
    --ap-ink-2:${j["--ink-2"]};--ap-accent:${j["--accent"]};--ap-hair:${j["--hair"]}" aria-hidden="true"><span class="st-apercu-carte">
    <i class="st-apercu-texte"></i><i class="st-apercu-texte st-apercu-court"></i><i class="st-apercu-accent"></i></span></span>`;
}

export function apparence(boite, parametres) {
  const styles = parametres.moi.styles || { clair: [], sombre: [] };
  let courante = lire(parametres.moi.preferences?.apparence);
  const pecule = (mode) => styles[mode].find((s) => s.id === "pecule")?.base;
  const choisi = (mode) => courante[mode] || "pecule";

  // Les enregistrements partent l'un après l'autre, chacun sur le dernier choix : deux clics rapides (un style clair puis
  // un sombre) ne s'écrasent pas.
  let file = Promise.resolve();
  function enregistrer(changement) {
    const tour = file.then(async () => {
      const valeur = { ...courante, ...changement };
      await parametres.app.definirPreference("apparence", JSON.stringify(valeur));
      courante = valeur;
    });
    file = tour.catch(() => {});
    return tour;
  }

  function peindre(mode) {
    const liste = boite.querySelector(`#st-style-${mode}`);
    const persoBase = courante[`perso_${mode}`] || baseDe(courante, mode, styles) || pecule(mode);
    liste.innerHTML = [...styles[mode], { ...PERSO, base: persoBase }].map((s) => `<button type="button" data-style="${s.id}"
      aria-pressed="${choisi(mode) === s.id}">${apercu(s.base, mode === "sombre")}<span class="st-style-nom">${echapper(s.libelle)}</span>
      <span class="st-style-indice">${echapper(s.indice)}</span></button>`).join("");
  }

  function editer(mode) {
    const editeur = boite.querySelector(`#st-perso-${mode}`);
    const depart = { ...(courante[`perso_${mode}`] || baseDe(courante, mode, styles) || pecule(mode)) };
    editeur.hidden = false;
    editeur.innerHTML = `<div class="st-perso-couleurs">${CHAMPS.map((c) => `<label>${LIBELLES[c]}
        <input type="color" name="${c}" value="${depart[c]}"></label>`).join("")}</div>
      <div class="st-perso-apercu"></div>
      <ul class="st-problemes" aria-live="polite"></ul>
      <div class="st-perso-actions"><button type="button" class="btn btn-primary st-enregistrer" disabled>Enregistrer ce style</button>
        <button type="button" class="btn btn-ghost st-fermer">Fermer</button></div>`;
    const lue = () => Object.fromEntries(CHAMPS.map((c) => [c, editeur.querySelector(`input[name=${c}]`).value.toLowerCase()]));
    const bouton = editeur.querySelector(".st-enregistrer");
    let attente = null;
    let demande = 0;
    async function verifier() {
      const numero = ++demande;
      try {
        const { problemes } = await api.post("/api/apparence/verifier", { base: lue(), mode });
        if (numero !== demande) return;
        editeur.querySelector(".st-problemes").innerHTML = problemes.map((p) => `<li>${echapper(p)}</li>`).join("");
        bouton.disabled = problemes.length > 0;
      } catch (err) { api.toast(err.message, "erreur"); }
    }
    function changer() {
      editeur.querySelector(".st-perso-apercu").innerHTML = apercu(lue(), mode === "sombre");
      bouton.disabled = true;
      clearTimeout(attente);
      attente = setTimeout(verifier, 200);
    }
    editeur.addEventListener("input", changer);
    bouton.addEventListener("click", async () => {
      try {
        await enregistrer({ [mode]: "perso", [`perso_${mode}`]: lue() });
        peindre(mode);
        api.toast("Style personnalisé enregistré.", "ok");
      } catch (err) { api.toast(err.message, "erreur"); }
    });
    editeur.querySelector(".st-fermer").addEventListener("click", () => { editeur.hidden = true; editeur.innerHTML = ""; });
    editeur.querySelector(".st-perso-apercu").innerHTML = apercu(depart, mode === "sombre");
    verifier();
  }

  for (const mode of MODES) {
    peindre(mode);
    boite.querySelector(`#st-style-${mode}`).addEventListener("click", async (e) => {
      const bouton = e.target.closest("[data-style]");
      if (!bouton) return;
      if (bouton.dataset.style === "perso") { editer(mode); return; }
      try {
        await enregistrer({ [mode]: bouton.dataset.style });
        const editeur = boite.querySelector(`#st-perso-${mode}`);
        editeur.hidden = true;
        editeur.innerHTML = "";
        peindre(mode);
      } catch (err) { api.toast(err.message, "erreur"); }
    });
  }
}

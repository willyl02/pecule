// Réglages → Sauvegardes : dossier et nombre conservé, sauvegarder maintenant, liste, restauration
// (une sauvegarde du dossier ou un fichier choisi sur l'appareil), avec son contenu montré avant de confirmer.
import * as api from "../api.js";
import { dateCourte, echapper } from "../format.js";
import { icone } from "../icones.js";

export const SECTION_SAUVEGARDES = {
  id: "sauvegardes", titre: "Sauvegardes", resume: "Copies de la base, restauration", icone: "archive", afficher: sauvegardes,
};

const MOTIFS = {
  quotidienne: "Quotidienne", manuelle: "À la demande", "avant-restauration": "Avant une restauration",
  "avant-import": "Avant un import", "avant-reprise": "Avant la reprise", "avant-mise-a-jour": "Avant une mise à jour",
};

const motif = (m) => MOTIFS[m] || m.replace(/-/g, " ");
const heure = (iso) => (iso ? `${dateCourte(iso)} à ${iso.slice(11, 16).replace(":", " h ")}` : "date inconnue");
function taille(octets) {
  if (octets < 1024 * 1024) return `${Math.max(1, Math.round(octets / 1024))} Ko`;
  return `${(octets / 1024 / 1024).toLocaleString("fr-FR", { maximumFractionDigits: 1 })} Mo`;
}

async function sauvegardes(boite) {
  boite.innerHTML = `<p class="st-intro">Pécule copie sa base <b>avant chaque import, reprise, restauration et mise à
      jour</b>, et une fois par jour d'utilisation. Choisis un dossier lui-même sauvegardé (OneDrive, disque externe…) :
      c'est aussi par là qu'on repart après une réinstallation.</p>
    <form class="card sv-reglages" id="sv-reglages">
      <label class="field sv-dossier"><span>Dossier des sauvegardes</span><input type="text" name="dossier" required spellcheck="false">
        <small>Le chemin complet d'un dossier du PC.</small></label>
      <label class="field"><span>Sauvegardes conservées</span><input type="number" name="conservees" min="1" max="365" required>
        <small>Les plus anciennes sont effacées.</small></label>
      <div class="inline-actions"><button class="btn btn-primary" type="submit">Enregistrer</button></div>
    </form>
    <div class="inline-actions sv-actions">
      <button class="btn" type="button" id="sv-maintenant">${icone("archive")}Sauvegarder maintenant</button>
      <label class="btn btn-ghost sv-fichier">${icone("upload")}Restaurer depuis un fichier…
        <input type="file" accept=".db,application/octet-stream" hidden></label>
    </div>
    <div id="sv-confirmer"></div>
    <div class="sv-liste" id="sv-liste" aria-live="polite"></div>`;

  const formulaire = boite.querySelector("#sv-reglages");
  const liste = boite.querySelector("#sv-liste");
  const confirmer = boite.querySelector("#sv-confirmer");

  const peindre = (etat) => {
    formulaire.dossier.value = etat.dossier;
    formulaire.conservees.value = etat.conservees;
    liste.innerHTML = etat.liste.length ? etat.liste.map((s) => `
      <div class="sv-ligne">
        <span class="sv-quand"><b>${heure(s.date)}</b><small>${echapper(motif(s.motif))}</small></span>
        <span class="sv-taille">${taille(s.taille)}</span>
        <button class="btn btn-ghost" type="button" data-nom="${echapper(s.nom)}">Restaurer…</button>
      </div>`).join("")
      : `<p class="cl-vide sv-vide">Aucune sauvegarde dans ce dossier pour l'instant.</p>`;
  };
  const recharger = async () => peindre(await api.get("/api/sauvegardes"));

  const proposer = async (envoi, nomAffiche) => {
    confirmer.innerHTML = "";
    let d;
    try {
      d = await api.envoyer("/api/sauvegardes/decrire", envoi());
    } catch (e) { api.toast(e.message, "erreur"); return; }
    confirmer.innerHTML = `<div class="card sv-confirmation" role="alertdialog" aria-labelledby="sv-titre">
        <h3 id="sv-titre">${icone("warning")}Restaurer «&nbsp;${echapper(nomAffiche)}&nbsp;»&nbsp;?</h3>
        <p>Sauvegarde du <b>${heure(d.date)}</b> : <b>${d.operations.toLocaleString("fr-FR")}</b> opération${d.operations > 1 ? "s" : ""}${
          d.derniere_date ? `, la dernière le <b>${dateCourte(d.derniere_date)}</b>` : ""}.</p>
        <p>Toutes les données actuelles seront remplacées par celles-ci, pour les deux personnes. Pécule sauvegarde
          d'abord l'état actuel : on peut revenir en arrière en restaurant la copie «&nbsp;Avant une restauration&nbsp;».</p>
        <div class="inline-actions"><button class="btn btn-primary" type="button" data-oui>Restaurer</button>
          <button class="btn btn-ghost" type="button" data-non>Annuler</button></div>
      </div>`;
    confirmer.scrollIntoView({ block: "nearest", behavior: "smooth" });
    confirmer.querySelector("[data-non]").addEventListener("click", () => { confirmer.innerHTML = ""; });
    const oui = confirmer.querySelector("[data-oui]");
    oui.focus();
    oui.addEventListener("click", async () => {
      oui.disabled = true;
      oui.textContent = "Restauration…";
      try {
        const r = await api.envoyer("/api/sauvegardes/restaurer", envoi());
        api.toast(`Sauvegarde restaurée : ${r.operations.toLocaleString("fr-FR")} opérations.`, "ok");
        setTimeout(() => location.reload(), 900);
      } catch (e) {
        api.toast(e.message, "erreur");
        oui.disabled = false;
        oui.textContent = "Restaurer";
      }
    });
  };

  formulaire.addEventListener("submit", async (e) => {
    e.preventDefault();
    try {
      peindre(await api.patch("/api/sauvegardes/reglages",
        { dossier: formulaire.dossier.value.trim(), conservees: Number(formulaire.conservees.value) }));
      api.toast("Réglages des sauvegardes enregistrés.", "ok");
    } catch (err) { api.toast(err.message, "erreur"); }
  });
  const maintenant = boite.querySelector("#sv-maintenant");
  maintenant.addEventListener("click", async () => {
    maintenant.disabled = true;
    try {
      await api.post("/api/sauvegardes");
      await recharger();
      api.toast("Sauvegarde faite.", "ok");
    } catch (err) { api.toast(err.message, "erreur"); }
    maintenant.disabled = false;
  });
  liste.addEventListener("click", (e) => {
    const bouton = e.target.closest("button[data-nom]");
    if (!bouton) return;
    const nom = bouton.dataset.nom;
    proposer(() => { const f = new FormData(); f.append("nom", nom); return f; },
      bouton.closest(".sv-ligne").querySelector("b").textContent);
  });
  const fichier = boite.querySelector(".sv-fichier input");
  fichier.addEventListener("change", () => {
    const choisi = fichier.files[0];
    if (!choisi) return;
    proposer(() => { const f = new FormData(); f.append("fichier", choisi, choisi.name); return f; }, choisi.name);
    fichier.value = "";
  });
  await recharger();
}

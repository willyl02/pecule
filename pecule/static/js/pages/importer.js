// Importer : déposer les relevés (compte, cartes, PayPal), voir ce que Pécule va ajouter, importer, lire le rapport ;
// le journal des imports dessous. Les PDF (factures, avis) déposés ici sont lus à part (lot 8).
import * as api from "../api.js";
import * as documents from "../documents.js";
import { dateCourte, echapper, euros } from "../format.js";
import { icone } from "../icones.js";
import { montrerResume } from "../resume-import.js";

const pluriel = (n, mot, pl = `${mot}s`) => `${n.toLocaleString("fr-FR")} ${n > 1 ? pl : mot}`;
const echec = (err) => api.toast(err.message, "erreur");

/** « 2026-04-05 » moins n jours, en « 2026-04-01 ». */
function joursAvant(iso, n) {
  const [a, m, j] = iso.split("-").map(Number);
  return new Date(Date.UTC(a, m - 1, j - n)).toISOString().slice(0, 10);
}

function badgeCouverture(f) {
  // PayPal : la période se lit dans les transactions (un mois sans achat ressemblerait à un trou) ; les doublons
  // se repèrent au numéro de transaction
  if (f.genre === "paypal") {
    return f.statut === "PREMIER" ? `<span class="im-badge">Premier relevé PayPal</span>`
      : `<span class="im-badge bon">${icone("check")}Transactions déjà connues ignorées</span>`;
  }
  if (f.genre === "livret") return `<span class="im-badge bon">${icone("piggy")}Va sur le livret, pas au journal</span>`;
  switch (f.statut) {
    case "PREMIER": return `<span class="im-badge">Premier relevé de cette source</span>`;
    case "CONTIGU": return `<span class="im-badge bon">${icone("check")}Fait suite au précédent</span>`;
    case "JOINTIF": return `<span class="im-badge bon">${icone("check")}Reprend le dernier jour chargé</span>`;
    case "RECOUVREMENT": return `<span class="im-badge">${pluriel(f.jours, "jour")} déjà chargé${f.jours > 1 ? "s" : ""} : les lignes connues sont ignorées</span>`;
    case "TROU": return `<span class="im-badge trou">${icone("warning")}<span>${pluriel(f.jours, "jour")} manquant${f.jours > 1 ? "s" : ""} : retélécharge à partir du ${dateCourte(joursAvant(f.debut, f.jours))}</span></span>`;
    default: return "";
  }
}

function carteFichier(f) {
  if (f.erreur && !f.genre) {
    return `<li class="im-fichier erreur"><div class="im-titre">${icone("warning")}<b>${echapper(f.nom)}</b></div>
      <p class="im-erreur">${echapper(f.erreur)}</p></li>`;
  }
  const periode = `du ${dateCourte(f.debut)} au ${dateCourte(f.fin)}`;
  const quoi = f.genre === "paypal" ? "PayPal" : `${echapper(f.source)} → <b>${echapper(f.compte || "?")}</b>`;
  const details = f.erreur ? `<p class="im-erreur">${echapper(f.erreur)}</p>` : `
      <p class="im-chiffres"><b>${pluriel(f.nouvelles, "ligne nouvelle", "lignes nouvelles")}</b>${
        f.nouvelles ? ` (${euros(f.montant)}${f.genre === "paypal" ? " d'achats" : ""})` : ""}${
        f.connues ? ` · ${pluriel(f.connues, "déjà présente", "déjà présentes")}${f.connues_par_reference ? `, dont ${f.connues_par_reference} par référence` : ""}` : ""}${
        f.corrigees ? ` · ${pluriel(f.corrigees, "libellé de la banque corrigé", "libellés de la banque corrigés")}` : ""}${
        f.a_classer ? ` · <span class="im-a-classer">${f.a_classer} à classer</span>` : ""}</p>
      ${badgeCouverture(f)}`;
  return `<li class="im-fichier${f.erreur ? " erreur" : ""}${f.statut === "TROU" ? " trou" : ""}">
      <div class="im-titre">${icone(f.genre === "carte" ? "card" : f.genre === "paypal" ? "receipt" : "list")}<b>${echapper(f.nom)}</b></div>
      <p class="im-source">${quoi} · ${periode}</p>${details}</li>`;
}

function rapport(r) {
  const ajoutees = r.fichiers.reduce((s, f) => s + f.nouvelles, 0);
  const ecarts = r.ecarts.slice(0, 6).map((e) => `<li>Règlement du ${dateCourte(e.date)}, carte ${echapper(e.carte)} :
      ${euros(e.montant_releve)} prélevés pour ${euros(e.achats)} d'achats réglés ce jour-là</li>`).join("");
  const p = r.paypal;
  return `<div class="card im-rapport" role="status">
      <h2>${icone("check")}Import terminé : ${pluriel(ajoutees, "ligne ajoutée", "lignes ajoutées")}</h2>
      <ul class="im-points">
        ${r.fichiers.map((f) => `<li><b>${echapper(f.nom)}</b> : ${pluriel(f.nouvelles, "ligne")}${
          f.connues ? `, ${pluriel(f.connues, "déjà présente", "déjà présentes")}` : ""}${
          f.corrigees ? `, ${pluriel(f.corrigees, "libellé corrigé", "libellés corrigés")}` : ""}</li>`).join("")}
        <li>${r.neutralises ? `${pluriel(r.neutralises, "règlement de carte neutralisé", "règlements de carte neutralisés")} (hors budget : leurs achats y sont déjà)` : "Aucun nouveau règlement de carte à neutraliser"}</li>
        ${p.lignes ? `<li>PayPal : ${pluriel(p.appariees, "ligne bancaire retrouvée", "lignes bancaires retrouvées")} sur ${p.lignes}${
          p.classees ? `, ${pluriel(p.classees, "classée", "classées")} d'après le marchand` : ""}</li>` : ""}
        ${(r.anticipes || []).map((a) => `<li>${icone("check")}Remboursement anticipé retrouvé pour <a href="#/credits">${echapper(a.credit)}</a> :
          ${echapper(a.libelle)} le ${dateCourte(a.date)}, ${euros(a.montant)}${a.montant !== a.attendu ? ` (${euros(a.attendu)} prévus, le reste en indemnités)` : ""}</li>`).join("")}
        ${(r.virements || []).map((v) => `<li>${icone("check")}Virement retrouvé, <a href="#/comptes">${echapper(v.de)} vers ${echapper(v.vers)}</a> :
          ${echapper(v.libelle)} le ${dateCourte(v.date)}, ${euros(v.montant)}</li>`).join("")}
      </ul>
      ${ecarts ? `<div class="im-ecarts"><p>${icone("warning")}<b>À vérifier</b> : un règlement ne correspond pas à ses achats
          (détail de carte manquant, ou achats pas encore prélevés).</p><ul>${ecarts}</ul></div>` : ""}
      <p class="im-sauvegarde">Sauvegarde faite juste avant : <code>${echapper(r.sauvegarde)}</code></p>
      <div class="inline-actions"><a class="btn btn-primary" href="#/journal">Voir le journal</a>
        <a class="btn btn-ghost" href="#/journal?a_classer=true&annee=toutes">Lignes à classer</a></div>
    </div>`;
}

function journalDesImports(liste) {
  if (!liste.length) return `<p class="cl-vide">Aucun relevé importé pour l'instant.</p>`;
  return `<div class="im-journal">${liste.map((i) => `
      <div class="im-ligne">
        <span class="im-quand">${dateCourte(i.date_import)}<small>${echapper(i.personne || "Pécule")}</small></span>
        <span class="im-src"><b>${echapper(i.source)}</b><small>${i.debut ? `du ${dateCourte(i.debut)} au ${dateCourte(i.fin)}` : ""}</small></span>
        <span class="im-nb">${pluriel(i.lignes, "ligne")}<small>${euros(i.montant)}</small></span>
        <span class="im-rem">${echapper(i.remarque || "")}<small>${echapper(i.fichier || "")}</small></span>
      </div>`).join("")}</div>`;
}

const lireReleves = (fichiers) => api.faireLire("/api/imports/apercu", fichiers);

/** Fait lire les fichiers choisis ou déposés, relevés d'un côté et PDF de l'autre. L'envoi part tout de suite. */
function lancer(choisis) {
  const estPdf = (f) => f.type === "application/pdf" || /\.pdf$/i.test(f.name);
  const pdf = [...choisis].filter(estPdf), releves = [...choisis].filter((f) => !estPdf(f));
  return {
    nbPdf: pdf.length, documents: pdf.length ? documents.lirePdf(pdf) : null,
    nbReleves: releves.length, apercu: releves.length ? lireReleves(releves) : null,
  };
}

let enAttente = null;   // lecture lancée ailleurs (barre d'imports du Tableau de bord), montrée à l'ouverture de la page

/** Fait lire `fichiers`, puis ouvre la page Importer sur leur aperçu. La page ne change qu'une fois la lecture finie :
 * l'envoi se passe ainsi exactement comme depuis la page Importer. À appeler dans l'événement du choix ou du dépôt. */
export async function importer(fichiers) {
  const lecture = lancer(fichiers);
  await Promise.allSettled([lecture.documents, lecture.apercu]);
  enAttente = lecture;
  if (location.hash.startsWith("#/importer")) dispatchEvent(new HashChangeEvent("hashchange"));
  else location.hash = "#/importer";
}

export async function afficher(conteneur, parametres) {
  conteneur.innerHTML = `<div class="head"><div><h1>Importer</h1>
      <p class="head-sub">Dépose les relevés du compte, des cartes et de PayPal (plusieurs à la fois) : Pécule montre
        d'abord ce qu'il va ajouter, puis importe après une sauvegarde. Une facture ou un avis en PDF est lu pour
        pré-remplir sa page.</p></div></div>
    <label class="im-depot" id="im-depot">
      <input type="file" multiple accept=".csv,text/csv,.pdf,application/pdf" hidden>
      ${icone("upload")}<b>Dépose tes relevés ici, ou clique pour les choisir</b>
      <small>Compte : <code>operations_numéro_JJMMAAAA_JJMMAAAA.csv</code> · Carte : <code>facturettes_NNNN_JJMMAAAA_JJMMAAAA.csv</code> ·
        PayPal : <code>Download.csv</code> · Factures d'eau, d'électricité, avis d'impôt : <code>.pdf</code></small>
    </label>
    <section id="im-documents" aria-live="polite"></section>
    <section id="im-apercu" aria-live="polite"></section>
    <div id="im-resume"></div>
    <div class="im-tete"><h2 class="im-h2">Journal des imports</h2><label id="im-rappel" hidden>Prévenir quand le journal a du retard
      <select aria-label="Prévenir quand le journal a du retard"></select></label></div>
    <div id="im-journal"></div>`;
  const depot = conteneur.querySelector("#im-depot");
  const choix = depot.querySelector("input");
  const zone = conteneur.querySelector("#im-apercu");
  const zonePdf = conteneur.querySelector("#im-documents");
  const journal = conteneur.querySelector("#im-journal");
  const resume = conteneur.querySelector("#im-resume");

  const rechargerJournal = async () => { journal.innerHTML = journalDesImports(await api.get("/api/imports")); };

  const montrer = (apercu) => {
    const enErreur = apercu.fichiers.some((f) => f.erreur);
    const nouvelles = apercu.fichiers.reduce((s, f) => s + (f.nouvelles || 0), 0);
    const trous = apercu.fichiers.filter((f) => f.statut === "TROU" && f.genre !== "paypal").length;
    zone.innerHTML = `<div class="card im-carte">
        <h2>Aperçu : ${pluriel(apercu.fichiers.length, "fichier")}</h2>
        <ul class="im-fichiers">${apercu.fichiers.map(carteFichier).join("")}</ul>
        ${enErreur ? `<p class="im-erreur">${icone("warning")}Un fichier est en erreur : rien ne sera importé. Corrige-le (ou retire-le), puis dépose à nouveau.</p>` : ""}
        ${trous && !enErreur ? `<p class="im-attention">${icone("warning")}Des jours manquent entre le dernier relevé chargé et celui-ci : ils ne seront jamais importés si tu continues.</p>` : ""}
        <div class="inline-actions">
          <button class="btn btn-primary" type="button" data-importer ${enErreur ? "disabled" : ""}>Importer ${pluriel(nouvelles, "ligne")}</button>
          <button class="btn btn-ghost" type="button" data-annuler>Annuler</button>
        </div></div>`;
    zone.querySelector("[data-annuler]").addEventListener("click", () => { zone.innerHTML = ""; });
    const bouton = zone.querySelector("[data-importer]");
    bouton.addEventListener("click", async () => {
      bouton.disabled = true;
      bouton.textContent = "Import…";
      try {
        const r = await api.post(`/api/imports/${encodeURIComponent(apercu.id)}/executer`);
        zone.innerHTML = rapport(r);
        await Promise.all([rechargerJournal(), parametres.app.rafraichirMoi(), montrerResume(resume)]);
      } catch (err) {
        echec(err);
        bouton.disabled = false;
        bouton.textContent = `Importer ${pluriel(nouvelles, "ligne")}`;
      }
    });
  };

  /** Attend une lecture dans sa zone, puis montre ce qu'elle rend ; si les fichiers ne sont pas partis, ils sont
   * gardés : « Réessayer » les renvoie avec `relire`. Venus d'une autre page (`insister`), ils sont d'abord renvoyés
   * d'ici, sans rien demander. */
  const suivre = async (ou, quoi, lecture, montrerLu, relire, insister = false) => {
    ou.innerHTML = `<p class="msg">Lecture de ${quoi}…</p>`;
    try {
      montrerLu(await lecture);
    } catch (err) {
      if (err.fichiers && insister) { suivre(ou, quoi, relire(err.fichiers), montrerLu, relire); return; }
      ou.innerHTML = "";
      if (!err.fichiers) { echec(err); return; }
      const plusieurs = err.fichiers.length > 1;
      const conseil = err.illisible
        ? `Un autre programme (antivirus, synchronisation…) ${plusieurs ? "tient encore l'un d'eux" : "le tient encore"}, ou il a changé sur le disque. Clique sur «&nbsp;Réessayer&nbsp;» ; si ça ne suffit pas, choisis-${plusieurs ? "les" : "le"} à nouveau.`
        : `${plusieurs ? "Ils sont gardés" : "Il est gardé"} en mémoire : vérifie que Pécule est toujours ouvert, puis clique sur «&nbsp;Réessayer&nbsp;».`;
      ou.innerHTML = `<div class="card im-pas-partis" role="alert">
          <p class="im-erreur">${icone("warning")}<b>${echapper(err.message)}</b></p>
          <p>${conseil}</p>
          <div class="inline-actions"><button class="btn btn-primary" type="button" data-reessayer>Réessayer</button>
            <button class="btn btn-ghost" type="button" data-rechoisir>${plusieurs ? "Les" : "Le"} choisir à nouveau</button></div></div>`;
      ou.querySelector("[data-reessayer]").addEventListener("click",
        () => suivre(ou, quoi, relire(err.fichiers), montrerLu, relire));
      ou.querySelector("[data-rechoisir]").addEventListener("click", () => choix.click());
    }
  };

  const montrerLecture = ({ nbPdf, documents: pdf, nbReleves, apercu }, insister) => {
    if (nbPdf) suivre(zonePdf, pluriel(nbPdf, "PDF", "PDF"), pdf, (lus) => documents.montrer(zonePdf, lus), documents.lirePdf, insister);
    if (nbReleves) suivre(zone, pluriel(nbReleves, "fichier"), apercu, montrer, lireReleves, insister);
  };

  choix.addEventListener("change", () => { montrerLecture(lancer(choix.files)); choix.value = ""; });
  depot.addEventListener("dragover", (e) => { e.preventDefault(); depot.classList.add("survol"); });
  depot.addEventListener("dragleave", () => depot.classList.remove("survol"));
  depot.addEventListener("drop", (e) => {
    e.preventDefault();
    depot.classList.remove("survol");
    montrerLecture(lancer(e.dataTransfer.files));
  });
  if (enAttente) {
    montrerLecture(enAttente, true);
    enAttente = null;
  }
  const rappel = conteneur.querySelector("#im-rappel");
  const brancherRappel = async () => {
    const r = await api.get("/api/rappel-import");
    const choix = rappel.querySelector("select");
    choix.innerHTML = r.seuils.map((s) => `<option value="${s}"${s === r.seuil ? " selected" : ""}>${s ? `après ${s} jours` : "jamais"}</option>`).join("");
    rappel.hidden = false;
    choix.addEventListener("change", async () => {
      try { await api.put("/api/rappel-import", { jours: Number(choix.value) }); await parametres.app.rafraichirMoi(); api.toast("Enregistré.", "ok"); } catch (err) { echec(err); }
    });
  };
  await Promise.all([rechargerJournal(), montrerResume(resume), brancherRappel()]);
}

// La carte « Cagnotte des dépenses prévues » : ce que le foyer prévoit de payer (révision, vacances, travaux…), et ce qu'il
// faut garder chaque mois ou sur chaque prime pour y arriver. Les charges n'en font pas partie.
import * as api from "../api.js";
import { MOIS, echapper, euros, pourChamp, versCentimes } from "../format.js";
import { icone } from "../icones.js";
import { enregistrer } from "./index.js";
import { MOIS_COURTS, nomMois } from "./nav-mois.js";

const lire = (texte) => `<details class="tb-lire"><summary>${icone("info")}Comment lire</summary>${texte}</details>`;
/** « Assurance (janvier), Taxe (octobre) ». */
const liste = (echeances) => {
  const noms = echeances.slice(0, 4).map((e) => `${echapper(e.libelle)} (${MOIS[Number(e.mois.slice(5, 7)) - 1]})`);
  return noms.join(", ") + (echeances.length > 4 ? ` et ${echeances.length - 4} autre${echeances.length > 5 ? "s" : ""}` : "");
};

function primes(d) {
  if (!d.primes.length) {
    return `<p class="tb-vide">Aucune prime à venir. Écris-les dans <a href="#/revenus">Revenus</a> : ouvre le salaire, coche
      « Montant différent selon le mois », puis remplis « dont prime ».</p>`;
  }
  const avant = d.avant_prime;
  const premier = avant.montant ? `<li${avant.manque ? ' class="cg-manque"' : ""}><h4>D'ici la prime de ${nomMois(d.primes[0].mois)}</h4>
      <p>${liste(avant.echeances)} : <b class="montant">${euros(avant.montant)}</b> à payer${avant.manque
  ? `, il manque <b class="montant">${euros(avant.manque)}</b> dans la cagnotte` : ", la cagnotte suffit"}.</p></li>` : "";
  return `<section class="cg-primes"><h3>Ce qu'il faut garder sur chaque prime</h3><ul>${premier}${d.primes.map((p) => `
    <li class="${p.suffit ? "" : "cg-manque"}"><h4>Prime de ${nomMois(p.mois)} <small>${p.saisie ? `<span class="montant">${euros(p.surplus)}</span>, saisis dans Revenus`
    : `estimée à <span class="montant">${euros(p.surplus)}</span> : ce que ce mois a de plus qu'un mois ordinaire`}</small></h4>
      <p>${p.a_garder ? `Garde <b class="montant">${euros(p.a_garder)}</b> pour : ${liste(p.echeances)}.` : p.besoin
    ? "La cagnotte couvre déjà ce qui vient ensuite : rien à garder." : "Rien de gros avant la prime suivante : rien à garder."}
      ${p.suffit ? (p.libre ? ` Il en reste <b class="montant">${euros(p.libre)}</b>.
        <a href="#/epargne?prime=${p.mois}">Qu'en faire ?</a>` : "")
    : ` La prime n'y suffit pas : mets aussi <b class="montant">${euros(p.a_garder - p.surplus)}</b> de côté les autres mois.`}</p></li>`).join("")}</ul></section>`;
}

function parMois(d) {
  const max = Math.max(...d.par_mois.map((m) => m.sorties), 1);
  return `<div class="cg-mois" role="list" aria-label="Les dépenses prévues, mois par mois">${d.par_mois.map((m) => `
    <div class="cg-colonne" role="listitem" aria-label="${nomMois(m.mois)} : ${euros(m.sorties)}" title="${nomMois(m.mois)} : ${euros(m.sorties)}">
      <span class="cg-valeur montant">${m.sorties ? euros(m.sorties, { centimes: false }) : ""}</span>
      <span class="cg-barre" style="height:${m.sorties ? Math.max(4, Math.round((m.sorties / max) * 72)) : 1}px"></span>
      <span class="cg-nom">${MOIS_COURTS[Number(m.mois.slice(5, 7)) - 1]}${d.par_mois.length > 12 && m.mois.endsWith("-01") ? ` ${m.mois.slice(2, 4)}` : ""}</span></div>`).join("")}</div>`;
}

const parMoisTexte = (m) => `<b><span class="montant">${euros(m, { centimes: false })}</span> par mois</b>`;

/** La réponse en une phrase : combien mettre, jusqu'à quand, et pour payer quoi. */
function reponse(d) {
  // une étape d'un seul mois se dit « 120 € en décembre », les autres « 90 € par mois jusqu'en mars »
  const etapes = d.plan.map((p, i) => (!p.montant ? (i ? "plus rien" : "") : !p.jusqu_a ? parMoisTexte(p.montant)
    : p.du === p.jusqu_a ? `<b class="montant">${euros(p.montant, { centimes: false })}</b> en ${nomMois(p.jusqu_a)}`
    : `${parMoisTexte(p.montant)} jusqu'en ${nomMois(p.jusqu_a)}`));
  const conseil = etapes.length > 1 ? `${etapes.slice(0, -1).join(", ")}, puis ${etapes.at(-1)}` : etapes[0];
  const phrase = d.versement ? (d.trou
    ? `Avec ${parMoisTexte(d.versement)}, il manquera <b class="montant">${euros(d.trou.montant)}</b>, dès ${nomMois(d.trou.mois)}.`
    : `Avec ${parMoisTexte(d.versement)}, tout est couvert.`) : conseil ? `Mets de côté ${conseil}.` : "Tout est déjà de côté : rien à ajouter.";
  const n = d.echeances.length, e = d.echeances[0];
  return `<div class="cg-reponse${d.trou ? " cg-manque" : ""}"><p class="cg-grand">${phrase}</p>
    ${d.versement && d.trou ? `<p>Pour tout payer : ${conseil}.</p>` : ""}
    <p>De quoi payer ${n > 1 ? `tes ${n} dépenses prévues` : "ta dépense prévue"} d'ici ${nomMois(d.par_mois.at(-1).mois)}
      (<span class="montant">${euros(d.total)}</span>). La prochaine : ${echapper(e.libelle)}, <span class="montant">${euros(e.montant)}</span> en ${nomMois(e.mois)}.</p></div>`;
}

function pot(d) {
  const livret = d.livrets.find((l) => l.id === d.livret_id);
  const ou = livret ? `${d.montant ? "une part de" : "tout le solde de"} ${echapper(livret.nom)}` : d.pot ? "montant que tu as donné" : "dis à Pécule ce que tu as déjà";
  return `<p class="cg-pot"><span>Déjà de côté : <b class="montant">${euros(d.pot)}</b> <small>${ou}</small></span>
    <button type="button" class="btn" data-regler>${icone("settings")}Régler</button></p>`;
}

const bouton = (action, d, nom, texte) => `<button type="button" class="btn btn-ghost btn-icone" data-${action}="${d.id}" title="${texte}">${icone(nom, `${texte} : ${echapper(d.libelle)}`)}</button>`;

function depenses(d) {
  const ligne = (x) => {
    const quand = x.en_retard ? `prévue en ${nomMois(x.prochaine)} : payée ?` : `${x.prochaine ? nomMois(x.prochaine) : ""}${x.annee ? "" : ", chaque année"}`;
    const part = Math.round((x.couvert / x.montant) * 100);
    const etat = x.en_retard ? "" : x.couvert >= x.montant ? `<span class="cg-pret">${icone("check")}l'argent est là</span>`
      : `<span class="montant">${euros(x.couvert)}</span> de côté`;
    return `<li data-depense="${x.id}"${x.en_retard ? ' class="cg-retard"' : ""}><div><b>${echapper(x.libelle)}</b><small>${quand}</small></div>
      <div class="cg-somme"><b class="montant">${euros(x.montant)}</b><small>${etat}</small></div>
      <div class="cg-actions">${bouton("payer", x, "check", "C'est payé")}${bouton("modifier", x, "pencil", "Modifier")}${bouton("retirer", x, "trash", "Retirer")}</div>
      ${x.en_retard ? "" : `<span class="cg-jauge" aria-hidden="true"><i style="width:${part}%"></i></span>`}</li>`;
  };
  return `<h3>Ce que je prévois</h3><ul class="cg-depenses">${d.depenses.map(ligne).join("")}</ul>
    <button type="button" class="btn cg-ajout" data-ajouter-depense>${icone("plus")}Ajouter une dépense</button>`;
}

function detail(d) {
  return `<details class="cg-detail"><summary>Mois par mois : ce que tu mets, ce qui part, ce qui reste</summary><div class="table-defile"><table class="table">
    <thead><tr><th scope="col">Mois</th><th scope="col" class="num">Tu mets</th><th scope="col" class="num">Dépenses</th><th scope="col" class="num">Il reste</th></tr></thead>
    <tbody>${d.par_mois.map((m) => `<tr><td>${nomMois(m.mois)}</td><td class="num"><span class="montant">${euros(m.verse)}</span></td>
      <td class="num"><span class="montant">${m.sorties ? euros(m.sorties) : "–"}</span></td><td class="num"><b class="montant">${euros(m.pot)}</b></td></tr>`).join("")}</tbody></table></div></details>`;
}

const IDEES = ["Révision de la voiture", "Vacances", "Travaux", "Cadeaux de Noël"];

function carte(d) {
  const intro = `<p class="cg-intro">Ce que tu prévois de payer en plus de tes charges : une révision, des vacances, des travaux… Pécule calcule
    combien mettre de côté pour que l'argent soit là le moment venu ; il ne déplace pas d'argent.</p>`;
  if (!d.depenses.length) {
    return `${intro}<div class="cg-reponse"><p class="cg-grand">Que prévois-tu ?</p><div class="cg-choix cg-idees">${IDEES.map((x) => `
      <button type="button" class="btn" data-idee="${x}">${icone("plus")}${x}</button>`).join("")}
      <button type="button" class="btn" data-ajouter-depense>${icone("plus")}Autre chose</button></div></div>`;
  }
  if (!d.echeances.length) return intro + depenses(d) + pot(d);
  const choix = (mode, texte) => `<button type="button" class="btn btn-ghost" data-mode="${mode}" aria-pressed="${d.mode === mode}">${texte}</button>`;
  return `${intro}<div class="cg-choix" role="group" aria-label="Quand mettre de côté">Je mets de côté
      ${choix("mois", "un peu chaque mois")}${choix("primes", "sur mes primes")}</div>
    ${d.mode === "primes" ? primes(d) : reponse(d)}${pot(d)}${depenses(d)}
    <h3>Quand il faudra payer</h3>${parMois(d)}${d.mode === "primes" ? "" : detail(d)}`;
}

const AIDE = lire(`<p>Exemple : 1 200 € de vacances dans six mois, c'est 200 € par mois. Le moment venu, l'argent est là.</p>
    <p>Tes <b>charges</b>, même annuelles, n'y sont pas : elles partent de ton compte courant.</p>
    <p>Si une dépense arrive bientôt, Pécule demande <b>plus au début</b>, puis moins. Ce que tu as déjà de côté va d'abord à la
    dépense qui arrive en premier : c'est la barre sous chaque ligne.</p>
    <p><b>C'est payé</b> (la coche) : une dépense qui revient chaque année passe à l'année suivante, les autres quittent la liste.</p>
    <p><b>Sur mes primes</b> : rien chaque mois, mais une part de chaque prime, assez pour tenir jusqu'à la suivante.</p>
    <p><b>Régler</b> : où est l'argent, et combien tu mets vraiment chaque mois si tu préfères ton propre montant.</p>`);

/** Une boîte de dialogue : ses champs, puis `envoyer(formulaire)` ; une erreur s'affiche dedans. */
function dialogue(titre, champs, envoyer, bouton = "Enregistrer") {
  const boite = document.createElement("dialog");
  boite.className = "ma-dialogue";
  boite.innerHTML = `<form class="ma-form" id="cg-form"><h2>${titre}</h2><div class="ma-champs">${champs}</div>
    <p class="ma-erreur" role="alert"></p>
    <div class="inline-actions"><button class="btn btn-primary" type="submit">${bouton}</button>
      <button class="btn btn-ghost" type="button" data-fermer>Annuler</button></div></form>`;
  document.body.append(boite);
  const f = boite.querySelector("form");
  boite.addEventListener("close", () => boite.remove());
  f.querySelector("[data-fermer]").addEventListener("click", () => boite.close());
  f.addEventListener("submit", async (ev) => {
    ev.preventDefault();
    try { await envoyer(f); boite.close(); } catch (err) { f.querySelector(".ma-erreur").textContent = err.message; }
  });
  boite.showModal();
  return f;
}

function lireMontant(champ) {
  const v = versCentimes(champ.value) ?? 0;
  if (Number.isNaN(v)) throw new Error("Montant illisible : écris par exemple 300.");
  return v;
}

function regler(d, relire) {
  const f = dialogue("Régler la cagnotte", `
      <label class="field"><span>Où est l'argent ?</span><select name="livret"><option value="">Pas sur un livret suivi</option>
        ${d.livrets.map((l) => `<option value="${l.id}"${l.id === d.livret_id ? " selected" : ""}>${echapper(l.nom)}</option>`).join("")}</select></label>
      <label class="field"><span data-nom></span><input type="text" name="montant" inputmode="decimal" autocomplete="off"
        value="${d.montant ? pourChamp(d.montant) : ""}"><small data-aide></small></label>
      <label class="field"><span>Ce que je mets chaque mois (€)</span><input type="text" name="versement" inputmode="decimal" autocomplete="off"
        value="${d.versement ? pourChamp(d.versement) : ""}" placeholder="calculé par Pécule"><small>vide : Pécule calcule le montant ;
        sinon, il te dit si le tien suffit</small></label>`, async () => {
    await api.put("/api/cagnotte", { livret_id: f.elements.livret.value ? Number(f.elements.livret.value) : null,
      montant: lireMontant(f.elements.montant), versement: lireMontant(f.elements.versement) });
    await relire();
  });
  const nommer = () => {
    const sur = Boolean(f.elements.livret.value);
    f.querySelector("[data-nom]").textContent = sur ? "La part du livret pour la cagnotte (€)" : "J'ai déjà de côté (€)";
    f.querySelector("[data-aide]").textContent = sur ? "vide : tout le solde du livret est pour la cagnotte" : "à mettre à jour toi-même quand il change";
  };
  nommer();
  f.elements.livret.addEventListener("change", nommer);
}

/** Ajoute une dépense (`x` : au plus un nom proposé), ou modifie celle qui a un id. */
function saisirDepense(x, relire) {
  const maintenant = new Date(), an = maintenant.getFullYear();
  const mois = x.mois || maintenant.getMonth() + 1;
  const annees = [...new Set([an, an + 1, an + 2, an + 3, x.annee || an])].sort();
  const choisie = x.id ? x.annee : null;
  const f = dialogue(x.id ? "Modifier la dépense" : "Ajouter une dépense", `
      <label class="field"><span>Nom</span><input type="text" name="libelle" required maxlength="80" autocomplete="off" placeholder="ex. Révision de la voiture" value="${echapper(x.libelle || "")}"></label>
      <label class="field"><span>Montant (€)</span><input type="text" name="montant" required inputmode="decimal" autocomplete="off" value="${x.montant ? pourChamp(x.montant) : ""}"><small>même à peu près</small></label>
      <label class="field"><span>Mois</span><select name="mois">${MOIS.map((m, i) => `<option value="${i + 1}"${i + 1 === mois ? " selected" : ""}>${m}</option>`).join("")}</select></label>
      <label class="field"><span>Quand</span><select name="annee">
        ${annees.map((a) => `<option value="${a}"${a === choisie ? " selected" : ""}>une seule fois, en ${a}</option>`).join("")}
        <option value=""${x.id && !x.annee ? " selected" : ""}>chaque année</option></select></label>`, async () => {
    const corps = { libelle: f.elements.libelle.value, montant: lireMontant(f.elements.montant),
      mois: Number(f.elements.mois.value), annee: f.elements.annee.value ? Number(f.elements.annee.value) : null };
    if (!x.id && corps.annee === an && corps.mois < maintenant.getMonth() + 1) throw new Error("Ce mois est déjà passé : choisis l'année suivante.");
    if (x.id) await api.put(`/api/cagnotte/depenses/${x.id}`, corps);
    else await api.post("/api/cagnotte/depenses", corps);
    await relire();
  }, x.id ? "Enregistrer" : "Ajouter");
  if (x.libelle && !x.id) f.elements.montant.focus();
}

/** Ce que « C'est payé » va faire, dit avant de le faire. */
function confirmerPaye(d, x) {
  const suite = x.annee ? "Elle quitte la liste." : "Elle passe à l'année suivante.";
  const pot = d.livret_id ? (d.montant ? " Pense à baisser la part du livret dans « Régler »." : "") : d.pot
    ? ` ${euros(Math.min(d.pot, x.montant))} sont retirés de ce que tu as de côté.` : "";
  return confirm(`« ${x.libelle} » est payée ? ${suite}${pot}`);
}

enregistrer({
  id: "cagnotte", titre: "Cagnotte des dépenses prévues", page: "charges",
  async afficher(corps, ctx) {
    let d = await ctx.charger("/api/cagnotte");
    const dessiner = () => { corps.innerHTML = carte(d) + AIDE; };
    const relire = async () => {
      const ouvert = corps.querySelector(".cg-detail")?.open;
      d = await api.get("/api/cagnotte");
      dessiner();
      if (ouvert && corps.querySelector(".cg-detail")) corps.querySelector(".cg-detail").open = true;
    };
    const faire = async (action) => { try { await action(); } catch (err) { api.toast(err.message, "erreur"); } await relire(); };
    dessiner();
    corps.addEventListener("click", (ev) => {
      const b = ev.target.closest("button");
      if (!b) return;
      const { mode, idee, payer, modifier, retirer } = b.dataset;
      const x = d.depenses.find((y) => y.id === Number(payer || modifier || retirer));
      if ("regler" in b.dataset) regler(d, relire);
      else if (idee || "ajouterDepense" in b.dataset) saisirDepense({ libelle: idee }, relire);
      else if (mode) faire(() => api.put("/api/cagnotte/mode", { mode }));
      else if (modifier) saisirDepense(x, relire);
      else if (payer && confirmerPaye(d, x)) faire(() => api.post(`/api/cagnotte/depenses/${x.id}/payee`, {}));
      else if (retirer && confirm(`Retirer « ${x.libelle} » de la cagnotte ?`)) faire(() => api.del(`/api/cagnotte/depenses/${x.id}`));
    });
  },
});

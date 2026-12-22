// La carte « Cagnotte des charges annuelles » : les échéances qui ne tombent pas tous les mois, ce qu'il faut garder
// chaque mois ou sur chaque prime pour les payer, et ce qui manque aujourd'hui.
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
  return `<div class="cg-mois" role="list" aria-label="Les grosses échéances, mois par mois">${d.par_mois.map((m) => `
    <div class="cg-colonne" role="listitem" aria-label="${nomMois(m.mois)} : ${euros(m.sorties)}" title="${nomMois(m.mois)} : ${euros(m.sorties)}">
      <span class="cg-valeur montant">${m.sorties ? euros(m.sorties, { centimes: false }) : ""}</span>
      <span class="cg-barre" style="height:${m.sorties ? Math.max(4, Math.round((m.sorties / max) * 72)) : 1}px"></span>
      <span class="cg-nom">${MOIS_COURTS[Number(m.mois.slice(5, 7)) - 1]}</span></div>`).join("")}</div>`;
}

const parMoisTexte = (m) => `<b><span class="montant">${euros(m, { centimes: false })}</span> par mois</b>`;

/** La réponse en une phrase : combien mettre, jusqu'à quand, et pour payer quoi. */
function reponse(d) {
  // une étape d'un seul mois se dit « 120 € en décembre », les autres « 90 € par mois jusqu'en mars »
  const debuts = [d.par_mois[0].mois, ...d.plan.map((p) => d.par_mois[d.par_mois.findIndex((m) => m.mois === p.jusqu_a) + 1]?.mois)];
  const etapes = d.plan.map((p, i) => (i === d.plan.length - 1 ? parMoisTexte(p.montant) : debuts[i] === p.jusqu_a
    ? `<b class="montant">${euros(p.montant, { centimes: false })}</b> en ${nomMois(p.jusqu_a)}`
    : `${parMoisTexte(p.montant)} jusqu'en ${nomMois(p.jusqu_a)}`));
  const conseil = etapes.length > 1 ? `${etapes.slice(0, -1).join(", ")}, puis ${etapes.at(-1)}` : etapes[0];
  const phrase = !d.versement ? `Mets de côté ${conseil}.` : d.trou
    ? `Avec ${parMoisTexte(d.versement)}, il manquera <b class="montant">${euros(d.trou.montant)}</b>, dès ${nomMois(d.trou.mois)}.`
    : `Avec ${parMoisTexte(d.versement)}, tout est couvert pour un an.`;
  const total = d.echeances.reduce((x, e) => x + e.montant, 0), n = d.echeances.length, e = d.echeances[0];
  const suite = d.versement && d.trou ? `<p>Pour tout payer : ${conseil}.</p>` : !d.versement && etapes.length > 1 && d.manque
    ? `<p>Ou mets <span class="montant">${euros(d.manque)}</span> d'un coup aujourd'hui : ensuite, ${parMoisTexte(d.mensuel)} suffisent.</p>` : "";
  return `<div class="cg-reponse${d.trou ? " cg-manque" : ""}"><p class="cg-grand">${phrase}</p>${suite}
    <p>De quoi payer ${n > 1 ? `les ${n} factures` : "la facture"} des douze prochains mois (<span class="montant">${euros(total)}</span>).
      ${e ? `La prochaine : ${echapper(e.libelle)}, <span class="montant">${euros(e.montant)}</span> en ${nomMois(e.mois)}.` : ""}</p></div>`;
}

function pot(d) {
  const livret = d.livrets.find((l) => l.id === d.livret_id);
  const ou = livret ? `${d.montant ? "une part de" : "tout le solde de"} ${echapper(livret.nom)}` : d.pot ? "montant que tu as donné" : "dis à Pécule ce que tu as déjà";
  return `<p class="cg-pot"><span>Déjà de côté : <b class="montant">${euros(d.pot)}</b> <small>${ou}</small></span>
    <button type="button" class="btn" data-regler>${icone("settings")}Régler</button></p>`;
}

function factures(d) {
  const ligne = (f) => {
    const quand = f.incluse ? (f.prochaine ? `prochaine en ${nomMois(f.prochaine)}` : f.periodicite === "Une seule fois" ? "passée ou lointaine" : "") : "pas comptée";
    const texte = `<span>${echapper(f.libelle)}<small>${[echapper(f.periodicite), quand].filter(Boolean).join(" · ")}</small></span>`;
    return `<li class="${f.incluse ? "" : "cg-retiree"}">${f.genre === "charge"
      ? `<label><input type="checkbox" data-charge="${f.id}"${f.incluse ? " checked" : ""}>${texte}</label>` : `<label>${texte}</label>`}
      <b class="montant">${euros(f.montant)}</b>${f.genre === "depense"
  ? `<button type="button" class="btn btn-ghost btn-icone" data-retirer="${f.id}" title="Retirer">${icone("trash", `Retirer ${echapper(f.libelle)}`)}</button>` : "<span></span>"}</li>`;
  };
  return `<h3>Ce qu'elle doit payer</h3>
    ${d.factures.length ? `<ul class="cg-factures">${d.factures.map(ligne).join("")}</ul>`
    : `<p class="tb-vide">Aucune charge annuelle, semestrielle ou trimestrielle dans tes charges.</p>`}
    <button type="button" class="btn cg-ajout" data-ajouter-depense>${icone("plus")}Ajouter une dépense prévue</button>`;
}

function detail(d) {
  return `<details class="cg-detail"><summary>Mois par mois : ce que tu mets, ce qui part, ce qui reste</summary><div class="table-defile"><table class="table">
    <thead><tr><th scope="col">Mois</th><th scope="col" class="num">Tu mets</th><th scope="col" class="num">Factures</th><th scope="col" class="num">Il reste</th></tr></thead>
    <tbody>${d.par_mois.map((m) => `<tr><td>${nomMois(m.mois)}</td><td class="num"><span class="montant">${euros(m.verse)}</span></td>
      <td class="num"><span class="montant">${m.sorties ? euros(m.sorties) : "–"}</span></td><td class="num"><b class="montant">${euros(m.pot)}</b></td></tr>`).join("")}</tbody></table></div></details>`;
}

function carte(d) {
  const intro = `<p class="cg-intro">Certaines factures tombent une ou quelques fois par an. La cagnotte, c'est l'argent que tu gardes pour
    elles, là où tu veux (un livret, par exemple). Pécule calcule combien ; il ne déplace pas d'argent.</p>`;
  if (!d.echeances.length) return intro + factures(d);
  const bouton = (mode, texte) => `<button type="button" class="btn btn-ghost" data-mode="${mode}" aria-pressed="${d.mode === mode}">${texte}</button>`;
  return `${intro}<div class="cg-choix" role="group" aria-label="Quand mettre de côté">Je mets de côté
      ${bouton("mois", "un peu chaque mois")}${bouton("primes", "sur mes primes")}</div>
    ${d.mode === "primes" ? primes(d) : reponse(d)}${pot(d)}
    <h3>Les factures des douze prochains mois</h3>${parMois(d)}
    ${d.mode === "primes" ? "" : detail(d)}${factures(d)}`;
}

const AIDE = lire(`<p>Exemple : 600 € d'assurance en janvier et 1 200 € de taxe en octobre, c'est 1 800 € par an, donc 150 € par
    mois. Le jour où la facture arrive, l'argent est là.</p>
    <p>Si une facture arrive bientôt et que tu n'as pas assez de côté, Pécule demande <b>plus au début</b>, puis le rythme
    normal. « Mois par mois » montre ce que la cagnotte contient à chaque fin de mois.</p>
    <p><b>Sur mes primes</b> : rien chaque mois, mais une part de chaque prime, assez pour tenir jusqu'à la suivante.</p>
    <p><b>Ce qu'elle doit payer</b> : tes charges qui ne tombent pas tous les mois. Décoche celles que tu paies autrement (elles
    restent dans Charges), et ajoute ce que Pécule ne connaît pas : cadeaux de Noël, vacances, révision de la voiture…</p>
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

function ajouterDepense(relire) {
  const maintenant = new Date(), an = maintenant.getFullYear();
  const f = dialogue("Ajouter une dépense prévue", `
      <label class="field"><span>Nom</span><input type="text" name="libelle" required maxlength="80" autocomplete="off" placeholder="ex. Cadeaux de Noël"></label>
      <label class="field"><span>Montant (€)</span><input type="text" name="montant" required inputmode="decimal" autocomplete="off"></label>
      <label class="field"><span>Mois</span><select name="mois">${MOIS.map((m, i) => `<option value="${i + 1}">${m}</option>`).join("")}</select></label>
      <label class="field"><span>Revient</span><select name="annee"><option value="">chaque année</option>
        ${[an, an + 1, an + 2].map((a) => `<option value="${a}">une seule fois, en ${a}</option>`).join("")}</select></label>`, async () => {
    await api.post("/api/cagnotte/depenses", { libelle: f.elements.libelle.value, montant: lireMontant(f.elements.montant),
      mois: Number(f.elements.mois.value), annee: f.elements.annee.value ? Number(f.elements.annee.value) : null });
    await relire();
  }, "Ajouter");
}

enregistrer({
  id: "cagnotte", titre: "Cagnotte des charges annuelles", page: "charges",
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
      const mode = ev.target.closest("[data-mode]"), retirer = ev.target.closest("[data-retirer]");
      if (ev.target.closest("[data-regler]")) regler(d, relire);
      else if (ev.target.closest("[data-ajouter-depense]")) ajouterDepense(relire);
      else if (mode) faire(() => api.put("/api/cagnotte/mode", { mode: mode.dataset.mode }));
      else if (retirer && confirm("Retirer cette dépense de la cagnotte ?")) faire(() => api.del(`/api/cagnotte/depenses/${retirer.dataset.retirer}`));
    });
    corps.addEventListener("change", (ev) => {
      const id = ev.target.dataset?.charge;
      if (id) faire(() => api.put(`/api/cagnotte/charges/${id}`, { incluse: ev.target.checked }));
    });
  },
});

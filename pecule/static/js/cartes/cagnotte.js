// La carte « Cagnotte des charges annuelles » : les échéances qui ne tombent pas tous les mois, ce qu'il faut garder
// chaque mois ou sur chaque prime pour les payer, et ce qui manque aujourd'hui.
import * as api from "../api.js";
import { MOIS, dateCourte, echapper, euros, pourChamp, versCentimes } from "../format.js";
import { icone } from "../icones.js";
import { enregistrer } from "./index.js";
import { MOIS_COURTS, nomMois } from "./nav-mois.js";

const lire = (texte) => `<details class="tb-lire"><summary>${icone("info")}Comment lire</summary>${texte}</details>`;
const tuile = (titre, valeur, note, classe = "") => `<div class="tb-tuile ${classe}"><span class="tb-titre">${titre}</span>
  <b class="tb-valeur"><span class="montant">${valeur}</span></b>${note ? `<small>${note}</small>` : ""}</div>`;

/** « Assurance (janvier), Taxe (octobre) ». */
const liste = (echeances) => {
  const noms = echeances.slice(0, 4).map((e) => `${echapper(e.libelle)} (${MOIS[Number(e.mois.slice(5, 7)) - 1]})`);
  return noms.join(", ") + (echeances.length > 4 ? ` et ${echeances.length - 4} autre${echeances.length > 5 ? "s" : ""}` : "");
};

function primes(d) {
  if (!d.primes.length) return "";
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

function carte(d) {
  if (!d.annuel) {
    return `<p class="tb-vide">Aucune charge annuelle, semestrielle ou trimestrielle : rien à mettre dans la cagnotte.
      « Récurrences détectées », dans <a href="#/charges">Charges</a>, peut en trouver dans ton journal.</p>`;
  }
  const ou = d.livret_id ? `sur ${echapper(d.livrets.find((l) => l.id === d.livret_id)?.nom || "")}` : d.pot ? "montant donné à la main" : "rien pour l'instant";
  return `<p class="cg-intro">De l'argent à garder pour les factures qui ne tombent pas tous les mois. Ce n'est pas un compte à part :
      Pécule calcule combien il en faut, et c'est toi qui gardes la somme où tu veux, sur un livret par exemple.</p>
    <div class="tb-tuiles">
      ${tuile("À mettre de côté", euros(d.mensuel), "chaque mois, toute l'année")}
      ${tuile("Déjà dans la cagnotte", euros(d.pot), `${ou} · <button type="button" class="btn-lien" data-regler>Modifier</button>`)}
      ${tuile("Il manque aujourd'hui", d.manque ? euros(d.manque) : "Rien", d.manque
    ? "pour que ce rythme suffise dès les prochaines échéances" : "la cagnotte est prête", d.manque ? "cg-alerte" : "")}
      ${tuile("Sur l'année", euros(d.annuel), "charges qui ne tombent pas tous les mois")}</div>
    ${primes(d)}
    <h3>Les douze prochains mois</h3>${parMois(d)}
    <details class="cg-detail"><summary>Les échéances une par une (${d.echeances.length})</summary><ul>${d.echeances.map((e) => `
      <li><span>${dateCourte(e.date)}</span> <span>${echapper(e.libelle)} <small>${echapper(e.periodicite)}</small></span>
        <b class="montant">${euros(e.montant)}</b></li>`).join("")}</ul></details>`;
}

const AIDE = lire(`<p>La cagnotte couvre les charges qui ne tombent <b>pas tous les mois</b> (annuelles, semestrielles,
    trimestrielles…). Mise de côté petit à petit, leur somme ne fait plus de trou le mois où elles tombent.</p>
    <p><b>Chaque mois</b> : leur coût annuel divisé par douze. Mais si une grosse échéance arrive bientôt, ce rythme n'a pas
    le temps de la couvrir : « Il manque aujourd'hui » dit ce qu'il faut déjà avoir de côté.</p>
    <p><b>Sur chaque prime</b> : si vos revenus ont des mois de prime (au moins 20 % de plus que le mois médian), Pécule dit
    ce qu'il faut garder sur chacune pour payer ce qui tombe jusqu'à la prime suivante. C'est l'un ou l'autre : garder sur
    les primes remplace le versement de chaque mois.</p>
    <p>La cagnotte peut être un livret réservé à ça (Pécule prend tout son solde) ou un montant que tu donnes. Les versements
    vers l'épargne ne comptent pas comme des charges.</p>`);

function dialogue(d, enregistre) {
  const boite = document.createElement("dialog");
  boite.className = "ma-dialogue";
  boite.innerHTML = `<form class="ma-form" id="cg-form"><h2>Où est la cagnotte ?</h2><div class="ma-champs">
      <label class="field"><span>Livret</span><select name="livret"><option value="">Aucun : je donne le montant</option>
        ${d.livrets.map((l) => `<option value="${l.id}"${l.id === d.livret_id ? " selected" : ""}>${echapper(l.nom)}</option>`).join("")}</select>
        <small>tout le solde du livret compte</small></label>
      <label class="field" data-montant><span>Déjà de côté (€)</span><input type="text" name="montant" inputmode="decimal" autocomplete="off"
        value="${d.montant ? pourChamp(d.montant) : ""}" placeholder="0"></label></div>
    <p class="ma-erreur" role="alert"></p>
    <div class="inline-actions"><button class="btn btn-primary" type="submit">Enregistrer</button>
      <button class="btn btn-ghost" type="button" data-fermer>Annuler</button></div></form>`;
  document.body.append(boite);
  const f = boite.querySelector("form");
  const montrer = () => { f.querySelector("[data-montant]").hidden = Boolean(f.elements.livret.value); };
  montrer();
  f.elements.livret.addEventListener("change", montrer);
  boite.addEventListener("close", () => boite.remove());
  f.querySelector("[data-fermer]").addEventListener("click", () => boite.close());
  f.addEventListener("submit", async (ev) => {
    ev.preventDefault();
    try {
      const livret = f.elements.livret.value ? Number(f.elements.livret.value) : null;
      const montant = livret ? 0 : versCentimes(f.elements.montant.value) ?? 0;
      if (Number.isNaN(montant)) throw new Error("Montant illisible : écris par exemple 300.");
      await api.put("/api/cagnotte", { livret_id: livret, montant });
      boite.close();
      await enregistre();
    } catch (err) { f.querySelector(".ma-erreur").textContent = err.message; }
  });
  boite.showModal();
}

enregistrer({
  id: "cagnotte", titre: "Cagnotte des charges annuelles", page: "charges",
  async afficher(corps, ctx) {
    let d = await ctx.charger("/api/cagnotte");
    const dessiner = () => { corps.innerHTML = carte(d) + AIDE; };
    dessiner();
    corps.addEventListener("click", (ev) => {
      if (ev.target.closest("[data-regler]")) dialogue(d, async () => { d = await api.get("/api/cagnotte"); dessiner(); });
    });
  },
});

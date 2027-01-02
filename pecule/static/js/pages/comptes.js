// Comptes : les comptes et cartes du foyer, hors livrets d'épargne, et les virements d'un compte à l'autre.
import * as api from "../api.js";
import * as B from "../banque.js";
import { dateCourte, echapper, euros } from "../format.js";
import { icone } from "../icones.js";
import * as V from "../virements.js";

/** Le chiffre d'un compte : son solde, ce qui reste à débiter d'une carte, ou l'invitation à donner un solde. */
export function chiffre(c) {
  if (c.nature === "carte") return { titre: "À débiter", valeur: `<span class="montant">${euros(c.a_debiter)}</span>` };
  if (c.solde === null) return { titre: "Solde", valeur: `<span class="ep-a-renseigner">${icone("warning")}à renseigner</span>` };
  return { titre: "Solde", valeur: `<span class="montant${c.solde < 0 ? " co-negatif" : ""}">${euros(c.solde)}</span>` };
}

export function attendu(c) {
  if (!c.attendu) return "";
  return `virements attendus : <span class="montant">${euros(c.attendu, { signe: true })}</span>${
    c.solde === null ? "" : `, soit <span class="montant">${euros(c.solde + c.attendu)}</span> après`}`;
}

/** Les lignes saisies en avance, datées d'après aujourd'hui : le solde de la banque ne les compte pas encore. */
export function annonce(c) {
  return c.annonce ? `<small class="co-annonce">daté d'après aujourd'hui : <span class="montant">${euros(c.annonce, { signe: true })}</span>, soit <span class="montant">${
    euros(c.solde + c.annonce)}</span> après</small>` : "";
}

function fiche(c, banque) {
  const x = chiffre(c);
  return `<a class="tb-tuile co-fiche" href="#/compte?id=${c.id}" data-compte="${c.id}">
    <span class="tb-titre">${icone(c.nature === "carte" ? "card" : "wallet")}${echapper(c.nom)}</span>
    <b class="tb-valeur">${x.valeur}</b>
    <small>${c.nature === "carte" ? "achats pas encore débités" : c.lu ? "solde de la banque" : c.au ? `au ${dateCourte(c.au)}` : "aucune opération"}</small>
    ${B.solde(banque, c.id)}${annonce(c)}${c.attendu ? `<small>${attendu(c)}</small>` : ""}</a>`;
}

export async function afficher(conteneur, parametres) {
  const ici = location.hash;
  const d = await api.get("/api/mes-comptes");
  if (location.hash !== ici) return;
  const redessiner = () => afficher(conteneur, parametres);
  const comptes = d.comptes.filter((c) => c.nature !== "carte");
  const cartes = d.comptes.filter((c) => c.nature === "carte");
  conteneur.innerHTML = `
    <div class="head"><div><h1>Comptes</h1><div class="head-sub">Tes comptes et tes cartes, hors livrets d'épargne${d.total === null ? ""
    : ` : <b class="montant" id="co-total">${euros(d.total)}</b> en tout`}.</div></div>
      <button class="btn btn-primary" type="button" id="co-virement">${icone("plus")}Nouveau virement</button></div>
    <div class="an-pile">
      ${comptes.length ? `<div class="tb-tuiles" id="co-comptes">${comptes.map((c) => fiche(c, d.banque)).join("")}</div>`
    : `<p class="msg">Aucun compte : ajoute-le dans <a href="#/reglages?section=comptes">Réglages → Comptes</a>.</p>`}
      ${cartes.length ? `<section><h2 class="co-titre">Cartes à débit différé</h2><div class="tb-tuiles" id="co-cartes">${cartes.map((c) => fiche(c, d.banque)).join("")}</div></section>` : ""}
      ${B.carte(d.banque)}
      <section class="card tb-carte" id="co-virements"><h2>Virements</h2>
        <details class="tb-lire"><summary>${icone("info")}Comment lire</summary><p>Note ici un virement entre deux comptes, ou entre un compte et un
          livret. À chaque import, Rubaro cherche la ligne du même montant, de 5 jours avant à 30 jours après la date. Si elle ressemble à un
          virement, il la valide et la classe : dans le livret, ou hors budget entre deux comptes. En cas de doute, il te la propose.
          Si ta banque est reliée, il est retrouvé dès qu'elle le montre, sans attendre le relevé.</p></details>
        <div id="co-liste">${V.liste(d.virements)}</div></section>
    </div>
    <p class="an-note">${icone("info")}<span>Ajouter, renommer ou supprimer un compte : <a href="#/reglages?section=comptes">Réglages → Comptes</a>.</span></p>`;
  B.brancher(conteneur, redessiner);
  V.brancher(conteneur.querySelector("#co-liste"), redessiner);
  conteneur.querySelector("#co-virement").addEventListener("click", () => V.ouvrir(redessiner));
}

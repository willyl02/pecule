// Revenus récurrents : le même tableau que les charges (sans leurs colonnes propres), qui alimente la projection du
// mois et la prévision ; en tête, le total de l'année. docs/reference/recurrent.md § 2.
import * as api from "../api.js";
import { euros } from "../format.js";
import { icone } from "../icones.js";
import { afficherTable } from "./recurrent-table.js";

export async function afficher(conteneur, parametres) {
  conteneur.innerHTML = `<div class="head"><div><h1>Revenus</h1>
      <div class="head-sub">Les rentrées qui reviennent : elles alimentent la projection du mois et la prévision.</div></div></div>
    <section class="tb-tuiles rc-tuiles" id="rv-tuiles" aria-label="Total"></section>
    <div id="rc-tableau"></div>
    <details class="tb-lire"><summary>${icone("info")}Comment lire</summary><p>Le <b>total annuel</b> d'un revenu est son montant
      multiplié par le nombre d'échéances de sa périodicité. Le jour d'encaissement place le revenu dans la projection
      du mois ; sans jour, il n'y figure pas. Un <b>salaire irrégulier</b> (primes, treizième mois) a un montant
      prévu pour chaque mois : son total annuel est la somme des douze mois, et la prévision suit ces montants.</p></details>`;
  const tuiles = conteneur.querySelector("#rv-tuiles");

  async function majTotal() {
    const revenus = await api.get("/api/revenus");
    const annuel = revenus.reduce((s, r) => s + (r.cout_annuel || 0), 0);
    tuiles.innerHTML = `<div class="tb-tuile" data-indicateur="total_annuel"><span class="tb-titre">Revenus récurrents de l'année</span>
        <b class="tb-valeur montant revenu">${euros(annuel)}</b><small>${revenus.length} ligne${revenus.length > 1 ? "s" : ""}</small></div>
      <div class="tb-tuile" data-indicateur="total_mensuel"><span class="tb-titre">Par mois</span>
        <b class="tb-valeur montant revenu">${euros(Math.round(annuel / 12))}</b><small>en moyenne</small></div>`;
  }

  await afficherTable(conteneur.querySelector("#rc-tableau"), { quoi: "revenus", texte: parametres.query.get("texte") || "", apresChangement: majTotal });
  await majTotal();
}

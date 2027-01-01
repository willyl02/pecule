// Ce que dit la banque, sur les pages des comptes : son solde, et ce qui n'est pas encore sur un relevé importé. Avec « la
// banque d'abord » (Réglages), le solde du compte est le sien et ces opérations comptent déjà ; sinon elles sont montrées à côté.
import { dateCourte, echapper, euros, pluriel } from "./format.js";
import { icone } from "./icones.js";
import { lireLaBanque, reste } from "./temoin.js";

const PREMIERES = 12;

/** « 01/01/2027 à 08:15 » */
export const quand = (iso) => `${dateCourte(iso)} à ${iso.slice(11, 16)}`;

function verdict(s) {
  if (s.ecart === null) return "";
  return s.ecart === 0 ? `<span class="bq-ok">${icone("check")}tout concorde</span>`
    : `<span class="bq-ecart">écart de <span class="montant">${euros(s.ecart, { signe: true })}</span></span>`;
}

/** Le solde de la banque est celui du compte : ce que les relevés, eux, en disent. */
function dApresLesReleves(s) {
  return s.ecart === null ? "" : s.ecart === 0 ? `<small class="bq-ok">${icone("check")}tes relevés disent pareil</small>`
    : `<small title="Un relevé manque peut-être, ou le solde de départ n'est pas le bon. Le solde affiché est celui de la banque.">d'après tes relevés :
      <span class="montant">${euros(s.solde - s.ecart)}</span></small>`;
}

/** La ligne « à la banque » d'une fiche de compte. */
export function solde(banque, id) {
  const s = banque.soldes[id];
  if (s && banque.principale) return `<small class="bq-solde" data-banque="${id}">${icone("bank")}lu le ${quand(s.lu_le)}</small>${dApresLesReleves(s)}`;
  return s ? `<small class="bq-solde" data-banque="${id}">à la banque : <b class="montant">${euros(s.solde)}</b> le ${dateCourte(s.au)} ${verdict(s)}</small>` : "";
}

/** La même chose en tuile, sur la page du compte. */
export function tuile(banque, id) {
  const s = banque.principale ? null : banque.soldes[id];
  return s ? `<div class="tb-tuile" id="bq-tuile"><span class="tb-titre">${icone("bank")}À la banque</span>
    <b class="tb-valeur"><span class="montant${s.solde < 0 ? " co-negatif" : ""}">${euros(s.solde)}</span></b>
    <small>le ${dateCourte(s.au)} ${verdict(s)}</small></div>` : "";
}

function ligne(o) {
  const notes = [o.carte ? "carte" : "", o.passee ? "" : "annoncée", o.categorie ? `sans doute ${echapper(o.categorie)}` : ""].filter(Boolean);
  return `<li><span class="lv-date">${dateCourte(o.date)}</span>
    <span class="lv-libelle" title="${echapper(o.libelle)}">${echapper(o.libelle)}${notes.length ? `<small class="bq-notes">${notes.join(" · ")}</small>` : ""}</span>
    <span class="montant ${o.montant > 0 ? "revenu" : ""}">${euros(o.montant, { signe: true })}</span></li>`;
}

const liste = (operations) => `<ul class="lv-mouvements">${operations.map(ligne).join("")}</ul>`;

/** « Pas encore sur tes relevés », ou l'invitation à relier la banque. */
export function carte(banque) {
  if (!banque.connectee) {
    return `<p class="an-note" id="bq-inviter">${icone("bank")}<span>Pécule peut aussi lire ta banque chaque jour, son solde et les derniers
      achats : <a href="#/reglages?section=banque">relier ma banque</a>.</span></p>`;
  }
  const recentes = banque.attente.filter((o) => !o.ancienne), anciennes = banque.attente.filter((o) => o.ancienne);
  const total = recentes.reduce((t, o) => t + o.montant, 0);
  return `<section class="card tb-carte" id="bq-attente"><h2>Pas encore sur tes relevés</h2>
    <div class="ep-banque-actions"><button class="btn" type="button" data-action="lire-banque"${banque.temoin.lisible && banque.temoin.restantes ? "" : " disabled"}>${icone("repeat")}Lire maintenant</button>
      <span>${banque.lue_le ? `Banque lue le ${quand(banque.lue_le)}` : "Banque pas encore lue"}${banque.temoin.lisible ? ` · ${reste(banque.temoin)}` : ""}</span></div>
    ${banque.souci ? `<p class="im-erreur" role="alert">${icone("warning")}<span>${echapper(banque.souci)}
      <a href="#/reglages?section=banque">Voir la connexion</a></span></p>` : ""}
    <details class="tb-lire"><summary>${icone("info")}Comment lire</summary><p>Ce sont les opérations que la banque connaît déjà et que tes relevés
      n'ont pas encore apportées. ${banque.principale ? `Elles comptent déjà dans tes soldes, tes dépenses et tes budgets, sauf celles seulement « annoncées ».
      À l'import, la ligne du relevé prend leur place, sans rien compter deux fois, et le relevé de la carte dit qui a acheté quoi.`
    : `Elles ne comptent dans aucun calcul. Importe tes relevés comme d'habitude : chaque ligne quitte alors cette
      liste, et le relevé de la carte dit qui a acheté quoi.`}</p></details>
    ${recentes.length ? `<p class="bq-total">${pluriel(recentes.length, "opération")}, <b class="montant">${euros(total, { signe: true })}</b></p>
      ${liste(recentes.slice(0, PREMIERES))}
      ${recentes.length > PREMIERES ? `<details class="vi-faits"><summary>Voir les ${recentes.length - PREMIERES} autres</summary>${liste(recentes.slice(PREMIERES))}</details>` : ""}`
    : banque.lue_le ? `<p class="an-note">${icone("check")}<span>Rien de nouveau : tes relevés ont tout.</span></p>` : ""}
    ${anciennes.length ? `<details class="vi-faits" id="bq-anciennes"><summary>${pluriel(anciennes.length, "opération plus ancienne", "opérations plus anciennes")}
      sans ligne en face</summary><p class="an-note">${icone("info")}<span>Tes relevés vont plus loin que ces dates, mais aucune ligne n'a ce montant
      à trois jours près : peut-être un relevé manquant, ou un achat annulé.</span></p>${liste(anciennes)}</details>` : ""}
  </section>`;
}

export function brancher(conteneur, redessiner) {
  conteneur.querySelector("[data-action=lire-banque]")?.addEventListener("click", async (e) => {
    const bouton = e.currentTarget;
    bouton.disabled = true;
    bouton.lastChild.textContent = "Lecture…";
    await lireLaBanque();
    if (bouton.isConnected) await redessiner();
  });
}

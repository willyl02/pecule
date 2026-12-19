// Budget : d'où vient l'argent de l'année et où il va (docs/reference/budget-flux.md). Vision budget, année
// choisie. Chaque catégorie de dépense se range dans un bloc ; on peut forcer ce bloc ligne par ligne.
import * as api from "../api.js";
import { echapper, euros } from "../format.js";
import { icone } from "../icones.js";
import { contexte } from "../cartes/index.js";
import { afficherZone, outilsVue } from "../cartes/vue.js";
import { NOMS, donneesBudget } from "../cartes/budget.js";

const POURCENT = new Intl.NumberFormat("fr-FR", { style: "percent", minimumFractionDigits: 1, maximumFractionDigits: 1 });
const pourcent = (x) => (x === null || x === undefined ? "–" : POURCENT.format(x).replace(/\s/g, " "));
const montant = (v) => (v ? `<span class="montant">${euros(v)}</span>` : '<span class="an-zero">–</span>');

function lire(texte) {
  return `<details class="tb-lire"><summary>${icone("info")}Comment lire</summary>${texte}</details>`;
}

function tuiles(s) {
  const t = (cle, titre, valeur, note, classe = "") => `<div class="tb-tuile" data-indicateur="${cle}">
      <span class="tb-titre">${titre}</span>
      <b class="tb-valeur montant ${classe}" data-valeur="${valeur}">${euros(valeur, cle === "solde" ? { signe: true } : {})}</b>
      ${note ? `<small>${note}</small>` : ""}</div>`;
  const equilibre = s.solde < 0
    ? t("tresorerie_mobilisee", "Trésorerie mobilisée", s.tresorerie_mobilisee, "prise sur le compte pour couvrir le déficit")
    : t("non_affecte", "Non affecté", s.non_affecte, "l'excédent de l'année, encore libre");
  return `<div class="tb-tuiles" id="bu-tuiles">
      ${t("revenus", "Revenus", s.revenus, "", "revenu")}
      ${t("depenses", "Dépenses", s.depenses, "")}
      ${t("solde", "Solde", s.solde, "", s.solde > 0 ? "tb-plus" : s.solde < 0 ? "tb-moins" : "")}
      ${equilibre}
      ${t("incompressible", "Socle incompressible", s.incompressible, `${pourcent(s.parts.incompressible)} des dépenses`)}
      ${t("pilotable", "Dépenses pilotables", s.pilotable, `${pourcent(s.parts.pilotable)} des dépenses`)}
      ${t("epargne", "Épargne", s.epargne, `${pourcent(s.parts.epargne)} des dépenses`)}
    </div>`;
}

function choixDuBloc(l, nature) {
  const automatique = nature === "Épargne" ? "Automatique (épargne)" : "Automatique (mixte)";
  const options = [["", automatique], ...["incompressible", "pilotable", "epargne", "mixte"].map((b) => [b, NOMS[b]])];
  return `<select data-categorie="${echapper(l.categorie)}" aria-label="${echapper(`Bloc de ${l.categorie}`)}">${options.map(([v, libelle]) =>
    `<option value="${v}" ${(l.bloc_force || "") === v ? "selected" : ""}>${echapper(libelle)}</option>`).join("")}</select>`;
}

function tableau(f, natures) {
  const lignes = f.categories.filter((l) => l.type !== "Revenu" || l.depense > 0);
  const corps = lignes.map((l) => `<tr class="${l.depense ? "" : "bu-vide"}">
      <th scope="row">${echapper(l.categorie)}</th>
      <td class="num">${montant(l.depense)}</td>
      <td class="num">${montant(l.recurrent)}</td>
      <td class="bu-choix">${choixDuBloc(l, natures[l.categorie])}</td>
      <td class="num">${montant(l.incompressible)}</td>
      <td class="num">${montant(l.pilotable)}</td>
      <td class="num">${montant(l.epargne)}</td>
    </tr>`).join("");
  const s = f.synthese;
  const horsListe = s.hors_liste_depense ? `<tr class="bu-hors-liste"><th scope="row">Hors liste</th>
      <td class="num">${montant(s.hors_liste_depense)}</td><td></td><td class="bu-note">toujours pilotable</td>
      <td class="num">${montant(0)}</td><td class="num">${montant(s.hors_liste_depense)}</td><td class="num">${montant(0)}</td></tr>` : "";
  return `<div class="cp-defile"><table class="table bu-table" id="bu-table">
      <thead><tr><th scope="col">Catégorie</th><th scope="col" class="num">Dépense</th><th scope="col" class="num">Récurrent</th>
        <th scope="col">Bloc</th><th scope="col" class="num">Incompressible</th><th scope="col" class="num">Pilotable</th>
        <th scope="col" class="num">Épargne</th></tr></thead>
      <tbody>${corps}${horsListe}</tbody>
      <tfoot><tr><th scope="row">Total</th><td class="num">${montant(s.depenses)}</td><td></td><td></td>
        <td class="num">${montant(s.incompressible)}</td><td class="num">${montant(s.pilotable)}</td><td class="num">${montant(s.epargne)}</td></tr></tfoot>
    </table></div>`;
}

export async function afficher(conteneur, parametres) {
  const annee = parametres.annee;
  const ctx = contexte({ annee, page: "budget" });
  const [f, categories] = await Promise.all([donneesBudget(ctx), api.get("/api/categories")]);
  const natures = Object.fromEntries(categories.map((c) => [c.nom, c.nature]));
  conteneur.innerHTML = `
    <div class="head"><div><h1>Budget</h1>
      <div class="head-sub">D'où vient l'argent de ${annee} et où il va : le socle incompressible, les dépenses pilotables
        et l'épargne (vision budget).</div></div></div>
    ${tuiles(f.synthese)}
    <div class="an-pile">
      <div class="carte-grille" id="bu-cartes"></div>
      <section class="card tb-carte"><h2>Par catégorie</h2>
        ${lire(`<p>En automatique, une catégorie de nature Épargne va en épargne ; les autres sont mixtes : la part couverte
          par leurs charges récurrentes de l'année est incompressible, le reste pilotable. Le choix du bloc force une
          catégorie dans un bloc, pour toutes les années, et s'enregistre aussitôt. « Hors liste » : les dépenses dont la
          catégorie n'est plus dans tes catégories.</p>`)}
        ${tableau(f, natures)}
      </section>
    </div>`;
  outilsVue(conteneur, "budget", () => afficher(conteneur, parametres));
  afficherZone(conteneur.querySelector("#bu-cartes"), "budget", ctx);   // sans l'attendre : le tableau répond tout de suite
  conteneur.querySelectorAll("#bu-table select[data-categorie]").forEach((choix) => choix.addEventListener("change", async () => {
    choix.disabled = true;
    try {
      await api.put("/api/budget/blocs", { categorie: choix.dataset.categorie, bloc: choix.value || null });
    } catch (err) {
      api.toast(err.message, "erreur");
    }
    const defilement = window.scrollY;
    await afficher(conteneur, parametres);
    window.scrollTo(0, defilement);
  }));
}

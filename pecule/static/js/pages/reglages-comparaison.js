// Comparaison avec le classeur : les chiffres du classeur repris face à ceux de Pécule, au centime près.
// Un tableau par bloc ; vert si égal, rouge avec l'écart sinon.
import * as api from "../api.js";
import { dateCourte, echapper, euros } from "../format.js";
import { icone } from "../icones.js";

function valeur(v, unite) {
  if (v === null || v === undefined) return `<span class="cl-vide">vide</span>`;
  if (typeof v === "string") return echapper(unite === "date" ? dateCourte(v) : v);
  if (unite === "nombre") return v.toLocaleString("fr-FR");
  return euros(v, { centimes: true });
}

function ecart(l) {
  if (l.egal) return `<span class="cp-ok">${icone("check")}<span class="sr-only">identique</span></span>`;
  if (l.ecart === null) return `<span class="cp-ko">différent</span>`;
  return `<span class="cp-ko">${l.unite === "nombre" ? (l.ecart > 0 ? "+" : "") + l.ecart.toLocaleString("fr-FR") : euros(l.ecart, { signe: true, centimes: true })}</span>`;
}

export async function afficherComparaison(boite) {
  boite.innerHTML = `<p class="cl-vide">Comparaison en cours…</p>`;
  let r;
  try {
    r = await api.get("/api/reprise/comparaison");
  } catch (e) {
    boite.innerHTML = "";
    api.toast(e.message, "erreur");
    return;
  }
  const blocs = [...new Set(r.lignes.map((l) => l.bloc))];
  const tout = r.identiques === r.total;
  boite.innerHTML = `<div class="card cp">
      <h3 class="${tout ? "cp-tout" : "cp-pas-tout"}">${icone(tout ? "check" : "warning")}${r.identiques.toLocaleString("fr-FR")}
        chiffre${r.identiques > 1 ? "s" : ""} identique${r.identiques > 1 ? "s" : ""} sur ${r.total.toLocaleString("fr-FR")}</h3>
      <p class="st-intro">Écart = Pécule − classeur. Le classeur lu est la copie gardée par la dernière reprise.
        La projection du mois, la prévision et les échelonnés sont calculés au jour du dernier enregistrement du
        classeur, comme ses formules.</p>
      ${blocs.map((b) => `<section class="cp-bloc"><h4>${echapper(b)}</h4><div class="cp-defile"><table class="table cp-table">
        <thead><tr><th>Chiffre</th><th class="num">Classeur</th><th class="num">Pécule</th><th class="num">Écart</th></tr></thead>
        <tbody>${r.lignes.filter((l) => l.bloc === b).map((l) => `<tr class="${l.egal ? "cp-egal" : "cp-different"}">
          <td>${echapper(l.libelle)}</td><td class="num">${valeur(l.excel, l.unite)}</td>
          <td class="num">${valeur(l.pecule, l.unite)}</td><td class="num">${ecart(l)}</td></tr>`).join("")}</tbody>
      </table></div></section>`).join("")}
    </div>`;
}

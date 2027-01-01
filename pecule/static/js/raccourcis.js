// Les raccourcis clavier : « ? » montre la liste ; G puis une lettre ouvre une page. Ils se taisent pendant qu'on écrit
// dans un champ, et laissent au navigateur tout ce qui se fait avec Ctrl, Alt ou ⌘.
import { echapper } from "./format.js";

const ALLER = { t: "tableau-de-bord", p: "prevision", d: "rappels", j: "journal", l: "classer", i: "importer", c: "charges",
  r: "revenus", b: "bilan", a: "analyse", v: "comparer", u: "budget", e: "epargne", k: "credits", o: "comptes",
  s: "surveillance", m: "patrimoine", g: "reglages", h: "aide" };
const DELAI = 1500;

function occupe(e) {
  const t = e.target;
  return e.ctrlKey || e.metaKey || e.altKey || e.defaultPrevented || t.isContentEditable
    || ["INPUT", "TEXTAREA", "SELECT"].includes(t.tagName) || Boolean(document.querySelector("dialog[open], .palette:not([hidden])"));
}

/** `pages` : () => les pages prêtes, par identifiant ; `gestes` : { touche: [ce qu'elle fait, fonction] }. */
export function installerRaccourcis({ pages, gestes }) {
  let attend = 0;   // jusqu'à quand une lettre suit le G
  document.addEventListener("keydown", (e) => {
    if (occupe(e)) return;
    const touche = e.key.toLowerCase();
    if (Date.now() < attend) {
      attend = 0;
      if (pages()[ALLER[touche]]?.pret) { e.preventDefault(); location.hash = `#/${ALLER[touche]}`; }
      return;
    }
    if (touche === "g") { attend = Date.now() + DELAI; return; }
    if (touche === "?") { e.preventDefault(); montrer(pages(), gestes); return; }
    if (gestes[touche]) { e.preventDefault(); gestes[touche][1](); }
  });
}

export function montrer(pages, gestes) {
  document.getElementById("raccourcis")?.remove();
  const d = document.createElement("dialog");
  d.className = "ma-dialogue raccourcis";
  d.id = "raccourcis";
  d.setAttribute("aria-label", "Raccourcis clavier");
  const ligne = (touches, texte) => `<li><span>${touches.map((t) => `<kbd>${echapper(t)}</kbd>`).join(" ")}</span>${echapper(texte)}</li>`;
  d.innerHTML = `<h2>Raccourcis clavier</h2>
    <ul>${ligne(["Ctrl", "K"], "Chercher une page, une opération, une aide")}
      ${Object.entries(gestes).map(([t, [texte]]) => ligne([t.toUpperCase()], texte)).join("")}
      ${ligne(["?"], "Montrer cette liste")}</ul>
    <h3>Aller à une page : G, puis la lettre</h3>
    <ul class="ra-pages">${Object.entries(ALLER).filter(([, id]) => pages[id]?.pret).map(([t, id]) => ligne(["G", t.toUpperCase()], pages[id].complet)).join("")}</ul>
    <form method="dialog"><button class="btn btn-primary">Fermer</button></form>`;
  d.addEventListener("close", () => d.remove());
  d.addEventListener("click", (e) => { if (e.target === d) d.close(); });
  document.body.append(d);
  d.showModal();
}

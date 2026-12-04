// Aide de Pécule : un guide court et une FAQ (complétée au fil des lots).
import { icone } from "../icones.js";

const QUESTIONS = [
  ["Où sont mes données ?",
   "Sur ce PC seulement, dans le dossier de Pécule de ta session Windows. Rien ne part sur internet : le téléphone passe par Tailscale, le réseau privé du foyer."],
  ["Pourquoi certaines pages disent « arrive avec le lot … » ?",
   "Pécule reprend le classeur page par page, en cinq lots. Chaque lot arrive par une mise à jour ; les pages déjà livrées restent telles quelles."],
  ["Comment ouvrir Pécule sur mon téléphone ?",
   "Avec Tailscale, installé sur le PC et sur le téléphone. La marche à suivre complète arrive avec Réglages → Sur ton téléphone."],
  ["Nous sommes deux : comment Pécule sait qui fait quoi ?",
   "Chacun se connecte à Tailscale avec son propre compte ; Réglages → Personnes associe chaque compte à une personne. Sur le PC lui-même, c'est la personne « ce PC »."],
  ["Je cherche une page",
   "Appuie sur Ctrl + K (ou ⌘ + K sur un Mac), tape quelques lettres, puis Entrée."],
];

export function afficher(conteneur) {
  conteneur.innerHTML = `<div class="head"><div><h1>Aide</h1>
      <div class="head-sub">Pécule tient les finances du foyer : le journal des opérations, l'import des relevés, et bientôt
      le tableau de bord, la prévision et le reste du classeur.</div></div></div>
    <div class="cards" style="max-width:820px">${QUESTIONS.map(([q, r]) => `<details class="card"><summary><b>${q}</b></summary>
      <p>${r}</p></details>`).join("")}</div>
    <p class="callout" style="max-width:820px;margin-top:18px">${icone("info")} Une question sans réponse ici ? Note-la : la FAQ
      s'enrichit à chaque lot.</p>`;
}

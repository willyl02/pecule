// Accès à l'API locale de Pécule. Toute requête qui modifie quelque chose porte l'en-tête
// X-Pecule, exigé par le serveur (un formulaire d'un autre site ne peut pas l'ajouter).

async function lireErreur(reponse) {
  let donnees = null;
  try { donnees = await reponse.json(); } catch (e) { /* réponse non JSON */ }
  const detail = donnees?.detail ?? `${reponse.status}`;
  const erreur = new Error(typeof detail === "string" ? detail : JSON.stringify(detail));
  erreur.statut = reponse.status;   // pour distinguer un conflit (409) d'une autre erreur
  return erreur;
}

async function requete(methode, url, corps) {
  const options = { method: methode, headers: { Accept: "application/json" } };
  if (methode !== "GET") {
    options.headers["X-Pecule"] = "1";
    if (corps !== undefined) {
      options.headers["Content-Type"] = "application/json";
      options.body = JSON.stringify(corps);
    }
  }
  const reponse = await fetch(url, options);
  if (!reponse.ok) throw await lireErreur(reponse);
  return reponse.status === 204 ? null : reponse.json();
}

export const get = (url) => requete("GET", url);
export const post = (url, corps) => requete("POST", url, corps ?? {});
export const put = (url, corps) => requete("PUT", url, corps ?? {});
export const patch = (url, corps) => requete("PATCH", url, corps ?? {});
export const del = (url) => requete("DELETE", url);

/** Envoi de fichiers (formulaire multipart). */
export async function envoyer(url, formulaire) {
  const reponse = await fetch(url, { method: "POST", headers: { "X-Pecule": "1", Accept: "application/json" }, body: formulaire });
  if (!reponse.ok) throw await lireErreur(reponse);
  return reponse.json();
}

/** Petit message en bas à droite ; genre : "info", "ok" ou "erreur". */
export function toast(texte, genre = "info") {
  const boite = document.createElement("div");
  boite.className = `toast${genre === "info" ? "" : ` ${genre}`}`;
  boite.setAttribute("role", genre === "erreur" ? "alert" : "status");
  boite.textContent = texte;
  document.getElementById("toasts").appendChild(boite);
  setTimeout(() => boite.remove(), genre === "erreur" ? 7000 : 4500);
}

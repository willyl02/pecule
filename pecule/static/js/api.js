// Accès à l'API locale de Rubaro. Toute requête qui modifie quelque chose porte l'en-tête
// X-Pecule, exigé par le serveur (un formulaire d'un autre site ne peut pas l'ajouter).

async function lireErreur(reponse) {
  let donnees = null;
  try { donnees = await reponse.json(); } catch (e) { /* réponse non JSON */ }
  const detail = donnees?.detail ?? `${reponse.status}`;
  const erreur = new Error(typeof detail === "string" ? detail : JSON.stringify(detail));
  erreur.statut = reponse.status;   // pour distinguer un conflit (409) d'une autre erreur
  return erreur;
}

/** `fetch`, avec une phrase claire quand rien n'est revenu de Rubaro (le navigateur dit alors « Failed to fetch »). */
async function appeler(url, options) {
  try {
    return await fetch(url, options);
  } catch (err) {
    const erreur = new Error("Rubaro n'a pas répondu : réessaie dans un instant.");
    erreur.reseau = true;
    erreur.cause = err;
    throw erreur;
  }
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
  const reponse = await appeler(url, options);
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
  const reponse = await appeler(url, { method: "POST", headers: { "X-Pecule": "1", Accept: "application/json" }, body: formulaire });
  if (!reponse.ok) throw await lireErreur(reponse);
  return reponse.json();
}

const PAUSES = [300, 1200, 3000];   // avant chaque nouvel envoi (ms) : le temps qu'un antivirus rende les fichiers

/** Le fichier recopié en mémoire ; s'il est illisible, le fichier lui-même (un nouvel envoi a encore sa chance). */
async function copier(fichier) {
  try {
    return new File([await fichier.arrayBuffer()], fichier.name, { type: fichier.type });
  } catch {
    return fichier;
  }
}

/** Fait lire des fichiers par Rubaro (relevés, PDF). Rien n'est écrit : un envoi perdu peut donc être refait.
 *
 * À appeler dans l'événement même du choix ou du dépôt : l'envoi et la copie en mémoire partent aussitôt. Un fichier
 * choisi reste sur le disque ; s'il y change ou disparaît avant d'être parti (antivirus, dossier synchronisé,
 * téléchargement à peine fini), le navigateur refuse de l'envoyer jusqu'à ce qu'on le choisisse à nouveau. La copie
 * prend alors le relais. Si rien ne passe, l'erreur garde les `fichiers` pour réessayer plus tard, et dit si l'un
 * d'eux est `illisible` (seul un nouveau choix le débloquera). */
export async function faireLire(url, choisis) {
  const originaux = [...choisis];
  const copies = Promise.all(originaux.map(copier));
  let fichiers = originaux;
  for (let essai = 0; ; essai++) {
    const formulaire = new FormData();
    for (const f of fichiers) formulaire.append("fichiers", f, f.name);
    try {
      return await envoyer(url, formulaire);
    } catch (err) {
      if (!err.reseau) throw err;   // Rubaro a répondu : son message dit ce qui ne va pas
      fichiers = await copies;
      if (essai === PAUSES.length) {
        err.message = `Le navigateur n'a pas réussi à envoyer ${fichiers.length > 1 ? `tes ${fichiers.length} fichiers` : "ton fichier"} à Rubaro.`;
        err.fichiers = fichiers;
        err.illisible = fichiers.some((f, i) => f === originaux[i]);
        throw err;
      }
      await new Promise((ok) => { setTimeout(ok, PAUSES[essai]); });
    }
  }
}

/** Petit message en bas à droite ; genre : "info", "ok" ou "erreur". */
/** `action`, facultative : un bouton dans le message, `{ texte, faire }`. */
export function toast(texte, genre = "info", action = null) {
  const boite = document.createElement("div");
  boite.className = `toast${genre === "info" ? "" : ` ${genre}`}`;
  boite.setAttribute("role", genre === "erreur" ? "alert" : "status");
  boite.textContent = texte;
  if (action) {
    const bouton = document.createElement("button");
    bouton.type = "button";
    bouton.className = "toast-action";
    bouton.textContent = action.texte;
    bouton.addEventListener("click", () => { boite.remove(); action.faire(); });
    boite.append(" ", bouton);
  }
  document.getElementById("toasts").appendChild(boite);
  setTimeout(() => boite.remove(), genre === "erreur" || action ? 7000 : 4500);
}

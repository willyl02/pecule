# Pécule

Les finances du foyer, sur ton PC : le journal des opérations, l'import des relevés bancaires, la prévision,
les charges, les analyses, l'eau, l'électricité et les impôts. Pécule tourne sur ton PC Windows, s'ouvre
dans sa propre fenêtre et sur ton téléphone par Tailscale. **Tes données restent chez toi** : ce dépôt ne
contient que le programme.

Livré, les dix lots : le socle (journal, import, reprise du classeur, sauvegardes), le tableau de bord, la
prévision, les charges, les revenus et les paiements échelonnés, les pages pour comprendre (analyse, tendances,
explorateur, budget, graphiques), les cartes et PayPal, ce qui est à vérifier, l'épargne, l'eau, l'électricité et les
impôts (taxe foncière, fiscalité locale, impôt sur le revenu), et pour voir clair : le reste à vivre du mois,
le calendrier des prélèvements, le patrimoine et le bilan du mois avec l'analyse de Claude ; et à ma façon :
le Tableau de bord composé de ses cartes préférées, les palettes de couleurs ; enfin la lecture des factures
et des avis en PDF, qui pré-remplit les pages Eau, Électricité et Impôts ; et mes tuiles : un Tableau de bord
réglable tuile par tuile (largeur, hauteur, titre), des courbes et des chiffres sur ce que tu veux suivre, et des
styles d'apparence clairs et sombres, dont le tien ; enfin les projets d'épargne (combien mettre de côté par
mois, quand le projet sera atteint) et les hypothèses « Et si… » de la prévision. Depuis : les crédits, les budgets du mois
en direct, la cagnotte des dépenses prévues, « Qui achète quoi », le partage d'une opération et le bilan de l'année à
imprimer ; les rappels et ce qui reste à traiter, la comparaison de deux périodes, les fichiers des autres banques (OFX, QIF,
CAMT.053, CSV, Excel), le patrimoine des années qui viennent, et un menu rangé par thèmes. La conception est dans `docs/superpowers/specs/`,
l'historique dans `CHANGELOG.md`.

## Poser tes questions à Claude

En tête du Tableau de bord, la tuile **Demander à Claude** est une messagerie : Claude répond aux questions sur
l'épargne, les revenus, les dépenses, les imports… en lisant Pécule avec les mêmes outils que ci-dessous. Elle
demande une clé d'API Claude (**Réglages → Claude → Claude dans Pécule**, depuis le PC), rangée dans le dossier de
données (`claude-api.json`), hors de la base et des sauvegardes ; à défaut, Pécule lit `ANTHROPIC_API_KEY`. Le modèle
(Opus 5.5 par défaut, Sonnet 5.5, Haiku 5.5, Fable 5.2) et la fréquence de l'analyse du bilan (jamais, après l'import
d'un mois complet, ou chaque mois à partir d'un jour) se règlent au même endroit.

Pécule peut se relier à **Claude Desktop**, installé sur le même PC : **Réglages → Claude → Relier à Claude
Desktop**. Claude lit alors le journal, la prévision, les analyses, les cartes, la surveillance, l'épargne, l'eau,
l'électricité, la fiscalité, le bilan du mois et de l'année, les budgets, les rappels, le patrimoine et les projets d'épargne (35 outils) pour
répondre (« combien en courses ce trimestre ? »), sans rien pouvoir modifier, sauf écrire l'analyse du bilan du mois
(commande « Bilan du mois ») : le connecteur (`python -m pecule --mcp`) ouvre la base en lecture seule pour tout le
reste. Ce que Claude lit pour répondre part dans la conversation avec Claude. « Retirer », ou la désinstallation de
Pécule, enlève Pécule de la configuration de Claude Desktop.

## Installer

Télécharge `Pecule-Setup-<version>.exe` depuis la page *Releases* du dépôt et double-clique dessus (pas besoin
d'être administrateur ; l'installateur n'est pas signé : « Informations complémentaires » → « Exécuter quand même »).
Le programme va dans `%LOCALAPPDATA%\Programs\Pecule`, tes données dans `%LOCALAPPDATA%\Pecule` ; une mise à jour
ou une désinstallation ne touche jamais aux données.

Ensuite, Pécule se met à jour depuis **Réglages → Mises à jour** (canal stable ou bêta) : il vérifie l'empreinte
SHA-256 de l'installateur, fait une sauvegarde, s'installe et se relance tout seul. Quand une version sort,
« Une nouvelle version est disponible ! » s'affiche en haut à droite : un clic montre les nouveautés et l'installe.

## Développer

```
uv sync
uv run pytest -q
uv run python -m pecule --demo            # un foyer inventé, dans une base temporaire
uv run python -m pecule --serve           # le serveur seul, sur http://127.0.0.1:8771
```

Le parcours complet (`tests/e2e`) pilote un vrai Chromium : `uv run playwright install chromium` l'installe ; sans lui,
ces tests sont sautés. `PECULE_CAPTURES=<dossier>` y garde les captures d'écran (PC et téléphone).

L'installateur se construit sous Windows (`packaging\build.ps1`, uv et Inno Setup 6) ; le workflow *Windows* de
GitHub Actions le construit, l'essaie (installation, relance, mise à jour, désinstallation) et publie la version.

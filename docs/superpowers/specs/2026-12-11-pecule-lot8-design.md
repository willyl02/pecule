# Pécule — lot 8 « Lire les PDF » : conception

Date : 11 décembre 2026. Fait suite au lot 7 (« À ma façon »).

## 1. Pourquoi

Aujourd'hui, chaque facture d'eau ou d'électricité, chaque avis de taxe foncière ou d'impôt sur le revenu et chaque
échéancier du service déchets se recopie à la main dans Pécule, ligne par ligne. Le foyer veut **déposer le PDF** et
que Pécule **remplisse le formulaire** à sa place, puis **vérifier et confirmer** avant d'enregistrer.

## 2. Ce que le lot livre

1. **Lire un PDF** dans les pages Eau, Électricité et Fiscalité (bouton « Lire un PDF »), et dans la page Importer, qui
   accepte déjà plusieurs fichiers d'un coup : Pécule reconnaît le document, en tire les chiffres et ouvre le
   formulaire de saisie existant, **pré-rempli**.
2. Cinq lecteurs : facture d'eau, facture d'électricité (heures pleines et heures creuses), avis de taxe foncière,
   avis d'impôt sur le revenu, échéancier du service déchets.
3. Un **aperçu à confirmer** : les champs lus, ceux qui manquent, et rien d'écrit avant « Enregistrer ».
4. Version **0.8.0** : Aide, README, CHANGELOG.

## 3. Non-objectifs, anti-objectifs

Non-objectifs :
- **Garder le PDF** : Pécule lit les chiffres puis oublie le fichier ; il ne le copie nulle part (décision du foyer).
- La reconnaissance de texte dans une image (OCR) : les documents du foyer sont des PDF à texte.
- Un document qu'aucun lecteur ne reconnaît : Pécule le dit, la saisie à la main reste possible. Un nouveau
  fournisseur (après un déménagement) demandera un nouveau lecteur, sur un exemple.
- Les relevés bancaires en PDF : l'import des relevés ne change pas.
- Faire lire le PDF par Claude (approche écartée, § 5) ; le connecteur ne change pas (24 outils).

Anti-objectifs :
- **Un montant écrit sans que la personne l'ait vu et confirmé.**
- Un chiffre lu de travers présenté comme sûr : un champ que le lecteur n'a pas trouvé reste vide et le dit ; un
  contrôle qui ne tombe pas juste (le total des blocs face au total imprimé) est signalé dans l'aperçu.
- **Une donnée personnelle dans le dépôt** : ni nom de fournisseur, ni numéro (client, contrat, compteur, facture),
  ni adresse. Les lecteurs reconnaissent un document par ses **libellés de structure** (« Total TTC »,
  « Revenu fiscal de référence »…), jamais par un nom de marque ; les tests utilisent des PDF inventés.
- Le PDF qui part ailleurs que sur le PC : tout se lit sur place.

## 4. Contraintes

Celles du design général : interface en français, tutoiement, 375 px, montants en centimes entiers, deux personnes
aux mêmes droits (la lecture marche depuis le téléphone, en déposant un fichier), toute écriture notée dans le journal
des actions, aucune ressource chargée depuis internet.

Une dépendance nouvelle à l'exécution : **pypdf** (Python pur, licence BSD), embarquée dans l'installateur Windows ;
l'essai Windows vérifie qu'un PDF inventé se lit avec Pécule installé. Pour les tests seulement, une bibliothèque qui
fabrique les PDF inventés (au choix du bâtisseur, en dépendance de développement).

## 5. Approches considérées

- **A. Lecture locale (retenue)** : pypdf extrait le texte de chaque page ; un lecteur par type de document en tire
  les chiffres ; le formulaire existant s'ouvre pré-rempli ; la personne confirme.
- B. Faire lire le PDF par Claude Desktop : écartée ; les chiffres partiraient chez Claude, et le connecteur devrait
  écrire des montants, ce que le lot 6 a exclu.
- Écartée d'emblée : l'outil `pdftotext` (Poppler), qui demanderait d'embarquer un programme Windows de plus.

**Constat sur les documents du foyer** (essai fait sur place, sans rien garder) : les neuf PDF sont à texte ; pypdf
les lit, mais **espace les mots autrement** selon le document (des espaces doublés sur l'un, des mots collés sur un
autre : « Total DISTRIBUTIONDEL'EAU »). Les lecteurs doivent donc **reconnaître les libellés sans tenir compte des
espaces** et lire les nombres au format français (« 1 234,56 », « 7,16% »).

## 6. La conception

### 6.1 Le parcours

1. La personne choisit ou dépose un ou plusieurs PDF (page Importer, ou « Lire un PDF » dans Eau, Électricité,
   Fiscalité).
2. Le PDF part vers Pécule, qui le lit **en mémoire** et ne l'écrit nulle part.
3. Pour chaque fichier, l'aperçu dit ce qui a été reconnu (« Facture d'eau du 9 décembre 2025 », « Avis d'impôt
   2026 sur les revenus 2025 ») et propose « Vérifier et enregistrer », qui ouvre le formulaire existant de la bonne
   page, pré-rempli ; ou dit pourquoi il ne peut rien en faire :
   - « Ce document n'est pas reconnu : saisis-le à la main » ;
   - « Ce PDF ne contient pas de texte (une image scannée ?) » ;
   - « Document reconnu, mais rien à enregistrer » (par exemple une facture d'électricité qui n'est qu'un avoir, sans
     relevé de compteur) ;
   - « Déjà enregistré » quand une facture de même date et même fin de période, ou l'avis de la même année, existe :
     le formulaire s'ouvre alors en modification de l'existant.
4. Dans le formulaire pré-rempli : les champs trouvés sont marqués « lu dans le PDF » ; ceux qui manquent restent
   vides et sont signalés ; les contrôles déjà faits par la page (total calculé face au total imprimé, chaîne des
   index) s'affichent avant l'enregistrement. Rien n'est écrit avant « Enregistrer » ; l'action notée dit « lue dans
   un PDF ».

### 6.2 Ce que chaque lecteur remplit

Les noms des champs sont ceux des formulaires d'aujourd'hui.

| Document | Champs |
|---|---|
| Facture d'eau | date de facture, début et fin de période, index de départ et de fin, montants eau (distribution), assainissement, organismes publics, régularisation s'il y en a, total, mensualité |
| Facture d'électricité | date de facture, début et fin de période, index de départ et de fin **par cadran** (heures pleines, heures creuses ; plusieurs sous-périodes : le premier index de départ et le dernier index de fin), montants abonnement, consommation, services, taxes, TVA, total TTC, mensualité si elle est imprimée |
| Avis de taxe foncière | année, base, taux de la commune, de l'intercommunalité, de la TEOM, de la TSE, de GEMAPI, montant de l'avis |
| Avis d'impôt sur le revenu | année, salaires de chacun, heures supplémentaires de chacun, revenu imposable, revenu fiscal de référence, nombre de parts, impôt net, solde, taux marginal, et ce que l'avis donne du calcul (barème, décote, réductions et crédits, prélèvement à la source) |
| Échéancier du service déchets | année, abonnement, levées supplémentaires de l'année précédente (nombre et prix) et leur régularisation, au sens que leur donne la page Fiscalité locale |

### 6.3 Reconnaître un document

Chaque lecteur dit s'il reconnaît le texte, à partir de **plusieurs libellés de structure** qu'il doit tous trouver
(par exemple, pour l'électricité : « Heures Pleines », « Heures Creuses », « Index début », « Total TTC »). Le premier
lecteur qui reconnaît le texte l'emporte ; deux lecteurs qui le reconnaissent tous les deux est une erreur de
conception que les tests attrapent (chaque document d'essai n'est reconnu que par son lecteur).

### 6.4 Le reste

- Taille d'un PDF : 10 Mo au plus ; au-delà, refusé avec un message. Un PDF protégé par mot de passe : « Ce PDF est
  protégé : ouvre-le et enregistre-le sans mot de passe. »
- Aide : une fiche « Lire une facture ou un avis en PDF ». README et CHANGELOG 0.8.0.
- Les jeux d'essai : un PDF inventé par type de document, qui imite la mise en page et les libellés des vrais (y
  compris les espaces doublés ou collés), avec des montants, des dates et des index inventés ; aucun nom de fournisseur
  réel.

## 7. Laissé au bâtisseur

Les libellés exacts que chaque lecteur cherche (à caler sur les documents du foyer, consultés sur place et jamais
copiés dans le dépôt), l'organisation du code des lecteurs, la forme de l'API de lecture, la mise en page de l'aperçu,
la rédaction des textes.

**À noter pour la construction** : les documents du foyer ne sont gardés que dans le dossier temporaire de la session
où ils ont été déposés. Si la construction se fait dans une autre session, le foyer devra les déposer de nouveau.

## 8. Choix faits par Claude (à vérifier)

1. Nom du lot : « Lire les PDF ». Version 0.8.0.
2. Deux portes d'entrée : « Lire un PDF » dans Eau, Électricité, Fiscalité, et la page Importer (plusieurs fichiers
   d'un coup).
3. L'échéancier du service déchets est lu aussi (il était dans les exemples).
4. Un document déjà enregistré ouvre le formulaire en modification au lieu d'en créer un second.
5. Un champ non trouvé reste vide et signalé, jamais deviné.
6. 10 Mo au plus par PDF.

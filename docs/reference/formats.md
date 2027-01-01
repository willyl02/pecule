# Les formats lus

Trois exports alimentent le journal : le relevé du **compte courant**, le relevé détaillé de chaque **carte à
débit différé**, et le relevé **PayPal**. Pécule lit aussi les fichiers des autres banques (§ 5). Toutes les lignes d'exemple ci-dessous sont inventées.

## 1. Nom des fichiers bancaires

Le classeur refuse tout le lot si un seul nom n'est pas reconnu. Il attendait, découpé sur `_` :

| Morceaux | Forme | Source | Exemple inventé |
|---|---|---|---|
| 3 | `<numéro de compte>_<JJMMAAAA>_<JJMMAAAA>` | `Compte <numéro>` | `00000000001_01032026_31032026.csv` |
| 4 | `carte_<NNNN>_<JJMMAAAA>_<JJMMAAAA>` (« carte » sans casse) | `Carte <NNNN>` | `carte_1111_01032026_31032026.csv` |

La banque a depuis renommé ses exports (`operations_00000000001_01032026_31032026.csv` pour le compte,
`facturettes_1111_01032026_31032026.csv` pour une carte). Pécule lit donc le nom avec souplesse (0.10.1) :

- le nom, sans extension ni suffixe de téléchargement, est découpé sur `_`, les espaces, `.` et `-` ;
- les **deux derniers blocs de 8 chiffres** sont la période (JJMMAAAA) ;
- parmi le reste, le **dernier bloc de chiffres** (au moins 4, éventuellement masqué : `XXXX1111`) est le numéro ;
- un mot `carte`, `cartes`, `cb`, `card`, `facturette(s)` (sans casse ni accents) fait une **carte** : son numéro
  est réduit à ses quatre derniers chiffres ;
- sans un tel mot, un numéro de **quatre chiffres** dont toutes les lignes ont le type d'opération « Carte… » est une
  carte ; sinon c'est un **compte** ;
- deux dates sans numéro, ou moins de deux dates : le nom n'est pas reconnu.

Les anciens noms donnent la même source qu'avant : un relevé renommé va sur le même compte.

- Les deux dates (8 chiffres chacune) sont le **début** et la **fin de la période** couverte par le fichier. Elles
  servent au contrôle de couverture (voir [import.md](import.md)), pas à filtrer les lignes.
- `NNNN` : les quatre derniers chiffres de la carte.
- Le compte de destination d'un relevé de compte est **toujours** le compte nommé `Compte courant`, quel que soit
  le numéro du fichier. Pour une carte, c'est le premier compte de *Paramètres* H dont le nom contient les quatre
  chiffres, sinon `Carte NNNN`.

**Cas limites**
- Un fichier téléchargé deux fois s'appelle souvent `…_31032026 (1).csv` : le dernier morceau ne fait plus 8
  caractères, le classeur refuse le lot. Pécule retire ce suffixe de téléchargement avant d'analyser le nom.
- Une date impossible (`32132026`) n'est pas rejetée par le classeur : Excel la fait déborder sur le mois suivant.
  Pécule la refuse.

## 2. Relevé de compte et relevé de carte (même structure)

- **Séparateur** : deviné sur la première ligne, hors guillemets — `;` s'il est au moins aussi fréquent que `,` et
  la tabulation, puis tabulation, puis `,`, et `;` par défaut. En pratique : `;`.
- **Guillemets** : un `"` ouvre ou ferme une zone où le séparateur ne coupe pas ; les guillemets eux-mêmes sont
  retirés.
- **Encodage** : le classeur lit le fichier en ANSI (Windows-1252). Un fichier réenregistré par Excel reste en
  Windows-1252 ; un export récent peut être en UTF-8 avec BOM. Pécule accepte les trois (UTF-8 avec ou sans BOM,
  Windows-1252).
- **Première ligne** : toujours un en-tête, toujours ignorée. Les lignes vides sont ignorées.
- Une ligne de données doit avoir **au moins 12 champs** ; sinon elle est ignorée.

| N° | Champ | Utilisation |
|---|---|---|
| 1 | Date de comptabilisation | **date de l'opération** au journal ; ligne ignorée si ce n'est pas une date |
| 2 | Libellé simplifié | **libellé** au journal ; base du classement et de la clé de doublon |
| 3 | Libellé de l'opération | remplace le libellé simplifié d'un prélèvement quand lui seul désigne une charge du foyer, à moins de 20 % de son montant |
| 4 | Référence | **référence bancaire** (colonne O) ; tranche les doublons quand elle existe |
| 5 | Informations complémentaires | non lu |
| 6 | Type d'opération | non lu |
| 7 | Catégorie (de la banque) | correspondance bancaire ; commentaire des achats carte |
| 8 | Sous-catégorie (de la banque) | idem |
| 9 | Débit | montant **négatif** (`-12,50`) |
| 10 | Crédit | montant positif |
| 11 | Date d'opération | non lu |
| 12 | Date de valeur | carte : **date de règlement** (colonne N) |
| 13 | Pointage | non lu |

**Montant net** : le champ 9 s'il est renseigné et non nul, sinon le champ 10. Une ligne dont le net vaut 0 est
ignorée. Type : `Dépense` si le net est négatif, `Revenu` sinon ; le journal garde la valeur absolue.

**Lecture d'un nombre** (`ToNombre`) : retirer espaces, espaces insécables, `€` et guillemets ; si la chaîne
contient à la fois `,` et `.`, le **dernier** des deux est la virgule décimale et l'autre est retiré ; sinon `,`
devient `.`. `9 876,54` → 9876.54 ; `9,876.54` → 9876.54 ; `-7,5` → -7.5.

**Lecture d'une date** (`EstDate`) : 6 à 10 caractères, séparateur `/`, `-` ou `.`, trois morceaux numériques.
Premier morceau de 4 chiffres : `AAAA-MM-JJ` ; sinon `JJ/MM/AAAA`, et une année sur deux chiffres devient
`20AA`.

Exemple inventé (relevé de compte) :

```
Date de comptabilisation;Libelle simplifie;Libelle operation;Reference;Informations complementaires;Type operation;Categorie;Sous categorie;Debit;Credit;Date operation;Date de valeur;Pointage operation
03/03/2026;BOULANGERIE DU COIN;CB BOULANGERIE DU COIN 02/03;ABC123456;;Carte;Alimentation;Boulangerie;-4,20;;02/03/2026;03/03/2026;0
05/03/2026;SALAIRE EXEMPLE SA;VIR SALAIRE EXEMPLE SA;DEF654321;;Virement recu;Revenus;Salaires;;2450,00;05/03/2026;05/03/2026;0
06/03/2026;DEBIT DIFFERE CARTE 1111;DEBIT DIFFERE CARTE 1111;;;Prelevement;Banque;Carte;-312,40;;06/03/2026;06/03/2026;0
```

Exemple inventé (relevé de la carte 1111) — la date de valeur est le jour où l'achat sera prélevé :

```
Date de comptabilisation;Libelle simplifie;Libelle operation;Reference;Informations complementaires;Type operation;Categorie;Sous categorie;Debit;Credit;Date operation;Date de valeur;Pointage operation
12/02/2026;LIBRAIRIE EXEMPLE;LIBRAIRIE EXEMPLE;;;Carte;Loisirs;Livres;-18,90;;11/02/2026;06/03/2026;0
14/02/2026;STATION SERVICE;STATION SERVICE;;;Carte;Transport;Carburant;-60,00;;13/02/2026;06/03/2026;0
```

**Cas limites**
- Les libellés d'en-tête ne sont jamais lus : seules les **positions** comptent.
- Un CSV ouvert puis réenregistré par Excel peut perdre les zéros de tête d'une référence purement numérique, et
  écrire les dates `3/3/2026`. Les deux restent lisibles ; la référence altérée ne correspond plus à celle déjà
  au journal, et c'est alors la clé de décompte qui évite le doublon (voir [import.md](import.md)).
- Une ligne de carte sans date de valeur lisible n'a pas de date de règlement.

## 3. Relevé PayPal

- **Encodage** : UTF-8 (avec BOM). **Séparateur** : `,`. Champs entre guillemets.
- Première ligne : en-tête, ignorée. Une ligne doit avoir **au moins 14 champs** et une date lisible en champ 1.

| N° | Champ (en-tête PayPal) | Utilisation |
|---|---|---|
| 1 | Date | date |
| 2 | Heure | heure (texte `HH:MM:SS`), sert à la clé et à retrouver le marchand |
| 3 | Fuseau horaire | non lu |
| 4 | Nom | marchand (souvent vide sur les lignes techniques) |
| 5 | Type | type PayPal brut (« Paiement express », « Virement bancaire sur le compte PayPal »…) |
| 6 | État | « Terminé », « En attente »… |
| 7 | Devise | non lu |
| 8 | Montant | signé : négatif pour un achat, positif pour l'alimentation depuis la banque |
| 14 | Numéro de transaction | identifiant PayPal |

Exemple inventé :

```
"Date","Heure","Fuseau horaire","Nom","Type","État","Devise","Montant","Frais","Net","De l'adresse email","À l'adresse email","Expédition","Numéro de transaction"
"10/03/2026","14:02:11","Europe/Paris","Boutique Exemple","Paiement express","Terminé","EUR","-25,00","0,00","-25,00","","","","1AB23456CD789012E"
"10/03/2026","14:02:11","Europe/Paris","","Virement bancaire sur le compte PayPal","Terminé","EUR","25,00","0,00","25,00","","","","9ZY87654XW321098V"
```

## 4. Collage manuel (feuille *Import CSV*, ancienne méthode)

La feuille *Import CSV* acceptait un relevé collé en colonnes A:E (date, libellé, débit, crédit, montant signé)
puis `TransfererVersJournal`. Net = montant signé s'il existe, sinon `+|crédit|`, sinon `−|débit|`. Cette voie est
remplacée par l'import de fichiers ; Pécule ne la reprend pas.

## 5. Les autres banques (Pécule, 0.35.0)

`imports/formats.py`. Rien n'y est propre à une banque : le contenu décide, pas le nom du fichier. Un fichier peut porter
plusieurs comptes, il donne alors plusieurs relevés.

| Format | Reconnu à | Compte | Période |
|---|---|---|---|
| OFX (1 et 2), QFX | `<OFX>` | `ACCTID` | `DTSTART` / `DTEND` |
| QIF | `!Type:`, `!Account` | le nom du compte, s'il est écrit | celle des opérations |
| CAMT.053 (et .052) | `BkToCstmr…` | IBAN ou autre identifiant | `FrToDt` |
| CSV, texte tabulé, classeur `.xlsx` (première feuille) | ses colonnes | une colonne, une ligne au-dessus, ou le nom du fichier | celle des opérations |

**Un tableau** se lit à partir de la première ligne où l'on trouve une date, et un montant ou un débit et un crédit ; les
noms de colonnes sont comparés sans accents, casse ni parenthèses. Séparateur `;`, tabulation, `,` ou `|` ; UTF-8, UTF-16
ou Windows-1252. Plusieurs tableaux à la suite sont plusieurs comptes. Sans en-têtes, la date, les montants et le libellé
se reconnaissent à leur contenu.

- **Dates** : `JJ/MM/AAAA`, `AAAA-MM-JJ`, `AAAAMMJJ` ; `MM/JJ/AAAA` si la colonne entière ne se lit qu'ainsi.
- **Montants** : le signe décimal est celui qui précède un ou deux chiffres en fin de montant, le plus souvent dans le
  fichier. Un montant sans signe suit la colonne « débit / crédit » s'il y en a une. Les frais sont ajoutés à la dépense.
- **Libellé** : le détail remplace un libellé qu'il prolonge, et complète un libellé passe-partout (« PRLV SEPA »).
- **Laissées de côté, et dites** : les lignes en attente ou annulées, dans une autre monnaie, sans montant.
- Une date ou un montant illisible arrête le fichier, avec le numéro de la ligne : rien ne se perd en silence.
- Le **solde** annoncé est montré dans l'aperçu.

**Le compte qui reçoit** : celui dont le numéro est déclaré (un IBAN contient le numéro), sinon celui choisi la dernière
fois pour ce numéro ou ce genre de fichier, sinon le seul compte courant s'il n'a encore reçu aucun relevé. Autrement
l'aperçu le demande : un compte, un livret ou un nouveau compte. Le choix est gardé avec l'import (`imports.compte_id`,
`empreinte`), comme le sens des montants quand on les a retournés (`inverse`).

**Doublons** : d'un format à l'autre le libellé change. Une ligne est connue si le compte a déjà, ce jour-là, une opération
du même montant qui n'a pas servi ; la référence, à la même date et au même montant, départage deux achats identiques.

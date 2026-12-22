# Ce qui reste à venir

Page propre à Pécule (0.21.0), sans équivalent dans le classeur. Module `pecule/a_venir.py` ; il nourrit la projection du
mois, les revenus et dépenses à venir des douze mois, le mois en cours de la prévision et le découvert à venir.

L'échéancier ([echeancier.md](echeancier.md)) dit quand une charge ou un revenu est **prévu**. Le journal dit ce qui est
**passé**. Cette page dit ce qui est encore **attendu**, et à quelle date.

## 1. Jusqu'où va le relevé (la frontière)

Chaque compte a la date de son propre relevé : le dernier import dont la source porte son numéro (« Compte N »,
« Carte N »). Un compte courant sans numéro prend le dernier relevé de compte, jamais celui d'une carte. Sans relevé
connu : la dernière date du journal. Un relevé de carte plus récent ne fait donc pas disparaître les charges du compte.

## 2. Passée ou attendue

| Origine | Reconnue au journal par |
|---|---|
| charge | son rattachement ([surveillance.md](surveillance.md)), à un montant au plus double ou moitié |
| revenu | son libellé bancaire (sans accents ni majuscules) |
| paiement en plusieurs fois | le nom du marchand, au montant de l'échéance à 10 % près |
| crédit sans charge | ses propres prélèvements ([le raccord des crédits](../../pecule/credits.py)) |

Pour une échéance prévue le jour J :

1. **Passée** si une opération reconnue tombe à 14 jours de J au plus (20 jours si l'échéance ne revient pas tous les
   mois), ou dans le même mois, sauf si c'est plutôt celle du mois d'avant (en retard) ou d'après (en avance).
2. Sinon, **attendue le jour J** si J est après le relevé du compte où elle passe d'habitude.
3. Sinon, elle est **en retard** : attendue au lendemain du relevé, tant que le relevé ne dépasse pas J de plus de
   10 jours. Il faut que l'échéance d'avant ait été vue au journal, ou qu'un libellé bancaire soit donné et que le
   journal n'ait encore rien à ce nom. Une charge que rien ne relie au journal n'est jamais « en retard ».

Une échéance sans jour compte au dernier jour du mois (la tuile la nomme). Une échéance en retard peut glisser dans le mois
suivant.

Exemple inventé : loyer de 800 € prévu le 5, vu en novembre ; relevé du 6 décembre sans loyer → attendu le 7. Relevé du
10 décembre avec un loyer prévu le 12 et passé le 10 → plus rien d'attendu.

## 3. Le reste des budgets

Pour le mois en cours, par catégorie : `max(0, budget prévu − dépenses déjà au journal)`, vision budget. La somme se
répartit sur les jours pas encore relevés ; un mois entièrement relevé n'en a plus. Un mois à venir compte le budget en
entier. Un budget dépassé compte pour zéro (il ne rend pas l'argent aux autres).

## 4. Les crédits qu'aucune charge ne paie

Ils comptent par leur mensualité, de leur début à leur fin estimée, au jour du crédit : « Crédit : nom », catégorie Crédits.
Le taux de charges fixes lit la même liste.

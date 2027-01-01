"""Une fiche de paie inventée, écrite en colonnes comme un vrai bulletin ; tous les chiffres se tiennent."""
from __future__ import annotations

from calendar import monthrange


def _fr(centimes: int) -> str:
    return f"{centimes / 100:.2f}".replace(".", ",")


def _ligne(libelle, *nombres, rappel=False):
    """Les nombres sont alignés à droite sous Quantité, Valeur, Montant (sans virgule, comme sur le bulletin)."""
    colonnes = dict(zip((80, 92, 105)[-len(nombres):], nombres))
    texte = ("RAP   " if rappel else "      ").ljust(15) + libelle
    for bord, n in colonnes.items():
        texte = texte.ljust(bord - len(str(n))) + str(n)
    return texte


def fiche(mois="2026-03", prenom="Personne A", base=200000, brut=(), divers=(), cotisations=40000, impot=5000, saisie=0, *, deux_pages=False,
          nouveau=True, verse="28") -> str:
    """`brut` et `divers` : des (libellé, montant). Rend le texte tel qu'il sort du PDF."""
    a, m = mois.split("-")
    lignes_brut = [_ligne("SALAIRE   DE BASE", 15167, 1300, base)] + [_ligne(l.removeprefix("RAP "), n, rappel=l.startswith("RAP ")) for l, n in brut]
    total = base + sum(n for _, n in brut)
    net_avant = total - cotisations + sum(n for _, n in divers)
    net = net_avant - impot - saisie
    lignes_divers = [_ligne(l, n) for l, n in divers] + ([_ligne("SAISIE SUR SALAIRE", -saisie)] if saisie else [])
    entete = f"{'AUTRES  ELEMENTS DE PAIE' if not nouveau else 'REMBOURSEMENTS  ET DEDUCTIONS DIVERSES':<72}Quantité    Valeur       Montant       Employeur"
    coupe = [f"{'':30}BULLETIN DE PAIE", "51200   VILLE EXEMPLE", f"TAUX D'ACTIVITE {'100,00':>40}", entete] if deux_pages else []
    page = [
        "BULLETIN  DE  PAIEBULLETIN  DE  PAIE", f"{'':60}PERIODE DE PAIEPERIODE DE PAIEDUDU01/{m}/{a}      AUAU   {monthrange(int(a), int(m))[1]}/{m}/{a}",
        f"Société Exemple{'':45}M {prenom.upper()} EXEMPLE", f"SAL TPS PLEIN MENS{_fr(base):>30}   TAUX HORAIRE{'13,00':>20}",
        f"{'ELEMENTS  DE REVENU BRUT':<72}Quantité    Valeur       Montant       Employeur",
        *[l + "      02/03/202602/03/2026770000   000000" for l in lignes_brut],                    # les présences, à droite
        _ligne("SALAIRE  BRUT SOUMIS A COTISATION", total) if nouveau else _ligne("***REMUNERATION   BRUTE***", total),
        f"{'COTISATIONS ET CONTRIBUTIONS':<72}Base        Taux        Salarié       Employeur", _ligne("Retraite Tranche 1", total, 6900, -cotisations),
        *([_ligne("MONTANT   NET  SOCIAL", net_avant - 1000)] if nouveau else []),
        entete, *lignes_divers[:1], *coupe, *lignes_divers[1:], _ligne("***SOLDE  REPOS***", 300), f"{'               MUTUELLE  EXEMPLE':<114}3000",
        f" MONTANT  NET   A  PAYER  AVANT  IMPOT  SUR  LE  REVENU{_fr(net_avant):>80}",
        " dont évolution de la rémunération liée à la suppression des cotisations salariales     12,00",
        f"Paiement effectué le {verse}/{m}/{a} par VIREMENT", f" MONTANT NET A PAYER (en Euros){_fr(net):>60}", f" Total versé par l'employeur{_fr(total * 2):>70}",
        f"de votre dernier bulletin BRUT FISCAL{_fr(total):>20}{_fr(total * 3):>20}  COTISATIONS  SALARIALES{_fr(cotisations):>15}{_fr(cotisations * 3):>15}",
        f"doit figurer sur votre NET FISCAL{_fr(net_avant + 2000):>20}{_fr(net_avant * 3):>20}  COTISATIONS  PATRONALES{_fr(total):>15}{_fr(total * 3):>15}",
        f"déclaration fiscale.  PRELEV. A LA SOURCE{_fr(impot):>20}{_fr(impot * 3):>20}"]
    return "\n".join(page)


def pdf(**options) -> bytes:
    """Un « PDF » dont le texte est le contenu : `extraire` est remplacé par `texte` dans les essais."""
    return b"%PDF" + fiche(**options).encode("utf-8")


def texte(contenu: bytes) -> str:
    return contenu.removeprefix(b"%PDF").decode("utf-8")


def rubriques(mois="2026-05", prenom="Personne B", a_part=False) -> str:
    """L'autre présentation : des colonnes « À déduire » et « À payer », les montants collés à leur taux. Chiffres inventés."""
    a, m = mois.split("-")
    fin = "01" if a_part else str(monthrange(int(a), int(m))[1])
    def r(libelle, quantite="", deduire="", payer=""):          # la colonne se reconnaît à la fin de la ligne
        return f" {libelle}".ljust(70) + f"{quantite:>12}".ljust(50) + (f"{deduire:>15}" if deduire else f"{payer:>50}")
    entete = f" {'RUBRIQUES':<69}QUANTITE{'TAUX':>30}{'A DEDUIRE':>25}{'A PAYER':>37}{'CHARGES PATRONALES':>30}"
    if a_part:
        corps, total, net, imposable, impot, paye = [r("4A10 Intéressement versé", payer="500,00")], "100,0050,00", "-9,00450,00", "470,00", "5,00", "445,00"
    else:
        corps = [r("1A10 -->Coefficient", "400,00"), r("1B20 Salaire base mensuel", "151,67", payer="2\xa0000,00"), r("1C30 Prime 2,0%", payer="100,00"),
                 r("1D40 Prime dimanche conv", "10,00", payer="70,007,000"), r("2A10 Absence congés payés", "2,00", "300,00"),
                 r("2B20 Indemnité congés payés", "2,00", payer="330,00"), r("2C30 Acpt. prime annuelle NonCad.", "100,00", payer="100,000,025"),
                 r("TOTAL BRUT", deduire="2\xa0300,00"), r("Complémentaire Tranche 1", "2\xa0300,00", "118,133,1500"),
                 r("3A10 Heures suppl non imposables", deduire="50,00"), r("3B20 Retenue Chèques vacances", deduire="20,00")]
        total, net, imposable, impot, paye = "1\xa0200,00500,00", "54,991\xa0780,00", "1\xa0900,00", "20,00", "1\xa0760,00"
    return "\n".join([
        f"{'BULLETIN DE PAIE':>30}", f"   PAIE DU   01/{m}/{a}     AU   {fin}/{m}/{a}", f"{'':60}MME {prenom.upper()}Heures payées :151,67", entete, *corps,
        f" TOTAL DES COTISATIONS ET CONTRIBUTIONS{total:>100}", r("NET IMPOSABLE", payer=imposable), r("5A10 Montant net social", payer=imposable),
        f" NET A PAYER AVANT IMPOT SUR LE REVENUDont évolution de la rémunération{net:>90}",
        f" Impôt sur le revenu prélevé à la source{imposable:>60}{'1,00':>20}{impot:>20}{'99,00':>20}",
        f"{'NET A PAYER AU SALARIE':>120}{'Total versé par lemployeur':>40}", " Mode de Règlement :   Virement",
        f" Payé Le :  {monthrange(int(a), int(m))[1]}/{m}/{a}{paye:>90}{'3 500,00' if not a_part else '600,00':>50}"])

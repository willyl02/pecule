"""L'épargne : les livrets du foyer, leur solde au 1er janvier et leur solde relevé par année, les versements et
retraits de l'année d'après leur couple (catégorie, sous-catégorie), les intérêts projetés et le contrôle
d'attribution (docs/reference/epargne.md).

Les intérêts supposent les versements nets placés en moyenne à mi-année : `taux × début + taux × (versements −
retraits) / 2`, arrondi au centime comme ARRONDI d'Excel. Un solde au 1er janvier non saisi reprend le solde projeté
au 31 décembre de l'année précédente, de proche en proche depuis la dernière année saisie.

Sur les jours couverts par un relevé de la banque importé pour le livret (`releves_livrets`), ses mouvements remplacent
ceux du journal. Le solde vu à la banque début janvier donne aussi le relevé au 31 décembre d'avant, et donc, quand la
banque couvre toute l'année, les intérêts réellement versés.
"""
from __future__ import annotations

import calendar
import sqlite3
from datetime import date
from decimal import ROUND_HALF_UP, Decimal

from . import actions, echeancier, recurrent, referentiels, surveillance
from .argent import diviser
from .db import transaction

MAINTENANT = "strftime('%Y-%m-%dT%H:%M:%S', 'now', 'localtime')"
HYPOTHESE_TAUX = "taux_livret_a"
# Les types proposés à la création d'un livret ; « Autre » pour le reste. Un type ne fixe pas de taux : les taux
# réglementés changent, le taux se règle dans les Hypothèses (Livret A) ou sur le livret (taux propre).
TYPES = ("Livret A", "LDDS", "LEP", "Livret Jeune", "Livret enfant", "Compte sur livret", "CEL", "PEL",
         "Compte courant", "Autre")
# Les plafonds réglementaires de versements (centimes), proposés quand on choisit le type : ils se corrigent dans le
# formulaire (un livret de banque a le sien, un plafond peut changer).
PLAFONDS_USUELS = {"Livret A": 2295000, "LDDS": 1200000, "LEP": 1000000, "Livret Jeune": 160000, "CEL": 1530000,
                   "PEL": 6120000}
_TOTAUX = ("solde_debut", "versements", "retraits", "solde_estime", "interets", "solde_fin", "solde_releve")


def lister_livrets(conn: sqlite3.Connection) -> list[dict]:
    return [dict(r) for r in conn.execute("SELECT id, nom, titulaire, categorie, sous_categorie, type, taux, plafond, ordre"
                                          " FROM livrets"
                                          " ORDER BY ordre, id")]


def enregistrer_livret(conn: sqlite3.Connection, personne_id: int | None, *, id: int | None, titulaire: str,
                       categorie: str, sous_categorie: str, type: str | None = None, taux: float | None = None,
                       nom: str | None = None, plafond: int | None = None,
                       nouvelle_sous_categorie: bool = False) -> int:
    """Crée (id None) ou modifie un livret ; le couple doit exister et n'être rattaché à aucun autre livret. `type`
    est l'un des TYPES (None : non précisé) ; `taux` est le taux propre du livret (0,035 pour 3,5 %), None pour suivre
    le taux du Livret A des Hypothèses. `nom` est le nom usuel, `plafond` le plafond de versements
    (centimes), tous deux facultatifs. Avec `nouvelle_sous_categorie`, la
    sous-catégorie est d'abord créée dans `categorie` (de nature Épargne), dans la même transaction : chaque livret a
    la sienne, c'est elle qui lui attribue les virements."""
    titulaire = " ".join((titulaire or "").split())
    if not titulaire:
        raise ValueError("Donne le titulaire du livret.")
    if type is not None and type not in TYPES:
        raise ValueError(f"Type de livret inconnu : « {type} ».")
    if taux is not None and (isinstance(taux, bool) or not isinstance(taux, int | float) or not 0 <= taux < 1):
        raise ValueError("Le taux d'un livret est entre 0 et 100 % (3,5 % s'écrit 0,035).")
    nom = " ".join((nom or "").split()) or None
    if nom is not None and len(nom) > 60:
        raise ValueError("Le nom usuel d'un livret tient en 60 caractères.")
    if plafond is not None and (isinstance(plafond, bool) or not isinstance(plafond, int) or plafond <= 0):
        raise ValueError("Le plafond d'un livret est un montant positif.")
    with transaction(conn):
        if nouvelle_sous_categorie:
            cat = conn.execute("SELECT id FROM categories WHERE nom = ? AND nature = 'Épargne'",
                               (categorie,)).fetchone()
            if cat is None:
                raise ValueError(f"« {categorie} » n'est pas une catégorie d'épargne.")
            referentiels.enregistrer_sous_categorie(conn, personne_id, id=None, categorie_id=cat["id"],
                                                    nom=sous_categorie)
            sous_categorie = " ".join(sous_categorie.split())
        if not conn.execute("SELECT 1 FROM sous_categories s JOIN categories c ON c.id = s.categorie_id"
                            " WHERE c.nom = ? AND s.nom = ?", (categorie, sous_categorie)).fetchone():
            raise ValueError(f"La sous-catégorie « {categorie} / {sous_categorie} » n'existe pas.")
        if conn.execute("SELECT 1 FROM livrets WHERE categorie = ? AND sous_categorie = ? AND id IS NOT ?",
                        (categorie, sous_categorie, id)).fetchone():
            raise ValueError(f"Un livret est déjà rattaché à « {categorie} / {sous_categorie} ».")
        if id is None:
            ordre = conn.execute("SELECT coalesce(max(ordre), 0) + 1 FROM livrets").fetchone()[0]
            id = conn.execute("INSERT INTO livrets (nom, titulaire, categorie, sous_categorie, type, taux, plafond,"
                              " ordre, cree_par) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                              (nom, titulaire, categorie, sous_categorie, type, taux, plafond, ordre,
                               personne_id)).lastrowid
            actions.noter(conn, personne_id, "livret créé", f"{titulaire} ({sous_categorie})")
            return id
        if not conn.execute(f"UPDATE livrets SET nom = ?, titulaire = ?, categorie = ?, sous_categorie = ?, type = ?, taux = ?, plafond = ?,"
                            f" modifie_par = ?, modifie_le = {MAINTENANT} WHERE id = ?",
                            (nom, titulaire, categorie, sous_categorie, type, taux, plafond, personne_id,
                             id)).rowcount:
            raise ValueError("Ce livret n'existe plus.")
        actions.noter(conn, personne_id, "livret modifié", f"{titulaire} ({sous_categorie})")
    return id


def supprimer_livret(conn: sqlite3.Connection, personne_id: int | None, id: int) -> None:
    """Le livret et ses soldes ; le journal n'est pas touché."""
    with transaction(conn):
        livret = conn.execute("SELECT titulaire, sous_categorie FROM livrets WHERE id = ?", (id,)).fetchone()
        if livret is None:
            return
        conn.execute("DELETE FROM livrets WHERE id = ?", (id,))
        actions.noter(conn, personne_id, "livret supprimé", f"{livret['titulaire']} ({livret['sous_categorie']})")


def regler_soldes(conn: sqlite3.Connection, personne_id: int | None, livret_id: int, annee: int, *,
                  solde_debut: int | None, solde_releve: int | None) -> None:
    """Le solde au 1er janvier et le solde relevé d'une année (centimes) ; None efface la saisie."""
    for valeur in (solde_debut, solde_releve):
        if valeur is not None and valeur < 0:
            raise ValueError("Un solde de livret n'est pas négatif.")
    with transaction(conn):
        livret = conn.execute("SELECT titulaire FROM livrets WHERE id = ?", (livret_id,)).fetchone()
        if livret is None:
            raise ValueError("Ce livret n'existe plus.")
        if solde_debut is None and solde_releve is None:
            conn.execute("DELETE FROM livrets_soldes WHERE livret_id = ? AND annee = ?", (livret_id, annee))
        else:
            conn.execute(f"INSERT INTO livrets_soldes (livret_id, annee, solde_debut, solde_releve, modifie_par,"
                         f" modifie_le) VALUES (?, ?, ?, ?, ?, {MAINTENANT}) ON CONFLICT (livret_id, annee) DO UPDATE"
                         " SET solde_debut = excluded.solde_debut, solde_releve = excluded.solde_releve,"
                         " modifie_par = excluded.modifie_par, modifie_le = excluded.modifie_le",
                         (livret_id, annee, solde_debut, solde_releve, personne_id))
        actions.noter(conn, personne_id, "soldes du livret", f"{livret['titulaire']} {annee}")


def regler_solde_a_date(conn: sqlite3.Connection, personne_id: int | None, livret_id: int, *, date: str,
                        solde: int | None) -> None:
    """Le solde du livret à une date (centimes) ; None efface cette saisie. Le solde au 1er janvier de l'année en est
    déduit (reprise d'un livret en cours d'année)."""
    try:
        jour = _date(date)
    except ValueError:
        raise ValueError("Date du solde invalide (AAAA-MM-JJ).") from None
    if solde is not None and (isinstance(solde, bool) or not isinstance(solde, int) or solde < 0):
        raise ValueError("Un solde de livret n'est pas négatif.")
    with transaction(conn):
        livret = conn.execute("SELECT titulaire FROM livrets WHERE id = ?", (livret_id,)).fetchone()
        if livret is None:
            raise ValueError("Ce livret n'existe plus.")
        if solde is None:
            conn.execute("DELETE FROM livrets_soldes_dates WHERE livret_id = ? AND date = ?",
                         (livret_id, jour.isoformat()))
        else:
            conn.execute(f"INSERT INTO livrets_soldes_dates (livret_id, date, solde, modifie_par, modifie_le)"
                         f" VALUES (?, ?, ?, ?, {MAINTENANT}) ON CONFLICT (livret_id, date) DO UPDATE"
                         " SET solde = excluded.solde, banque = 0, modifie_par = excluded.modifie_par,"
                         " modifie_le = excluded.modifie_le", (livret_id, jour.isoformat(), solde, personne_id))
        actions.noter(conn, personne_id, "solde d'un livret à une date",
                      f"{livret['titulaire']} au {jour:%d/%m/%Y}")


def _date(texte: str) -> date:
    if not isinstance(texte, str) or len(texte) != 10:
        raise ValueError
    return date.fromisoformat(texte)


def mouvements_epargne_entre(conn: sqlite3.Connection, du: str, avant: str) -> int:
    """Dépenses moins revenus des catégories de nature Épargne, du jour `du` inclus au jour `avant` exclu (sans filtre
    budget)."""
    return conn.execute(
        "SELECT coalesce(sum(CASE o.type WHEN 'Dépense' THEN o.montant ELSE -o.montant END), 0) FROM operations o"
        " JOIN categories c ON c.nom = o.categorie WHERE c.nature = 'Épargne' AND o.date >= ? AND o.date < ?",
        (du, avant)).fetchone()[0]


def mouvements_epargne(conn: sqlite3.Connection, annee: int) -> int:
    """Le « versé à l'épargne » du tableau de bord : les mouvements d'épargne de l'année."""
    return mouvements_epargne_entre(conn, f"{annee}-01-01", f"{annee + 1}-01-01")


def _taux(conn: sqlite3.Connection) -> float | None:
    ligne = conn.execute("SELECT valeur FROM hypotheses WHERE cle = ?", (HYPOTHESE_TAUX,)).fetchone()
    return ligne["valeur"] if ligne and ligne["valeur"] is not None else None


def _interets(taux: float | None, debut: int, net: int) -> int:
    t = Decimal(str(taux or 0))
    return int((t * debut + t * net / 2).quantize(Decimal(1), rounding=ROUND_HALF_UP))


def _flux(conn: sqlite3.Connection, livret: dict, annee: int) -> tuple[int, int]:
    """(versements, retraits) de l'année au couple du livret, sans filtre budget."""
    return _flux_entre(conn, livret, f"{annee}-01-01", f"{annee + 1}-01-01")


def _flux_entre(conn: sqlite3.Connection, livret: dict, du: str, avant: str) -> tuple[int, int]:
    """(versements, retraits) au couple du livret, du jour `du` inclus au jour `avant` exclu ; plus les prélèvements
    des charges qui alimentent le livret (`livret["ops_charges"]`, voir `_avec_charges`). Les jours couverts par la banque
    (`livret["couvert"]`) ne comptent que ses mouvements (`livret["banque"]`), hors intérêts."""
    couvert = livret.get("couvert", ())
    versements, retraits = conn.execute(
        "SELECT coalesce(sum(CASE WHEN type = 'Dépense' THEN montant END), 0),"
        " coalesce(sum(CASE WHEN type = 'Revenu' THEN montant END), 0) FROM operations"
        " WHERE categorie = ? AND sous_categorie = ? AND date >= ? AND date < ?"
        + " AND NOT substr(date, 1, 10) BETWEEN ? AND ?" * len(couvert),
        (livret["categorie"], livret["sous_categorie"], du, avant, *(j for periode in couvert for j in periode))).fetchone()
    banque = [b["montant"] for b in livret.get("banque", ()) if not b["interets"] and du <= b["date"] < avant]
    return (versements + _charges_entre(livret, du, avant) + sum(m for m in banque if m > 0),
            retraits - sum(m for m in banque if m < 0))


def _couvre(livret: dict, jour: str) -> bool:
    return any(debut <= jour <= fin for debut, fin in livret.get("couvert", ()))


def _annee_couverte(livret: dict, annee: int) -> bool:
    """La banque a donné tous les mouvements de l'année."""
    return any(debut <= f"{annee}-01-01" and fin >= f"{annee}-12-31" for debut, fin in livret.get("couvert", ()))


def _interets_verses(livret: dict, du: str, avant: str) -> int:
    """Les intérêts crédités par la banque, d'après ses relevés."""
    return sum(b["montant"] for b in livret.get("banque", ()) if b["interets"] and du <= b["date"] < avant)


def _charges_entre(livret: dict, du: str, avant: str) -> int:
    return sum(o["montant"] for o in livret.get("ops_charges", ())
               if du <= o["date"] < avant and not _couvre(livret, o["date"][:10]))


def _avec_banque(conn: sqlite3.Connection, livrets: list[dict]) -> list[dict]:
    """Ajoute à chaque livret `banque`, ses mouvements d'après les relevés importés, et `couvert`, les périodes qu'ils
    couvrent (jointes bout à bout). Des intérêts crédités début janvier sont ceux du 31 décembre ; hors fin d'année,
    c'est un mouvement comme un autre."""
    par_id = {l["id"]: l for l in livrets}
    for l in livrets:
        l["banque"], l["couvert"] = [], []
    for r in conn.execute("SELECT id, livret_id, date, libelle, montant, interets FROM livrets_mouvements ORDER BY date, id"):
        b = dict(r)
        if b["interets"] and b["date"][5:] <= "01-15":
            b["date"] = f"{int(b['date'][:4]) - 1}-12-31"
        b["interets"] = bool(b["interets"]) and b["date"][5:7] == "12"
        par_id[b.pop("livret_id")]["banque"].append(b)
    for r in conn.execute("SELECT livret_id, debut, fin FROM livrets_releves ORDER BY debut, fin"):
        couvert = par_id[r["livret_id"]]["couvert"]
        if couvert and date.fromisoformat(r["debut"]).toordinal() <= date.fromisoformat(couvert[-1][1]).toordinal() + 1:
            couvert[-1] = (couvert[-1][0], max(couvert[-1][1], r["fin"]))
        else:
            couvert.append((r["debut"], r["fin"]))
    return livrets


def _avec_charges(conn: sqlite3.Connection) -> list[dict]:
    """Les livrets, chacun avec `ops_charges` : les prélèvements des charges qui l'alimentent (reconnus au journal
    par `surveillance.rattacher`), hors ceux déjà classés dans le couple du livret, qui comptent déjà ; et ce que dit la
    banque (`_avec_banque`)."""
    livrets = _avec_banque(conn, lister_livrets(conn))
    liees = conn.execute("SELECT id, livret_id FROM charges WHERE livret_id IS NOT NULL").fetchall()
    for livret in livrets:
        livret["ops_charges"] = []
    if not liees:
        return livrets
    rattaches = surveillance.rattacher(conn)
    par_id = {l["id"]: l for l in livrets}
    for charge in liees:
        livret = par_id.get(charge["livret_id"])
        ids = [o["id"] for o in rattaches.get(charge["id"], [])]
        if livret is None or not ids:
            continue
        deja = {o["id"] for o in livret["ops_charges"]}
        livret["ops_charges"] += [dict(r) for r in conn.execute(
            f"SELECT id, date, libelle, type, montant FROM operations WHERE id IN ({', '.join('?' * len(ids))})"
            " AND NOT (categorie = ? AND sous_categorie = ?)", (*ids, livret["categorie"], livret["sous_categorie"]))
            if r["id"] not in deja]
    return livrets


def _ancre(conn: sqlite3.Connection, livret: dict, annee: int) -> tuple[int, int, str] | None:
    """(année, solde au 1er janvier, origine) le plus récent jusqu'à `annee` : un solde saisi au 1er janvier, un solde à
    une date dont on déduit celui du 1er janvier, ou le solde relevé au 31 décembre d'avant. Une même année, le solde à
    une date l'emporte, puis le solde saisi."""
    saisi = conn.execute("SELECT annee, solde_debut FROM livrets_soldes WHERE livret_id = ? AND annee <= ?"
                         " AND solde_debut IS NOT NULL ORDER BY annee DESC LIMIT 1", (livret["id"], annee)).fetchone()
    a_date = conn.execute("SELECT date, solde FROM livrets_soldes_dates WHERE livret_id = ? AND date < ?"
                          " ORDER BY date DESC LIMIT 1", (livret["id"], f"{annee + 1}-01-01")).fetchone()
    if a_date is not None:
        jour = date.fromisoformat(a_date["date"])
        releve_depuis = conn.execute("SELECT 1 FROM livrets_soldes WHERE livret_id = ? AND annee >= ? AND annee < ?"
                                     " AND solde_releve IS NOT NULL", (livret["id"], jour.year, annee)).fetchone()
        if (saisi is None or jour.year >= saisi["annee"]) and releve_depuis is None:
            lendemain = date.fromordinal(jour.toordinal() + 1).isoformat()
            versements, retraits = _flux_entre(conn, livret, f"{jour.year}-01-01", lendemain)
            verses = _interets_verses(livret, f"{jour.year}-01-01", lendemain)
            return jour.year, a_date["solde"] - (versements - retraits) - verses, f"déduit du {jour:%d/%m}"
    releve = conn.execute("SELECT annee + 1 AS annee, solde_releve FROM livrets_soldes WHERE livret_id = ? AND annee < ?"
                          " AND solde_releve IS NOT NULL ORDER BY annee DESC LIMIT 1", (livret["id"], annee)).fetchone()
    if releve is not None and (saisi is None or releve["annee"] > saisi["annee"]) \
            and (a_date is None or releve["annee"] > int(a_date["date"][:4])):
        return releve["annee"], releve["solde_releve"], "relevé au 31/12"
    if saisi is not None:
        return saisi["annee"], saisi["solde_debut"], "saisi"
    return None


def ancre(conn: sqlite3.Connection, livret: dict, annee: int) -> tuple[int, int, str] | None:
    """Le solde connu le plus récent jusqu'à `annee` (voir `_ancre`) ; None : aucun solde connu à cette date."""
    return _ancre(conn, livret, annee)


def _releve(conn: sqlite3.Connection, livret: dict, annee: int) -> tuple[int | None, str | None]:
    """(solde au 31 décembre d'après la banque, origine) : « saisi », ou déduit du premier solde connu de janvier."""
    saisi = conn.execute("SELECT solde_releve FROM livrets_soldes WHERE livret_id = ? AND annee = ?",
                         (livret["id"], annee)).fetchone()
    if saisi is not None and saisi["solde_releve"] is not None:
        return saisi["solde_releve"], "saisi"
    vu = conn.execute("SELECT date, solde FROM livrets_soldes_dates WHERE livret_id = ? AND date BETWEEN ? AND ?"
                      " ORDER BY date LIMIT 1", (livret["id"], f"{annee + 1}-01-01", f"{annee + 1}-01-31")).fetchone()
    if vu is None:
        return None, None
    jour = date.fromisoformat(vu["date"])
    versements, retraits = _flux_entre(conn, livret, f"{annee + 1}-01-01", date.fromordinal(jour.toordinal() + 1).isoformat())
    return vu["solde"] - versements + retraits, f"vu le {jour:%d/%m}"


def _interets_annee(livret: dict, annee: int, taux: float | None, debut: int, net: int,
                    releve: int | None) -> tuple[int, bool]:
    """(intérêts de l'année, réels ?) : ceux que la banque a crédités, sinon la différence entre son solde au 31 décembre
    et ses mouvements quand elle couvre toute l'année, sinon une projection."""
    verses = _interets_verses(livret, f"{annee}-01-01", f"{annee + 1}-01-01")
    if verses:
        return verses, True
    if releve is not None and _annee_couverte(livret, annee) and releve >= debut + net:
        return releve - debut - net, True
    return _interets(taux, debut, net), False


def _debut(conn: sqlite3.Connection, livret: dict, annee: int, taux: float | None) -> tuple[int, str]:
    """Le solde au 1er janvier et son origine : « saisi », « déduit du JJ/MM » (d'un solde à une date), « relevé au
    31/12 », « reporté » (projeté de l'année précédente) ou « aucun »."""
    ancre = _ancre(conn, livret, annee)
    if ancre is None:
        releve, _ = _releve(conn, livret, annee)
        if releve is None or not _annee_couverte(livret, annee):
            return 0, "aucun"
        # la banque a donné l'année entière et le solde qui la suit : on remonte au 1er janvier
        versements, retraits = _flux(conn, livret, annee)
        net, t = versements - retraits, Decimal(str(taux or 0))
        verses = _interets_verses(livret, f"{annee}-01-01", f"{annee + 1}-01-01")
        debut = Decimal(releve - net - verses) if verses else (releve - net - t * net / 2) / (1 + t)
        return max(int(debut.quantize(Decimal(1), rounding=ROUND_HALF_UP)), 0), "déduit du 31/12"
    depuis, solde, origine = ancre
    if depuis == annee:
        return solde, origine
    for a in range(depuis, annee):
        versements, retraits = _flux(conn, livret, a)
        net = versements - retraits
        solde += net + _interets_annee(livret, a, taux, solde, net, None)[0]
    return solde, "reporté"


def versements_moins_retraits(conn: sqlite3.Connection, livret: dict, annee: int) -> int:
    versements, retraits = _flux(conn, livret, annee)
    return versements - retraits


def calculer(conn: sqlite3.Connection, annee: int) -> dict:
    """Chaque livret dans l'année, les totaux, le sous-total par titulaire et le contrôle d'attribution (montants en
    centimes). `taux` est celui du Livret A des Hypothèses ; chaque livret a son taux effectif (propre, sinon
    celui-là)."""
    taux_hypothese = _taux(conn)
    livrets = []
    sources = _avec_charges(conn)
    for livret in sources:
        taux = livret["taux"] if livret["taux"] is not None else taux_hypothese
        debut, origine = _debut(conn, livret, annee, taux)
        versements, retraits = _flux(conn, livret, annee)
        estime = debut + versements - retraits
        releve, origine_releve = _releve(conn, livret, annee)
        interets, reels = _interets_annee(livret, annee, taux, debut, versements - retraits, releve)
        fin = estime + interets
        livrets.append({"id": livret["id"], "titulaire": livret["titulaire"], "categorie": livret["categorie"],
                        "sous_categorie": livret["sous_categorie"], "solde_debut": debut, "origine_debut": origine,
                        "versements": versements, "retraits": retraits, "solde_estime": estime,
                        "interets": interets, "interets_reels": reels, "solde_fin": fin, "solde_releve": releve,
                        "origine_releve": origine_releve,
                        "releve_jusqu_au": livret["couvert"][-1][1] if livret["couvert"] else None,
                        "soldes_vus": [dict(r) for r in conn.execute(
                            "SELECT date, solde FROM livrets_soldes_dates WHERE livret_id = ? ORDER BY date DESC LIMIT 8",
                            (livret["id"],))],
                        "ecart": None if releve is None else releve - fin,
                        "soldes_a_date": [dict(r) for r in conn.execute(
                            "SELECT date, solde FROM livrets_soldes_dates WHERE livret_id = ? AND date >= ?"
                            " AND date < ? ORDER BY date", (livret["id"], f"{annee}-01-01", f"{annee + 1}-01-01"))],
                        "type": livret["type"], "taux_propre": livret["taux"], "taux": taux, "nom": livret["nom"],
                        "plafond": livret["plafond"],
                        "reste_plafond": None if livret["plafond"] is None else livret["plafond"] - estime,
                        "dont_charges": _charges_entre(livret, f"{annee}-01-01", f"{annee + 1}-01-01")})
    totaux = {k: sum(l[k] or 0 for l in livrets) for k in _TOTAUX}
    par_titulaire: dict[str, dict] = {}
    for l in livrets:
        t = par_titulaire.setdefault(l["titulaire"], {"titulaire": l["titulaire"], "livrets": 0, "solde_estime": 0,
                                                      "solde_fin": 0})
        t["livrets"] += 1
        t["solde_estime"] += l["solde_estime"]
        t["solde_fin"] += l["solde_fin"]
    mouvements = mouvements_epargne(conn, annee)
    # le contrôle d'attribution ne regarde que le journal et ses catégories d'épargne : ni les prélèvements des charges
    # liées, ni les relevés des livrets
    couples = {(l["categorie"], l["sous_categorie"]) for l in livrets}
    attribue = a_reclasser = hors_banque = 0
    for r in conn.execute("SELECT substr(o.date, 1, 10) AS jour, o.categorie, o.sous_categorie, sum(CASE o.type WHEN 'Dépense'"
                          " THEN o.montant ELSE -o.montant END) AS net FROM operations o JOIN categories c"
                          " ON c.nom = o.categorie WHERE c.nature = 'Épargne' AND o.date >= ? AND o.date < ?"
                          " GROUP BY 1, 2, 3", (f"{annee}-01-01", f"{annee + 1}-01-01")):
        if (r["categorie"], r["sous_categorie"]) in couples:
            attribue += r["net"]
            continue
        a_reclasser += r["net"]
        # un jour où la banque a donné tous les livrets, ce mouvement y est déjà : il ne s'ajoute pas aux totaux
        if not (sources and all(_couvre(l, r["jour"]) for l in sources)):
            hors_banque += r["net"]
    return {"taux": taux_hypothese, "livrets": livrets, "totaux": totaux,
            "par_titulaire": list(par_titulaire.values()), "mouvements": mouvements, "attribue": attribue,
            "a_reclasser": a_reclasser, "estime_aujourd_hui": totaux["solde_estime"] + hors_banque,
            "projete_fin": totaux["solde_fin"] + hors_banque}


def tableau_livret(conn: sqlite3.Connection, livret_id: int, annee: int, *, aujourdhui: date,
                   versement_mensuel: int | None = None, duree: int = 10) -> dict:
    """Le tableau de bord d'un livret : sa ligne de l'année (comme `calculer`), son rythme (versements moins retraits
    des douze derniers mois, par mois), la projection des `duree` années suivantes et ses derniers mouvements.

    La projection part du solde projeté au 31 décembre de `annee` et verse chaque année 12 × `versement_mensuel`
    (par défaut le rythme, jamais négatif : on ne projette pas de retraits), placés à mi-année comme dans `calculer`,
    au taux effectif du livret. Un plafond limite les versements, pas les intérêts : un livret plein continue de
    rapporter."""
    if versement_mensuel is not None and (isinstance(versement_mensuel, bool) or not isinstance(versement_mensuel, int)
                                          or versement_mensuel < 0):
        raise ValueError("Le versement mensuel est un montant positif ou nul.")
    ligne = next((l for l in calculer(conn, annee)["livrets"] if l["id"] == livret_id), None)
    if ligne is None:
        raise ValueError("Ce livret n'existe plus.")
    livret = next(l for l in _avec_charges(conn) if l["id"] == livret_id)
    rythme, habituel, prevus = _rythme(conn, livret, aujourdhui)
    mensuel = habituel if versement_mensuel is None else versement_mensuel
    projection, solde, plafond = [], ligne["solde_fin"], ligne["plafond"]
    for a in range(annee + 1, annee + duree + 1):
        voulu = 12 * mensuel
        net = voulu if plafond is None else min(voulu, max(plafond - solde, 0))
        interets = _interets(ligne["taux"], solde, net)
        projection.append({"annee": a, "solde_debut": solde, "versements": net, "interets": interets,
                           "solde_fin": solde + net + interets, "plafonne": net < voulu})
        solde += net + interets
    if ligne["reste_plafond"] is not None and ligne["reste_plafond"] <= 0:
        atteint = annee
    else:
        atteint = next((p["annee"] for p in projection if p["plafonne"]), None)
    mouvements = [dict(r) for r in conn.execute(
        "SELECT id, date, libelle, type, montant FROM operations WHERE categorie = ? AND sous_categorie = ?"
        " ORDER BY date DESC, id DESC", (ligne["categorie"], ligne["sous_categorie"]))]
    mouvements = [m for m in mouvements + livret["ops_charges"] if not _couvre(livret, m["date"][:10])]
    mouvements += [{"id": b["id"], "date": b["date"], "libelle": b["libelle"], "montant": abs(b["montant"]),
                    "type": "Dépense" if b["montant"] > 0 else "Revenu"} for b in livret["banque"]]
    mouvements = sorted(mouvements, key=lambda m: (m["date"], m["id"]), reverse=True)[:10]
    return {"livret": ligne, "rythme_mensuel": rythme, "versement_mensuel": mensuel, "projection": projection,
            "plafond_atteint": atteint, "versements_prevus": prevus,
            "mouvements": [{k: m[k] for k in ("date", "libelle", "type", "montant")} for m in mouvements]}


def _rythme(conn: sqlite3.Connection, livret: dict, aujourdhui: date) -> tuple[int, int, list[dict]]:
    """(rythme, versement habituel, versements prévus) : le rythme est versements moins retraits des douze derniers
    mois, par mois ; le versement habituel, le plus grand du rythme et des charges qui alimentent le livret, jamais
    négatif."""
    du = date.fromordinal(aujourdhui.toordinal() - 365).isoformat()
    lendemain = date.fromordinal(aujourdhui.toordinal() + 1).isoformat()
    versements, retraits = _flux_entre(conn, livret, du, lendemain)
    rythme = int((Decimal(versements - retraits) / 12).quantize(Decimal(1), rounding=ROUND_HALF_UP))
    prevus = _versements_prevus(conn, livret["id"], aujourdhui)
    return rythme, max(rythme, sum(p["mensuel"] for p in prevus), 0), prevus


def versement_habituel(conn: sqlite3.Connection, livret: dict, aujourdhui: date) -> int:
    """Ce qui arrive sur le livret par mois, d'habitude (voir `_rythme`) ; `livret` vient de `livrets_avec_flux`."""
    return _rythme(conn, livret, aujourdhui)[1]


def _versements_prevus(conn: sqlite3.Connection, livret_id: int, aujourdhui: date) -> list[dict]:
    """Les charges qui alimentent le livret : montant par échéance, mensualisé, et la prochaine échéance (à partir
    d'aujourd'hui, None sans jour ou sans périodicité connue)."""
    connues = echeancier.periodicites(conn)
    prevus = []
    for c in conn.execute("SELECT id, libelle, montant, periodicite, jour, premier_mois FROM charges"
                          " WHERE livret_id = ? AND suspendue_le IS NULL ORDER BY ordre, id", (livret_id,)):
        periodicite = connues.get(c["periodicite"])
        annuel = recurrent.cout_annuel(c["montant"], periodicite["occurrences"] if periodicite else None)
        rythme = echeancier.rythme(periodicite, c["premier_mois"])
        prochaine = None
        if c["jour"] and rythme.occurrences:
            for n in range(25):
                debut = echeancier.plus_mois(aujourdhui.replace(day=1), n)
                if not echeancier.du(rythme, debut.month):
                    continue
                jour = min(c["jour"], calendar.monthrange(debut.year, debut.month)[1])
                if (echeance := debut.replace(day=jour)) >= aujourdhui:
                    prochaine = echeance.isoformat()
                    break
        prevus.append({"id": c["id"], "libelle": c["libelle"], "montant": c["montant"], "periodicite": c["periodicite"],
                       "jour": c["jour"], "mensuel": 0 if annuel is None else diviser(annuel, 12),
                       "prochaine": prochaine})
    return prevus


def mouvements_entre(conn: sqlite3.Connection, livret: dict, du: str, avant: str) -> int:
    """Versements moins retraits du livret, du jour `du` inclus au jour `avant` exclu (hors intérêts)."""
    versements, retraits = _flux_entre(conn, livret, du, avant)
    return versements - retraits


def livrets_avec_flux(conn: sqlite3.Connection) -> list[dict]:
    """Les livrets prêts pour `solde_livret_au` : avec les prélèvements des charges qui les alimentent."""
    return _avec_charges(conn)


def taux_effectif(conn: sqlite3.Connection, livret: dict) -> float | None:
    """Le taux propre du livret, sinon celui du Livret A des Hypothèses."""
    return livret["taux"] if livret.get("taux") is not None else _taux(conn)


def solde_livret_au(conn: sqlite3.Connection, livret: dict, jour: date, taux: float | None) -> int:
    """Le solde du livret le soir de `jour` : solde au 1er janvier + versements − retraits jusqu'à `jour` inclus. Le
    31 décembre : le solde relevé s'il est saisi, sinon le solde de fin d'année, intérêts compris."""
    debut, _ = _debut(conn, livret, jour.year, taux)
    if (jour.month, jour.day) == (12, 31):
        releve, _ = _releve(conn, livret, jour.year)
        if releve is not None:
            return releve
        net = versements_moins_retraits(conn, livret, jour.year)
        return debut + net + _interets_annee(livret, jour.year, taux, debut, net, None)[0]
    lendemain = date.fromordinal(jour.toordinal() + 1).isoformat()
    versements, retraits = _flux_entre(conn, livret, f"{jour.year}-01-01", lendemain)
    return debut + versements - retraits

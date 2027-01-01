"""Les fiches de paie : ranger leurs chiffres, et dire d'où vient le net, ce qui change d'un mois ou d'une année à l'autre."""
from __future__ import annotations

import io
import re
import sqlite3
import zipfile
import zlib
from collections import Counter, defaultdict
from datetime import date, timedelta

from . import actions, db, personnes
from .db import transaction
from .pdf import paie as lecture
from .pdf.texte import extraire

TAILLE_PDF, TAILLE_TOTALE, FICHIERS_MAX = 10 * 1024 * 1024, 200 * 1024 * 1024, 600
COLONNES = ("verse_le", "net_paye", "brut", "cotisations", "employeur", "net_avant_impot", "impot", "net_imposable", "net_social",
            "cout_total", "base", "taux_horaire")
TOTAUX = ("brut", "cotisations", "net_avant_impot", "impot", "net_imposable", "net_paye", "cout_total")
JOURS_VIREMENT = (3, 8)                 # le virement arrive au journal entre trois jours avant et huit jours après la date de la fiche

FAMILLES = {"base": "Salaire de base", "heures": "Heures sup, nuit et astreintes", "primes": "Primes de tous les mois",
            "ponctuelles": "Primes ponctuelles", "participation": "Intéressement et participation", "absences": "Absences et congés",
            "frais": "Paniers et transport", "retenues": "Retenues (prêt, acompte…)", "saisies": "Saisies et oppositions"}
_REGLES = [(f, re.compile(m)) for f, m in (
    ("participation", r"INTERESSEMENT|PARTICIPATION|PART\.?VALEUR|PARTAGEDELAVALEUR|POUVOIRACHAT|ABONDEMENT"),
    ("frais", r"PANIER|TRANSPORT|CARBURANT|REPAS|TICKET|NAVIGO|TELETRAVAIL|FRAISPROF"),
    ("base", r"^SALAIRE(DEBASE|MENSUEL|BASE)|^APPOINTEMENT|^TRAITEMENT"),
    ("heures", r"HEURES?(SUP|COMP)|^PRIMEFERIE|FORFAITAIREJOURSFERIES|^PAIEMENT1ERMAI|^MAJO|SUPPLEMENTHORAIRE|PAIEMENTHEURES|ASTREINTE|DIMANCHE|NUIT"),
    ("absences", r"ABS|INDEMN|^IND\.?(CONGE|CP|FORMATION)|IJSS|MALADIE|MATERNITE|PATERNITE|CONGE|GARANTIEDUNET"),
    ("retenues", r"PRET|ACOMPTE|RETENUE|MUTUELLE"))]


def _cle(libelle: str) -> str:
    """Un libellé sans espaces ni accents ; un rappel (« RAP ») compte avec la ligne qu'il corrige, et une avance avec sa reprise."""
    cle = re.sub(r"^RAP(?:PEL)?(?:\d{6})?(?=[A-Z])", "", lecture.serrer(libelle))
    cle = re.sub(r"^(?:REP\.)?ACPT\.|^RELIQ\.", "", cle)
    return re.sub(r"^REPRISEAVANCEPR(?:\.|IME)", "AVANCEPRIME", cle)


def _familles(lignes: list[sqlite3.Row]) -> dict[str, str]:
    """Libellé → famille. Une prime présente moins d'une fiche sur deux est ponctuelle (fin d'année, vacances…)."""
    fiches = {l["fiche_id"] for l in lignes}
    presences = Counter(cle for cle, _ in {(_cle(l["libelle"]), l["fiche_id"]) for l in lignes})
    sortie = {}
    for l in lignes:
        cle = _cle(l["libelle"])
        if l["partie"] == "saisie":
            sortie[cle] = "saisies"
        elif cle not in sortie:
            sortie[cle] = next((f for f, motif in _REGLES if motif.search(cle)), None) or (
                "primes" if presences[cle] * 2 >= len(fiches) else "ponctuelles")
    return sortie


# ------------------------------------------------------------------- déposer
def _pdfs(nom: str, contenu: bytes):
    """Les PDF d'un fichier déposé : lui-même, ou ceux de l'archive .zip que donnent les coffres-forts de paie."""
    if not contenu.startswith(b"PK"):
        yield nom, contenu
        return
    try:
        with zipfile.ZipFile(io.BytesIO(contenu)) as archive:
            dedans = [i for i in archive.infolist() if i.filename.lower().endswith(".pdf")]
            if not dedans:
                raise ValueError(f"« {nom} » ne contient aucun PDF.")
            if len(dedans) > FICHIERS_MAX or sum(i.file_size for i in dedans) > TAILLE_TOTALE or any(i.file_size > TAILLE_PDF for i in dedans):
                raise ValueError(f"« {nom} » est trop gros : dépose tes fiches en plusieurs fois.")
            for i in dedans:
                yield i.filename.rsplit("/", 1)[-1], archive.read(i)
    except (zipfile.BadZipFile, RuntimeError, NotImplementedError, EOFError, zlib.error):
        raise ValueError(f"« {nom} » ne s'ouvre pas : dépose plutôt les PDF qu'il contient.") from None


def _a_qui(texte: str, foyer: list[dict]) -> int | None:
    """La personne dont le prénom est écrit sur la fiche, s'il n'y en a qu'une ; « PRENOMHeures » : le PDF colle parfois la suite."""
    plat = db.sans_accents(re.sub(r"(?<=[A-ZÀ-Ý])(?=[A-ZÀ-Ý][a-zà-ÿ])", " ", texte))
    trouvees = [p["id"] for p in foyer if re.search(rf"(?<!\w){re.escape(db.sans_accents(p['nom']))}(?!\w)", plat)]
    return trouvees[0] if len(trouvees) == 1 else None


def deposer(conn: sqlite3.Connection, auteur: int | None, fichiers: list[tuple[str, bytes]], personne_id: int | None = None) -> dict:
    """Lit les fiches et garde leurs chiffres ; les PDF ne sont écrits nulle part. Une fiche illisible n'arrête pas les autres."""
    foyer = personnes.lister(conn)
    if personne_id is not None and personne_id not in {p["id"] for p in foyer}:
        raise ValueError("Cette personne n'existe plus.")
    lues, erreurs, sans_nom = {}, [], []
    for nom_depose, octets in fichiers:
        try:
            for nom, contenu in _pdfs(nom_depose, octets):
                try:
                    texte = extraire(contenu)
                    fiche = lecture.lire(texte)
                    qui = _a_qui(texte, foyer) or personne_id or (foyer[0]["id"] if len(foyer) == 1 else None)
                    if qui is None:
                        sans_nom.append(nom)
                    else:
                        lues[qui, fiche["debut"][:7], int(fiche["debut"] == fiche["fin"])] = fiche     # un seul jour : versé à part
                except ValueError as e:
                    erreurs.append({"fichier": nom, "message": str(e)})
        except ValueError as e:
            erreurs.append({"fichier": nom_depose, "message": str(e)})
    remplacees = 0
    with transaction(conn):
        for (qui, mois, a_part), f in sorted(lues.items()):
            remplacees += conn.execute("DELETE FROM fiches_paie WHERE personne_id = ? AND mois = ? AND a_part = ?",
                                       (qui, mois, a_part)).rowcount
            id = conn.execute(f"INSERT INTO fiches_paie (personne_id, mois, a_part, ecart, {', '.join(COLONNES)}) VALUES (?, ?, ?, ?{', ?' * len(COLONNES)})",
                              (qui, mois, a_part, lecture.controler(f), *(f[c] for c in COLONNES))).lastrowid
            conn.executemany("INSERT INTO fiches_paie_lignes (fiche_id, rang, partie, libelle, quantite, montant) VALUES (?, ?, ?, ?, ?, ?)",
                             [(id, i, l["partie"], l["libelle"][:80], l["quantite"], l["montant"]) for i, l in enumerate(f["lignes"])])
        if lues:
            actions.noter(conn, auteur, "fiches de paie déposées", f"{len(lues)} fiche(s)")
    mois = sorted(m for _, m, _ in lues)
    return {"lues": len(lues), "remplacees": remplacees, "du": mois[0] if mois else None, "au": mois[-1] if mois else None,
            "personnes": sorted({q for q, *_ in lues}), "erreurs": erreurs, "sans_nom": sans_nom}


def supprimer(conn: sqlite3.Connection, auteur: int | None, id: int) -> None:
    """Le mois entier, versement à part compris : la page les montre ensemble."""
    fiche = conn.execute("SELECT personne_id, mois FROM fiches_paie WHERE id = ?", (id,)).fetchone()
    if fiche is None:
        raise ValueError("Cette fiche n'existe plus.")
    with transaction(conn):
        conn.execute("DELETE FROM fiches_paie WHERE personne_id = ? AND mois = ?", tuple(fiche))
        actions.noter(conn, auteur, "fiche de paie supprimée", fiche["mois"])


# ------------------------------------------------------------------ montrer
def _au_journal(conn: sqlite3.Connection, fiches: list[dict]) -> None:
    """Le virement du salaire : un revenu du même montant autour de la date de la fiche. `virement` : sa date, False s'il
    manque, None si le journal ne couvre pas ces jours."""
    bornes = conn.execute("SELECT min(substr(date, 1, 10)) AS du, max(substr(date, 1, 10)) AS au FROM operations").fetchone()
    pris: set[int] = set()
    for f in fiches:
        f["virement"] = None
        if not f["verse_le"] or not bornes["du"] or f["net_paye"] <= 0:
            continue
        jour = date.fromisoformat(f["verse_le"])
        du, au = (jour - timedelta(days=JOURS_VIREMENT[0])).isoformat(), (jour + timedelta(days=JOURS_VIREMENT[1])).isoformat()
        trouve = next((r for r in conn.execute(
            "SELECT id, substr(date, 1, 10) AS jour FROM releve WHERE type = 'Revenu' AND montant = ? AND substr(date, 1, 10) BETWEEN ? AND ?"
            " ORDER BY abs(julianday(date) - julianday(?)), id", (f["net_paye"], du, au, f["verse_le"])) if r["id"] not in pris), None)
        if trouve:
            pris.add(trouve["id"])
            f["virement"] = trouve["jour"]
        elif bornes["du"] <= du and au <= bornes["au"]:
            f["virement"] = False


def _par_mois(fiches: list[dict]) -> list[dict]:
    """Une seule fiche par mois : un versement à part s'ajoute à celle du mois."""
    sortie: dict[str, dict] = {}
    for f in fiches:
        m = sortie.get(f["mois"])
        if m is None:
            sortie[f["mois"]] = f
            continue
        for c in (*TOTAUX, "employeur", "net_social", "ecart"):
            m[c] = None if m[c] is None and f[c] is None else (m[c] or 0) + (f[c] or 0)
        m["lignes"] = m["lignes"] + f["lignes"]
        if "virement" in m:
            m["virement"] = m["virement"] and f["virement"] and max(m["virement"], f["virement"])
    return list(sortie.values())


def _somme(fiches: list[dict]) -> dict:
    return {c: sum(f[c] or 0 for f in fiches) for c in TOTAUX}


def _changements(fiche: dict, avant: dict | None, familles: dict[str, str], noms: dict[str, str]) -> list[dict]:
    """Ce qui explique l'écart de net avec la fiche du mois d'avant, du plus gros au plus petit."""
    if avant is None:
        return []
    def postes(f):
        p = defaultdict(int)
        for l in f["lignes"]:
            cle = _cle(l["libelle"])
            famille = familles[cle]
            p[(cle if famille in ("ponctuelles", "participation", "retenues", "saisies") else famille)] += l["montant"]
        p["cotisations"], p["impot"] = -(f["cotisations"] or 0), -(f["impot"] or 0)
        return p
    a, b = postes(fiche), postes(avant)
    titres = {**noms, **FAMILLES, "cotisations": "Cotisations", "impot": "Impôt prélevé"}
    ecarts = [{"nom": titres[k], "ecart": a[k] - b[k]} for k in {*a, *b} if a[k] != b[k]]
    return sorted(ecarts, key=lambda e: (-abs(e["ecart"]), e["nom"]))[:4]


def vue(conn: sqlite3.Connection, personne_id: int, annee: int | None) -> dict:
    """La page d'une personne : ses années, ses mois, d'où vient l'argent, ce qui change."""
    foyer = personnes.lister(conn)
    fiches = [dict(r) for r in conn.execute("SELECT * FROM fiches_paie WHERE personne_id = ? ORDER BY mois, a_part", (personne_id,))]
    combien = dict(conn.execute("SELECT personne_id, count(DISTINCT mois) FROM fiches_paie GROUP BY personne_id").fetchall())
    sortie = {"personne": personne_id, "personnes": [{"id": p["id"], "nom": p["nom"], "fiches": combien.get(p["id"], 0)} for p in foyer],
              "annees": [], "annee": None, "fiches": []}
    if not fiches:
        return sortie
    lignes = conn.execute("SELECT l.* FROM fiches_paie_lignes l JOIN fiches_paie f ON f.id = l.fiche_id WHERE f.personne_id = ?"
                          " ORDER BY l.fiche_id, l.rang", (personne_id,)).fetchall()
    familles, noms, par_fiche = _familles(lignes), {}, defaultdict(list)
    for l in lignes:
        cle = _cle(l["libelle"])
        if cle not in noms or lecture.serrer(l["libelle"]) == cle:      # le nom de la ligne, pas celui de son rappel
            noms[cle] = l["libelle"]
        par_fiche[l["fiche_id"]].append(dict(l))
    for f in fiches:
        f["lignes"] = par_fiche[f["id"]]
    annees = sorted({int(f["mois"][:4]) for f in fiches})
    annee = annee if annee in annees else annees[-1]
    _au_journal(conn, [f for f in fiches if f["mois"].startswith(str(annee))])     # un virement par fiche
    fiches = _par_mois(fiches)
    for precedente, f in zip([None, *fiches], fiches):
        f["changements"] = _changements(f, precedente, familles, noms)
    siennes = [f for f in fiches if f["mois"].startswith(str(annee))]
    mois = {f["mois"][5:] for f in siennes}
    avant = [f for f in fiches if f["mois"][:4] == str(annee - 1) and f["mois"][5:] in mois]      # les mêmes mois, pour comparer

    def par_famille(lot):
        p = defaultdict(int)
        for f in lot:
            for l in f["lignes"]:
                p[familles[_cle(l["libelle"])]] += l["montant"]
        return p
    ici, hier = par_famille(siennes), par_famille(avant)
    ponctuelles = defaultdict(list)
    for f in siennes:
        for l in f["lignes"]:
            if familles[_cle(l["libelle"])] in ("ponctuelles", "participation") and l["montant"]:
                ponctuelles[_cle(l["libelle"])].append((f["mois"], l["montant"]))
    def quels_mois(l):                       # un rappel de quelques euros ne dit pas quand la prime est tombée
        seuil = max(abs(x) for _, x in l) / 10
        return list(dict.fromkeys(m for m, x in l if abs(x) >= seuil))
    return {**sortie, "annees": annees, "annee": annee,
            "fiches": [{**{k: v for k, v in f.items() if k not in ("personne_id", "a_part")},
                        "lignes": [{"libelle": l["libelle"], "partie": l["partie"], "quantite": l["quantite"], "montant": l["montant"]}
                                   for l in f["lignes"]]} for f in siennes],
            "total": _somme(siennes), "avant": _somme(avant) if len(avant) == len(siennes) else None,
            "familles": [{"id": f, "nom": nom, "montant": ici.get(f, 0), "avant": hier.get(f, 0) if len(avant) == len(siennes) else None}
                         for f, nom in FAMILLES.items() if f in ici or f in hier],
            "ponctuelles": sorted(({"nom": noms[c], "mois": quels_mois(l), "montant": sum(x for _, x in l)}
                                   for c, l in ponctuelles.items() if sum(x for _, x in l)), key=lambda p: (p["mois"][0], -p["montant"])),
            "evolution": [{"annee": a, "mois": len(lot), **_somme(lot), "base": next((f["base"] for f in reversed(lot) if f["base"]), None),
                           "ponctuelles": sum(par_famille(lot)[x] for x in ("ponctuelles", "participation"))}
                          for a in annees for lot in [[f for f in fiches if f["mois"].startswith(str(a))]]]}

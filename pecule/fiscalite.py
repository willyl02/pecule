"""La taxe foncière et la fiscalité locale du logement (docs/reference/fiscalite.md § 1 et § 2).

La base garde les avis (une ligne par année) et les années du service déchets ; les années non saisies, les
totaux, la simulation des levées et la comparaison avec la TEOM se recalculent à chaque lecture. Les cotisations et
les frais s'arrondissent à l'euro, comme ARRONDI(… ; 0) du classeur."""
from __future__ import annotations

import sqlite3
from datetime import date
from decimal import Decimal
from fractions import Fraction

from . import actions
from .argent import arrondir, diviser, en_centimes, produit
from .db import transaction

EURO = 100
COLLECTIVITES = {"commune": "Commune", "interco": "Intercommunalité", "teom": "Ordures ménagères (TEOM)",
                 "tse": "Taxe spéciale d'équipement", "gemapi": "GEMAPI"}
HYPOTHESES_TF = ("frais_gestion_tf_gemapi", "frais_gestion_teom", "frais_gestion_tse", "revalorisation_bases")
HYPOTHESES_DECHETS = {"dechets_forfait_levees": "Levées incluses dans l'abonnement",
                      "dechets_prix_levee": "Prix d'une levée supplémentaire (€)",
                      "dechets_objectif_levees": "Objectif de levées par an",
                      "dechets_tarif": "Tarif d'abonnement retenu pour l'avenir (€)",
                      "teom_taux_avant": "Taux de TEOM avant sa suppression"}


def _hypotheses(conn: sqlite3.Connection, cles) -> tuple[dict[str, float | None], list[str]]:
    valeurs = {r["cle"]: r["valeur"] for r in conn.execute(
        f"SELECT cle, valeur FROM hypotheses WHERE cle IN ({', '.join('?' * len(cles))})", tuple(cles))}
    return {c: valeurs.get(c) for c in cles}, [c for c in cles if valeurs.get(c) is None]


def _annee(annee: int) -> int:
    if isinstance(annee, bool) or not isinstance(annee, int) or not 1900 < annee < 3000:
        raise ValueError("Année invalide.")
    return annee


def _d(taux: float | None) -> Decimal:
    return Decimal(str(taux or 0))


# ------------------------------------------------------------------ saisie
def enregistrer_taxe_fonciere(conn: sqlite3.Connection, personne_id: int | None, *, annee: int, base: int | None,
                              taux: dict[str, float | None], avis: int | None, depuis_pdf: bool = False) -> None:
    """Remplace l'avis de l'année : base (centimes), taux par collectivité (fractions, vide = taxe non appliquée),
    montant de l'avis (vide = pas encore reçu)."""
    annee = _annee(annee)
    inconnues = set(taux or {}) - set(COLLECTIVITES)
    if inconnues:
        raise ValueError(f"Collectivité inconnue : {', '.join(sorted(inconnues))}.")
    if base is not None and base < 0:
        raise ValueError("La base ne peut pas être négative.")
    if any(t is not None and t < 0 for t in (taux or {}).values()):
        raise ValueError("Un taux ne peut pas être négatif.")
    with transaction(conn):
        conn.execute("INSERT OR REPLACE INTO taxe_fonciere (annee, base, taux_commune, taux_interco, taux_teom,"
                     " taux_tse, taux_gemapi, avis, modifie_par) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                     (annee, base, *((taux or {}).get(c) for c in COLLECTIVITES), avis, personne_id))
        actions.noter(conn, personne_id, "avis de taxe foncière", str(annee), depuis_pdf=depuis_pdf)


def supprimer_taxe_fonciere(conn: sqlite3.Connection, personne_id: int | None, annee: int) -> None:
    with transaction(conn):
        if conn.execute("DELETE FROM taxe_fonciere WHERE annee = ?", (annee,)).rowcount:
            actions.noter(conn, personne_id, "avis de taxe foncière supprimé", str(annee))


def enregistrer_dechets(conn: sqlite3.Connection, personne_id: int | None, *, annee: int, tarif: int | None,
                        abonnement: int | None, regularisation: int | None, levees: int | None,
                        depuis_pdf: bool = False) -> None:
    """Remplace l'année du service déchets : la facture (centimes) et le nombre de levées de bac."""
    annee = _annee(annee)
    if all(v is None for v in (tarif, abonnement, regularisation, levees)):
        raise ValueError("Saisis au moins un montant ou le nombre de levées.")
    if levees is not None and levees < 0:
        raise ValueError("Le nombre de levées ne peut pas être négatif.")
    with transaction(conn):
        conn.execute("INSERT OR REPLACE INTO dechets (annee, tarif, abonnement, regularisation, levees, modifie_par)"
                     " VALUES (?, ?, ?, ?, ?, ?)", (annee, tarif, abonnement, regularisation, levees, personne_id))
        actions.noter(conn, personne_id, "année de déchets", str(annee), depuis_pdf=depuis_pdf)


def supprimer_dechets(conn: sqlite3.Connection, personne_id: int | None, annee: int) -> None:
    with transaction(conn):
        if conn.execute("DELETE FROM dechets WHERE annee = ?", (annee,)).rowcount:
            actions.noter(conn, personne_id, "année de déchets supprimée", str(annee))


# ------------------------------------------------------------------ taxe foncière
def _evolution(valeur: int | None, precedente: int | None) -> float | None:
    return valeur / precedente - 1 if valeur is not None and precedente else None


def taxe_fonciere(conn: sqlite3.Connection, aujourd_hui: date, *, jusqu_a: int | None = None) -> dict:
    """Les années de la première saisie à `jusqu_a` (défaut : année du jour + 10) ; une année non saisie projette la
    précédente (base revalorisée, taux reconduits, vides compris)."""
    h, manquantes = _hypotheses(conn, HYPOTHESES_TF)
    saisies = {r["annee"]: dict(r) for r in conn.execute("SELECT * FROM taxe_fonciere ORDER BY annee")}
    annees, precedente = [], None
    if saisies:
        derniere = max(jusqu_a if jusqu_a is not None else aujourd_hui.year + 10, max(saisies))
        for annee in range(min(saisies), derniere + 1):
            ligne = saisies.get(annee)
            if ligne is not None:
                base, taux, avis = ligne["base"], {c: ligne[f"taux_{c}"] for c in COLLECTIVITES}, ligne["avis"]
            else:
                base = (produit(precedente["base"], 1 + (h["revalorisation_bases"] or 0), pas=EURO)
                        if precedente["base"] is not None else None)
                taux, avis = dict(precedente["taux"]), None
            cotisations = {c: produit(base, t, pas=EURO) if base is not None and t is not None else None
                           for c, t in taux.items()}
            total_cotisations = frais = total = None
            if base is not None:
                v = {c: cotisations[c] or 0 for c in COLLECTIVITES}
                total_cotisations = sum(v.values())
                frais = arrondir(_d(h["frais_gestion_tf_gemapi"]) * (v["commune"] + v["interco"] + v["gemapi"])
                                 + _d(h["frais_gestion_teom"]) * v["teom"] + _d(h["frais_gestion_tse"]) * v["tse"],
                                 EURO)
                total = total_cotisations + frais
            a = {"annee": annee, "base": base,
                 "evolution_base": _evolution(base, precedente and precedente["base"]), "taux": taux,
                 "cotisations": cotisations, "total_cotisations": total_cotisations, "frais": frais, "total": total,
                 "avis": avis, "ecart": total - avis if total is not None and avis is not None else None,
                 "evolution_total": _evolution(total, precedente and precedente["total"]),
                 "statut": "à compléter" if base is None else ("projection" if avis is None else "réel"),
                 "saisie": ligne is not None}
            annees.append(a)
            precedente = a
    collectivites = [{"cle": c, "libelle": libelle, "utilisee": any(a["taux"][c] is not None for a in annees)}
                     for c, libelle in COLLECTIVITES.items()]
    return {"annees": annees, "collectivites": collectivites, "hypotheses_manquantes": manquantes}


# ------------------------------------------------------------------ fiscalité locale
def _simulation(dechets: dict[int, dict], h: dict, comme_le_classeur: bool) -> dict:
    forfait = int(h["dechets_forfait_levees"]) if h["dechets_forfait_levees"] is not None else None
    objectif = h["dechets_objectif_levees"]
    prix, tarif = en_centimes(h["dechets_prix_levee"]), en_centimes(h["dechets_tarif"])
    avec_levees = [a for a in sorted(dechets) if dechets[a]["levees"] is not None]
    annees = avec_levees[:3] if comme_le_classeur else avec_levees[-3:]
    moyenne = Fraction(sum(dechets[a]["levees"] for a in annees), len(annees)) if annees else None
    ecart = moyenne - Fraction(str(objectif)) if moyenne is not None and objectif is not None else None
    economie = None
    if ecart is not None and prix is not None:
        economie = arrondir(Decimal(max(ecart, 0).numerator) / Decimal(max(ecart, 0).denominator) * prix)
    cout_projete = None
    if tarif is not None:
        dernieres = dechets[avec_levees[-1]]["levees"] if avec_levees else None
        en_plus = max(0, dernieres - forfait) if dernieres is not None and forfait is not None else 0
        cout_projete = tarif + en_plus * (prix or 0)
    return {"forfait": forfait, "prix": prix, "objectif": objectif, "tarif": tarif, "annees_moyenne": annees,
            "levees_moyennes": float(moyenne) if moyenne is not None else None,
            "ecart_objectif": float(ecart) if ecart is not None else None, "economie": economie,
            "cout_projete": cout_projete, "cout_marginal": prix,
            "frequence": 365 / objectif if objectif else None}


def fiscalite_locale(conn: sqlite3.Connection, aujourd_hui: date, *, jusqu_a: int | None = None,
                     comme_le_classeur: bool = False) -> dict:
    """Ce que coûte le logement chaque année (taxe foncière + service déchets), la facture déchets, les levées, la
    simulation « une sortie de bac en moins » et le coût qu'aurait eu la TEOM."""
    tf = taxe_fonciere(conn, aujourd_hui, jusqu_a=jusqu_a)
    h_tf, _ = _hypotheses(conn, HYPOTHESES_TF)
    h, manquantes = _hypotheses(conn, tuple(HYPOTHESES_DECHETS))
    dechets = {r["annee"]: dict(r) for r in conn.execute("SELECT * FROM dechets ORDER BY annee")}
    facturees = [a for a, d in dechets.items() if d["abonnement"] is not None or d["regularisation"] is not None]
    simulation = _simulation(dechets, h, comme_le_classeur)

    def service(annee: int) -> int | None:
        if annee in facturees:
            return (dechets[annee]["abonnement"] or 0) + (dechets[annee]["regularisation"] or 0)
        if not facturees or annee < facturees[0]:
            return 0
        return simulation["cout_projete"]

    annees, precedent = [], None
    for a in tf["annees"]:
        d = service(a["annee"])
        total = (a["total"] or 0) + (d or 0) if a["total"] or d else None
        part = None
        if total:
            if d:
                part = d / total
            elif d == 0:
                teom = a["cotisations"]["teom"] or 0
                part = (teom + produit(teom, h_tf["frais_gestion_teom"] or 0, pas=EURO)) / total
        annees.append({"annee": a["annee"], "taxe_fonciere": a["total"], "dechets": d, "total": total,
                       "evolution": _evolution(total, precedent), "cout_par_mois": diviser(total, 12) if total else None,
                       "part_dechets": part, "statut": a["statut"]})
        precedent = total
    totaux = [x["total"] for x in annees if x["total"] is not None]
    evolution = {"euros": None, "part": None, "par_mois": None}
    if totaux:
        ecart = totaux[-1] - totaux[0]
        evolution = {"euros": ecart, "part": _evolution(totaux[-1], totaux[0]), "par_mois": diviser(ecart, 12)}

    levees = []
    for annee, d in dechets.items():
        if d["levees"] is None:
            continue
        forfait, prix = simulation["forfait"], simulation["prix"]
        en_plus = max(0, d["levees"] - forfait) if forfait is not None else None
        cout = en_plus * prix if en_plus is not None and prix is not None else None
        cout_reel = (d["abonnement"] or 0) + (cout or 0)
        levees.append({"annee": annee, "levees": d["levees"], "forfait": forfait, "supplementaires": en_plus,
                       "cout_supplementaires": cout, "abonnement": d["abonnement"], "cout_reel": cout_reel,
                       "cout_par_levee": cout_reel / d["levees"] if d["levees"] else None,
                       "intervalle": 365 / d["levees"] if d["levees"] else None})

    avec_avis = [a for a in tf["annees"] if a["saisie"] and a["avis"] is not None and a["base"] is not None]
    reference = avec_avis[-1] if avec_avis else None
    taux = h["teom_taux_avant"]
    teom = {"annee_base": reference and reference["annee"], "base": reference and reference["base"], "taux": taux,
            "cotisation": None, "frais": None, "theorique": None, "reel": None, "ecart": None}
    if comme_le_classeur:
        teom["reel"] = annees[-1]["dechets"] if annees else None
    elif facturees:
        teom["reel"] = service(facturees[-1])
    if reference is not None and taux is not None:
        teom["cotisation"] = produit(reference["base"], taux, pas=EURO)
        teom["frais"] = produit(teom["cotisation"], h_tf["frais_gestion_teom"] or 0, pas=EURO)
        teom["theorique"] = teom["cotisation"] + teom["frais"]
        if teom["reel"] is not None:
            teom["ecart"] = teom["reel"] - teom["theorique"]

    factures = [{"annee": a, "tarif": dechets[a]["tarif"], "abonnement": dechets[a]["abonnement"],
                 "regularisation": dechets[a]["regularisation"], "total": service(a)} for a in facturees]
    return {"annees": annees, "evolution": evolution, "factures": factures, "levees": levees,
            "simulation": simulation, "teom": teom, "hypotheses_manquantes": tf["hypotheses_manquantes"] + manquantes}

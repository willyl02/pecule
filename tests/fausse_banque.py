"""Une banque inventée, qui répond comme le service de connexion : aucune requête ne part pendant les essais."""
from __future__ import annotations

from datetime import date, timedelta
from functools import lru_cache

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa

from pecule import banque_api

APPLICATION = "0a1b2c3d-0000-4000-8000-00000000abcd"
RETOUR = "https://localhost:8771/banque/retour"
BANQUE = "Banque Exemple"


@lru_cache
def pem() -> str:
    """Une vraie clé, tirée au hasard pour l'essai."""
    return rsa.generate_private_key(public_exponent=65537, key_size=2048).private_bytes(
        serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()).decode("ascii")


def op(jour, montant, libelle, statut="BOOK"):
    """Une opération telle que le service l'écrit : montant positif, sens à part."""
    jour = jour.isoformat() if isinstance(jour, date) else jour
    return {"transaction_amount": {"amount": f"{abs(montant) / 100:.2f}", "currency": "EUR"}, "status": statut,
            "credit_debit_indicator": "DBIT" if montant < 0 else "CRDT",
            "booking_date": jour if statut == "BOOK" else None, "transaction_date": jour, "remittance_information": [libelle]}


class FausseBanque:
    def __init__(self, active=True, retours=(RETOUR,)):
        self.active, self.retours = active, list(retours)
        self.appels: list[tuple[str, str]] = []
        self.dernier: dict = {}                # le corps de la dernière demande d'accord
        self.sessions = 0
        self.soldes, self.operations = {"courant": 123456}, {"courant": []}
        self.erreur: Exception | None = None   # levée par les lectures de comptes

    def __call__(self, application, cle):
        """Remplace banque_api.fabrique."""
        assert application == APPLICATION and b"PRIVATE KEY" in cle
        return self

    def lectures(self) -> int:
        return sum(c.endswith("/balances") for _, c in self.appels)

    def appel(self, methode, chemin, **options):
        self.appels.append((methode, chemin))
        if chemin == "/application":
            return {"name": "Pécule", "active": self.active, "redirect_urls": self.retours}
        if chemin == "/aspsps":
            return {"aspsps": [{"name": BANQUE, "maximum_consent_validity": 90 * 86400, "psu_types": ["personal", "business"]},
                               {"name": "Autre Banque Exemple", "psu_types": ["personal"]}, {"name": "Pro Exemple", "psu_types": ["business"]}]}
        if chemin == "/auth":
            self.dernier = options["json"]
            return {"url": "https://banque.exemple/accord"}
        if chemin == "/sessions":
            self.sessions += 1
            return {"session_id": f"session-{self.sessions}", "access": {"valid_until": self.dernier["access"]["valid_until"]},
                    "accounts": [{"uid": f"{nom}-{self.sessions}", "identification_hash": f"empreinte-{nom}", "product": f"Compte {nom}",
                                  "cash_account_type": "CACC" if nom == "courant" else "SVGS",
                                  "account_id": {"iban": "FR7600000000000000000001234" if nom == "courant" else "FR7600000000000000000009876"}}
                                 for nom in self.soldes]}
        if methode == "DELETE":
            return {}
        if self.erreur:
            raise self.erreur
        uid = chemin.split("/")[2]
        nom, _, session = uid.partition("-")
        assert session == str(self.sessions), "un identifiant de compte ne sert que pour sa session"
        if chemin.endswith("/balances"):
            return {"balances": [{"balance_type": "XPCD", "balance_amount": {"amount": "1.00", "currency": "EUR"}},
                                 {"balance_type": "CLBD", "balance_amount": {"amount": f"{self.soldes[nom] / 100:.2f}", "currency": "EUR"},
                                  "reference_date": date.today().isoformat()}]}
        toutes = self.operations.get(nom, [])   # deux par page, pour éprouver la suite
        debut = int(options["params"].get("continuation_key", 0))
        return {"transactions": toutes[debut:debut + 2], "continuation_key": str(debut + 2) if debut + 2 < len(toutes) else None}


def installer(monkeypatch, **options) -> FausseBanque:
    banque = FausseBanque(**options)
    monkeypatch.setattr(banque_api, "fabrique", banque)
    return banque


def il_y_a(jours: int) -> date:
    return date.today() - timedelta(days=jours)

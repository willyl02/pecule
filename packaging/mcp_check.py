"""Vérifie que le connecteur Claude de Pécule démarre et répond, comme Claude Desktop le lancerait.

    python mcp_check.py <python de Pécule>

Sort en erreur si le serveur ne répond pas, si un outil autre que l'analyse du mois n'est pas en lecture seule (ou si
elle l'est) ou si « statut » échoue.
"""
from __future__ import annotations

import asyncio
import json
import os
import sys

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

OUTILS_ATTENDUS = 26
ECRITURES = {"enregistrer_analyse", "enregistrer_credits"}    # les deux écritures : analyse du mois, crédits


async def _verifier(python: str, env: dict) -> dict:
    params = StdioServerParameters(command=python, args=["-m", "pecule", "--mcp"], env=env)
    async with stdio_client(params) as (lecture, ecriture), ClientSession(lecture, ecriture) as session:
        await asyncio.wait_for(session.initialize(), timeout=60)
        outils = (await session.list_tools()).tools
        statut = await session.call_tool("statut", {})
    erreur = getattr(statut, "is_error", getattr(statut, "isError", False))   # selon la version du SDK MCP
    def seule(o) -> bool | None:
        return None if o.annotations is None else getattr(o.annotations, "read_only_hint",
                                                          getattr(o.annotations, "readOnlyHint", None))
    lecture_seule = all(seule(o) is (o.name not in ECRITURES) for o in outils)
    return {"outils": len(outils), "lecture_seule": lecture_seule,
            "ecritures": sorted(o.name for o in outils if seule(o) is not True),
            "statut": {"erreur": "statut a échoué"} if erreur else json.loads(statut.content[0].text)}


def verifier(python: str, env: dict) -> dict:
    """Lance « python -m pecule --mcp » avec `env`, initialise, liste les outils et appelle « statut »."""
    return asyncio.run(_verifier(python, env))


if __name__ == "__main__":
    r = verifier(sys.argv[1] if len(sys.argv) > 1 else sys.executable, {**os.environ, "PYTHONUTF8": "1"})
    if r["outils"] < OUTILS_ATTENDUS or not r["lecture_seule"] or "erreur" in r["statut"]:
        print(f"Réponse inattendue : {r}")
        sys.exit(1)
    print(f"connecteur Claude : {r['outils']} outils, tous en lecture seule sauf l'analyse du mois et les crédits ;"
          " « statut » répond")

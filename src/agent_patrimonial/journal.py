"""
Le journal des analyses (la traçabilité).

Chaque analyse est enregistrée sur UNE ligne JSON dans logs/journal_analyses.jsonl :
la date, la question, les clients concernés, les outils appelés, les anomalies du contrôle,
la réponse, et la décision du conseiller. C'est la trace exigée dans le conseil, et la base
du futur monitoring (taux de validation, anomalies, temps de réponse…).
"""
import json
from datetime import datetime
from pathlib import Path

from langchain_core.messages import AIMessage

from agent_patrimonial import config
from agent_patrimonial.parametres import RACINE

FICHIER_JOURNAL = RACINE / "logs" / "journal_analyses.jsonl"


def resumer_appels(messages: list) -> list[dict]:
    """La liste des outils appelés pendant l'analyse, avec leurs arguments."""
    return [{"outil": appel["name"], "arguments": appel["args"]}
            for m in messages if isinstance(m, AIMessage) for appel in (m.tool_calls or [])]


def ecrire(entree: dict, chemin: Path = FICHIER_JOURNAL) -> None:
    """Ajoute une ligne au journal (le dossier logs/ est créé s'il n'existe pas)."""
    chemin.parent.mkdir(parents=True, exist_ok=True)
    entree = {"date": datetime.now().isoformat(timespec="seconds"), "modele": config.OLLAMA_MODELE, **entree}
    with open(chemin, "a", encoding="utf-8") as f:
        f.write(json.dumps(entree, ensure_ascii=False, default=str) + "\n")


def lire(chemin: Path = FICHIER_JOURNAL) -> list[dict]:
    """Relit tout le journal (pour l'analyser, ou pour le monitoring)."""
    if not chemin.exists():
        return []
    with open(chemin, encoding="utf-8") as f:
        return [json.loads(ligne) for ligne in f if ligne.strip()]
"""
Évaluation de l'agent : pose chaque question du jeu d'évaluation, vérifie le comportement attendu
(outils appelés, mots attendus ou interdits, absence d'anomalie), calcule un score global
et enregistre le tout dans MLflow (un run par évaluation).

Lancer depuis la racine du projet (Ollama doit tourner) :
    python evaluation/evaluer.py                 # évaluation + MLflow
    python evaluation/evaluer.py --sans-mlflow   # évaluation seule
Voir les runs :
    mlflow ui --backend-store-uri sqlite:///mlflow.db --port 5000
"""
import argparse
import hashlib
import json
import os
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RACINE / "src"))

from agent_patrimonial.agent import demander  # noqa: E402  (charge aussi les réglages du .env)

FICHIER_CAS = RACINE / "evaluation" / "cas_evaluation.json"
DOSSIER_RESULTATS = RACINE / "evaluation" / "resultats"
NOM_EXPERIENCE = "agent-patrimonial-evaluation"


def evaluer_cas(cas: dict) -> dict:
    """Pose la question d'un cas et vérifie chaque attente. Renvoie le détail du résultat."""
    debut = time.time()
    resultat = demander(cas["question"])
    duree = time.time() - debut

    reponse = resultat["reponse"].lower()
    outils_appeles = {appel["outil"] for appel in resultat.get("outils_appeles", [])}
    echecs = []

    # 1) Les outils indispensables ont-ils été appelés ?
    for outil in cas.get("outils_obligatoires", []):
        if outil not in outils_appeles:
            echecs.append(f"outil non appelé : {outil}")
    # 2) Les mots attendus sont-ils dans la réponse ?
    for mot in cas.get("mots_obligatoires", []):
        if mot.lower() not in reponse:
            echecs.append(f"mot attendu absent : {mot}")
    # 3) Un mot qui signale une erreur connue est-il présent ?
    for mot in cas.get("mots_interdits", []):
        if mot.lower() in reponse:
            echecs.append(f"mot interdit présent : {mot}")
    # 4) Le contrôle automatique a-t-il laissé passer une anomalie ?
    if resultat.get("anomalies"):
        echecs.append(f"anomalies : {resultat['anomalies']}")

    return {
        "id": cas["id"],
        "reussi": not echecs,
        "echecs": echecs,
        "corrections_demandees": resultat.get("corrections_demandees", 0),
        "duree_secondes": round(duree, 1),
        "outils_appeles": sorted(outils_appeles),
    }


def empreinte(chemin: Path) -> str:
    """Les 8 premiers caractères de l'empreinte md5 d'un fichier : change dès qu'une ligne change."""
    return hashlib.md5(chemin.read_bytes()).hexdigest()[:8]


def commit_git() -> str:
    """Le commit Git du code évalué (ou « inconnu » si Git n'est pas disponible)."""
    try:
        return subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=RACINE,
                              capture_output=True, text=True, check=True).stdout.strip()
    except Exception:
        return "inconnu"


def enregistrer_dans_mlflow(reglages: dict, metriques: dict, resultats: list, fichier: Path) -> None:
    """Un run MLflow par évaluation : réglages de l'agent, scores, et fichier de résultats."""
    import mlflow  # importé ici : pas besoin de MLflow avec --sans-mlflow

    # Les runs sont rangés dans un simple fichier SQLite à la racine du projet (pas de serveur)
    mlflow.set_tracking_uri(os.getenv("MLFLOW_TRACKING_URI", f"sqlite:///{(RACINE / 'mlflow.db').as_posix()}"))
    mlflow.set_experiment(NOM_EXPERIENCE)
    with mlflow.start_run(run_name=f"eval_{reglages['modele']}_{datetime.now():%Y%m%d_%H%M}"):
        mlflow.set_tags({"commit_git": commit_git()})
        mlflow.log_params(reglages)
        mlflow.log_metrics(metriques)
        # La réussite de chaque cas (1 = réussi, 0 = échoué), pour voir lesquels progressent
        mlflow.log_metrics({f"cas_{r['id']}": int(r["reussi"]) for r in resultats})
        mlflow.log_artifact(str(fichier), artifact_path="resultats")
    print("Run enregistré dans MLflow")


def main() -> None:
    parser = argparse.ArgumentParser(description="Évalue l'agent sur le jeu d'évaluation")
    parser.add_argument("--sans-mlflow", action="store_true", help="n'envoie rien à MLflow")
    args = parser.parse_args()

    with open(FICHIER_CAS, encoding="utf-8-sig") as f:   # utf-8-sig : accepte le BOM ajouté par PowerShell
        cas_liste = json.load(f)

    resultats = []
    for numero, cas in enumerate(cas_liste, start=1):
        print(f"\n=== Cas {numero}/{len(cas_liste)} : {cas['id']} ===")
        r = evaluer_cas(cas)
        resultats.append(r)
        print("✅ réussi" if r["reussi"] else f"❌ échoué : {r['echecs']}")

    # Le score global
    n = len(resultats)
    metriques = {
        "taux_reussite": round(sum(r["reussi"] for r in resultats) / n, 3),
        "corrections_moyennes": round(sum(r["corrections_demandees"] for r in resultats) / n, 2),
        "duree_moyenne_secondes": round(sum(r["duree_secondes"] for r in resultats) / n, 1),
        "nb_cas": n,
    }
    # Ce qui définit la version évaluée : le modèle, la température, les consignes et le jeu de cas
    reglages = {
        "modele": os.getenv("OLLAMA_MODELE"),
        "temperature": os.getenv("TEMPERATURE"),
        "empreinte_agent": empreinte(RACINE / "src" / "agent_patrimonial" / "agent.py"),
        "empreinte_outils_agent": empreinte(RACINE / "src" / "agent_patrimonial" / "outils_agent.py"),
        "empreinte_cas": empreinte(FICHIER_CAS),
        # Les versions des données : si un client ou un paramètre change, l'empreinte change
        "empreinte_clients": empreinte(RACINE / "data" / "clients_fictifs.json"),
        "empreinte_parametres": empreinte(RACINE / "parametres" / "parametres_2026.json"),
        "empreinte_hypotheses": empreinte(RACINE / "parametres" / "hypotheses_2026.json"),
    }

    DOSSIER_RESULTATS.mkdir(exist_ok=True)
    fichier = DOSSIER_RESULTATS / f"evaluation_{datetime.now():%Y%m%d_%H%M}.json"
    with open(fichier, "w", encoding="utf-8") as f:
        json.dump({"reglages": reglages, "metriques": metriques, "cas": resultats}, f,
                  indent=2, ensure_ascii=False)

    print("\n=== Résultat global ===")
    for nom, valeur in metriques.items():
        print(f"  {nom} : {valeur}")
    print(f"Détail enregistré dans {fichier}")

    if not args.sans_mlflow:
        enregistrer_dans_mlflow(reglages, metriques, resultats, fichier)


if __name__ == "__main__":
    main()

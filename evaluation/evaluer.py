"""
Évaluation de l'agent : pose chaque question du jeu d'évaluation et vérifie le comportement attendu
(outils appelés, mots attendus ou interdits, absence d'anomalie). Calcule un score global.

Lancer depuis la racine du projet (Ollama doit tourner) :
    python evaluation/evaluer.py
"""
import json
import os
import sys
import time
from datetime import datetime
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RACINE / "src"))

from agent_patrimonial.agent import demander  # noqa: E402  (charge aussi les réglages du .env)

FICHIER_CAS = RACINE / "evaluation" / "cas_evaluation.json"
DOSSIER_RESULTATS = RACINE / "evaluation" / "resultats"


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


def main() -> None:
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
    # Les réglages de l'agent évalué (lus dans .env), pour savoir quelle version a obtenu ce score
    reglages = {"modele": os.getenv("OLLAMA_MODELE"), "temperature": os.getenv("TEMPERATURE")}

    DOSSIER_RESULTATS.mkdir(exist_ok=True)
    fichier = DOSSIER_RESULTATS / f"evaluation_{datetime.now():%Y%m%d_%H%M}.json"
    with open(fichier, "w", encoding="utf-8") as f:
        json.dump({"reglages": reglages, "metriques": metriques, "cas": resultats}, f,
                  indent=2, ensure_ascii=False)

    print("\n=== Résultat global ===")
    for nom, valeur in metriques.items():
        print(f"  {nom} : {valeur}")
    print(f"Détail enregistré dans {fichier}")


if __name__ == "__main__":
    main()

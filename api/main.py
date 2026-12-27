"""
L'API de l'agent patrimonial : le conseiller (ou l'application Streamlit) pose une question,
reçoit l'analyse de l'agent, puis envoie sa décision.

Lancer depuis la racine du projet (Ollama doit tourner) :
    python -m uvicorn api.main:app --port 8000
Puis ouvrir http://localhost:8000/docs
"""
import os
import sys
import urllib.request
from pathlib import Path

from fastapi import HTTPException
from fastapi_offline import FastAPIOffline  # même chose que FastAPI, avec l'affichage de /docs servi sans internet

# Rend le paquet agent_patrimonial importable (comme dans l'application et les tests)
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from agent_patrimonial.agent import demander, valider  # noqa: E402
from agent_patrimonial.donnees import charger_clients  # noqa: E402

from api.schemas import Analyse, Decision, Question  # noqa: E402

app = FastAPIOffline(title="API Agent patrimonial", version="0.1.0",
              description="Aide à la décision pour le conseiller : chaque proposition est validée par un humain.")


def ollama_joignable() -> bool:
    """Ollama répond-il ? (adresse lue dans .env, comme pour l'agent)"""
    url = os.getenv("OLLAMA_URL", "http://127.0.0.1:11434")
    try:
        # Adresse locale : on n'utilise jamais le proxy de l'entreprise pour cette vérification
        ouvreur = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        with ouvreur.open(url, timeout=2) as reponse:
            return reponse.status == 200
    except Exception:
        return False


@app.get("/health")
def sante():
    """L'API est-elle vivante, et le modèle de langage joignable ?"""
    return {"statut": "ok", "ollama_joignable": ollama_joignable(), "modele": os.getenv("OLLAMA_MODELE")}


@app.get("/clients")
def liste_clients():
    """Les clients connus : identifiant et nom (pour remplir une liste de choix)."""
    clients = charger_clients()
    return [{"client_id": cid, "nom": clients[cid].nom} for cid in sorted(clients)]


@app.post("/analyses", response_model=Analyse)
def analyser(demande: Question):
    """Pose une question à l'agent. L'analyse reste en attente de la décision du conseiller."""
    texte = demande.question
    if demande.client_id:
        # On vérifie le client AVANT d'appeler l'agent : pas besoin de déranger le modèle pour rien
        if demande.client_id not in charger_clients():
            raise HTTPException(status_code=404, detail=f"Client inconnu : {demande.client_id}")
        texte = f"Client {demande.client_id} : {texte}"
    # FastAPI exécute cette fonction à part (« def » et non « async def ») : l'API reste disponible pendant le calcul
    return demander(texte, afficher=False)


@app.post("/analyses/{analyse_id}/decision")
def decider(analyse_id: str, decision: Decision):
    """Enregistre la décision du conseiller dans le journal des analyses."""
    try:
        entree = valider(analyse_id, decision.decision, decision.commentaire)
    except Exception:
        raise HTTPException(status_code=404, detail=f"Analyse inconnue ou déjà décidée : {analyse_id}") from None
    return {"analyse_id": analyse_id, "decision": entree["decision"]}

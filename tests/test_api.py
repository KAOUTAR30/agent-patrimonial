"""Tests de l'API, sans appeler le modèle de langage (ils tournent aussi dans la CI, sans Ollama)."""
import os

# Des réglages par défaut si aucun fichier .env n'existe (cas de la CI)
os.environ.setdefault("OLLAMA_MODELE", "qwen2.5:3b")
os.environ.setdefault("OLLAMA_URL", "http://127.0.0.1:11434")
os.environ.setdefault("TEMPERATURE", "0")

from fastapi.testclient import TestClient  # noqa: E402

from api.main import app  # noqa: E402

client = TestClient(app)


def test_health_repond():
    reponse = client.get("/health")
    assert reponse.status_code == 200
    assert reponse.json()["statut"] == "ok"


def test_liste_des_11_clients():
    clients = client.get("/clients").json()
    assert len(clients) == 11
    assert {"client_id": "C007", "nom": "Amina Diallo"} in clients


def test_client_inconnu_refuse_sans_appeler_l_agent():
    reponse = client.post("/analyses", json={"question": "Que lui proposer ?", "client_id": "C999"})
    assert reponse.status_code == 404


def test_question_trop_courte_refusee():
    assert client.post("/analyses", json={"question": "?"}).status_code == 422


def test_decision_invalide_refusee():
    reponse = client.post("/analyses/abc123/decision", json={"decision": "peut-être"})
    assert reponse.status_code == 422

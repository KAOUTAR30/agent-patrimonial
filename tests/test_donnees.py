"""Tests du chargement des clients fictifs (données vérifiées par le modèle Client)."""
from agent_patrimonial.donnees import charger_clients


def test_les_11_clients_fictifs_sont_valides():
    # Les 11 clients du fichier passent tous les contrôles du modèle Client
    assert len(charger_clients()) == 11


def test_patrimoine_net_de_c004():
    client = charger_clients()["C004"]
    assert client.nom == "Jean-Pierre Durand"
    assert round(client.patrimoine_net()) == 858950


def test_patrimoine_net_de_c002():
    # Épargne + assurance vie + résidence principale - capital restant dû
    assert round(charger_clients()["C002"].patrimoine_net()) == 247000

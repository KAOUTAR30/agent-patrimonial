"""Tests des outils de calcul : impôt, épargne et conformité (sans LLM, donc sans Ollama)."""
import pytest

from agent_patrimonial.donnees import charger_clients
from agent_patrimonial.outils.conformite import controler_conformite
from agent_patrimonial.outils.epargne import simuler_placement
from agent_patrimonial.outils.impot import comparer_avec_avis


@pytest.fixture(scope="module")
def clients():
    # Les clients sont chargés une seule fois pour tous les tests de ce fichier
    return charger_clients()


# ---------- Impôt ----------

def test_impot_de_c002_coherent_avec_son_avis(clients):
    r = comparer_avec_avis(clients["C002"])
    assert r["impot_avis"] == 2925
    assert r["impot_estime"] == 2876
    assert r["coherent"] is True


# ---------- Épargne ----------

def test_simulation_assurance_vie_fonds_euros():
    r = simuler_placement("assurance_vie", "fonds_euros", 40000, 600, 20)
    central = r["scenarios"]["central"]
    assert central["rendement_brut_pct"] == 2.5
    assert central["capital_final_nominal"] == 227254
    # L'inflation réduit le pouvoir d'achat : le capital réel est plus faible que le nominal
    assert central["capital_final_reel"] < central["capital_final_nominal"]


def test_un_support_absent_de_l_enveloppe_renvoie_une_erreur():
    # Le fonds euros n'existe pas dans un PEA
    r = simuler_placement("pea", "fonds_euros", 1000, 0, 5)
    assert "erreur" in r


# ---------- Conformité ----------

def test_c007_alerte_si_epargne_de_precaution_insuffisante(clients):
    r = controler_conformite(clients["C007"], "assurance_vie", "fonds_euros", 1000)
    assert r["decision"] == "ALERTE"
    assert any("précaution" in alerte for alerte in r["alertes"])


def test_c007_prudente_ne_peut_pas_investir_en_actions_sur_un_pea(clients):
    r = controler_conformite(clients["C007"], "pea", "actions_diversifiees", 150)
    assert r["decision"] == "BLOQUANT"

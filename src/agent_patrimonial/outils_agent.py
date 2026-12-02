"""
Les outils que l'agent (Qwen) peut appeler.

Chaque outil « emballe » une fonction des modules outils/ avec le décorateur @tool.
- Sa docstring est LUE par Qwen : elle lui dit à quoi sert l'outil et quand l'utiliser.
- Les outils reçoivent l'IDENTIFIANT du client (par exemple « C007 ») : c'est le code qui va
  chercher ses chiffres. Qwen ne recopie jamais un montant, donc il ne peut pas se tromper en le recopiant.
- En cas de problème (client inconnu, produit impossible), l'outil renvoie un message d'erreur clair
  au lieu de planter : l'agent peut alors corriger sa demande ou poser une question.
"""
import json

from langchain_core.tools import tool

from agent_patrimonial.donnees import charger_clients, enregistrer_nouveau_client
from agent_patrimonial.outils.conformite import controler_conformite, epargne_precaution
from agent_patrimonial.outils.epargne import HYPOTHESES, economie_impot_per, simuler_placement
from agent_patrimonial.outils.impot import comparer_avec_avis, impot_du_client

CLIENTS = charger_clients()


def _json(donnees) -> str:
    """Les outils renvoient du texte JSON, que Qwen sait lire."""
    return json.dumps(donnees, ensure_ascii=False, default=str)


def _client(client_id: str):
    """Retrouve un client, ou None s'il n'existe pas."""
    return CLIENTS.get(client_id.strip().upper())


def _client_inconnu(client_id: str) -> str:
    return _json({"erreur": f"client inconnu : {client_id}", "clients_possibles": list(CLIENTS)})


@tool
def consulter_client(client_id: str) -> str:
    """Renvoie le profil complet d'un client : situation, revenus, dépenses, épargne, immobilier,
    avis d'imposition, objectif, horizon, profil de risque, connaissances et perte acceptable.
    À utiliser EN PREMIER dès qu'une question concerne un client précis (identifiant de la forme C001)."""
    c = _client(client_id)
    if c is None:
        return _client_inconnu(client_id)
    profil = c.model_dump()
    profil["patrimoine_net"] = round(c.patrimoine_net())
    profil["taux_endettement_pct"] = c.taux_endettement_pct()
    return _json(profil)


@tool
def verifier_epargne_precaution(client_id: str) -> str:
    """Vérifie si l'épargne disponible du client couvre son besoin de précaution
    (plusieurs mois de dépenses essentielles). À vérifier avant de proposer un placement non disponible."""
    c = _client(client_id)
    return _client_inconnu(client_id) if c is None else _json(epargne_precaution(c))


@tool
def estimer_impot(client_id: str) -> str:
    """Estime l'impôt sur le revenu du client (parts, taux moyen, tranche marginale TMI) et le compare
    à son avis d'imposition. L'impôt réel est celui de l'avis ; l'estimation sert aux simulations."""
    c = _client(client_id)
    if c is None:
        return _client_inconnu(client_id)
    return _json({"estimation": impot_du_client(c), "comparaison_avec_avis": comparer_avec_avis(c)})


@tool
def lister_produits() -> str:
    """Liste les enveloppes (livret_a, ldds, assurance_vie, pea, per) et, pour chacune, les supports
    autorisés (livret, fonds_euros, monetaire, obligations, actions_diversifiees).
    À utiliser pour choisir une combinaison enveloppe + support valide."""
    return _json({nom: e["valeur"]["supports"] for nom, e in HYPOTHESES["enveloppes"].items()})


@tool
def simuler_un_placement(enveloppe: str, support: str, capital_initial: float,
                         versement_mensuel: float, duree_annees: int) -> str:
    """Simule un placement (enveloppe + support) en 3 scénarios : prudent, central, dynamique.
    Donne le capital final en euros courants et en euros d'aujourd'hui (après inflation), les gains,
    les frais et des alertes. Les rendements sont des hypothèses, jamais des garanties."""
    return _json(simuler_placement(enveloppe, support, capital_initial, versement_mensuel, duree_annees))


@tool
def estimer_economie_per(client_id: str, versement_annuel: float) -> str:
    """Estime l'économie d'impôt d'un versement annuel sur un PER : l'impôt est recalculé avant et après
    la déduction du versement. Donne aussi le coût réel du versement."""
    c = _client(client_id)
    return _client_inconnu(client_id) if c is None else _json(economie_impot_per(c, versement_annuel))


@tool
def verifier_conformite(client_id: str, enveloppe: str, support: str, montant: float) -> str:
    """Vérifie si un placement (enveloppe + support + montant) peut être proposé au client.
    Renvoie CONFORME, ALERTE ou BLOQUANT, avec les motifs et les conditions à remplir.
    OBLIGATOIRE pour CHAQUE placement cité dans une proposition, avant de le citer."""
    c = _client(client_id)
    return _client_inconnu(client_id) if c is None else _json(controler_conformite(c, enveloppe, support, montant))


@tool
def enregistrer_client(fiche: dict) -> str:
    """Enregistre un NOUVEAU client décrit par le conseiller, qui n'a pas encore d'identifiant.
    « fiche » contient les informations données, avec ces clés : nom, age, situation_familiale
    (célibataire, marié, pacsé, divorcé, veuf), enfants_a_charge, statut (actif, retraité, sans emploi),
    revenu_imposable (annuel), revenu_net_mensuel, depenses_essentielles_mensuelles, mensualites_credits,
    capacite_epargne_mensuelle, prestations_sociales_mensuelles, pension_alimentaire_versee_annuelle,
    fiscalite {impot_revenu_annuel, nombre_parts, revenu_fiscal_reference},
    epargne {compte_courant, livret_a, ldds, assurance_vie, pea, per}, objectif, horizon_annees,
    profil_risque (prudent, équilibré, dynamique), connaissances (débutant, intermédiaire, expert),
    perte_max_acceptable_pct. Les montants sont des nombres, sans texte ni symbole €.
    N'invente AUCUNE valeur : ne mets que ce que le conseiller a dit.
    Si la fiche est incomplète, l'outil renvoie les questions à poser au conseiller."""
    return _json(enregistrer_nouveau_client(fiche, CLIENTS))


OUTILS = [enregistrer_client, consulter_client, verifier_epargne_precaution, estimer_impot, lister_produits,
          simuler_un_placement, estimer_economie_per, verifier_conformite]


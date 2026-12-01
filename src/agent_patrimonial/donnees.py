"""
Le chargement et l'enregistrement des clients.

- Les clients de test sont dans data/clients_fictifs.json.
- Les NOUVEAUX clients, créés pendant une conversation, sont enregistrés à part,
  dans data/clients_nouveaux.json, pour ne jamais modifier les données de test.
Chaque client est vérifié par le modèle Client (Pydantic) avant d'être accepté.
"""
import json
from pathlib import Path

from pydantic import ValidationError

from agent_patrimonial.modeles import Client

# Le dossier racine du projet : deux niveaux au-dessus de ce fichier (src/agent_patrimonial/)
RACINE = Path(__file__).resolve().parents[2]
FICHIER_CLIENTS = RACINE / "data" / "clients_fictifs.json"
FICHIER_NOUVEAUX = RACINE / "data" / "clients_nouveaux.json"

# Les questions à poser au conseiller quand une information obligatoire manque
QUESTIONS = {
    "nom": "Quel est le nom du client ?",
    "age": "Quel âge a le client ?",
    "situation_familiale": "Quelle est sa situation familiale (célibataire, marié, pacsé, divorcé, veuf) ?",
    "statut": "Est-il actif, retraité ou sans emploi ?",
    "revenu_imposable": "Quel est son revenu imposable annuel ?",
    "revenu_net_mensuel": "Quel est son revenu net mensuel ?",
    "depenses_essentielles_mensuelles": "Quelles sont ses dépenses essentielles par mois (logement, alimentation, transport) ?",
    "capacite_epargne_mensuelle": "Combien peut-il épargner par mois ?",
    "fiscalite": "Que dit son avis d'imposition : impôt payé, nombre de parts et revenu fiscal de référence ?",
    "objectif": "Quel est son objectif (projet, retraite, transmission, précaution…) ?",
    "horizon_annees": "Dans combien d'années aura-t-il besoin de cet argent ?",
    "profil_risque": "Quel est son profil de risque (prudent, équilibré, dynamique) ?",
    "connaissances": "Quel est son niveau de connaissances financières (débutant, intermédiaire, expert) ?",
    "perte_max_acceptable_pct": "Quelle perte en capital pourrait-il accepter, en % ?",
}


def _lire(chemin: Path) -> list:
    if not chemin.exists():
        return []
    with open(chemin, encoding="utf-8") as f:
        return json.load(f)


def charger_clients(chemin: Path = FICHIER_CLIENTS, avec_nouveaux: bool = True) -> dict[str, Client]:
    """Lit et vérifie les clients (de test, puis nouveaux). Renvoie un dictionnaire {identifiant: client}."""
    donnees = _lire(chemin) + (_lire(FICHIER_NOUVEAUX) if avec_nouveaux else [])

    clients, erreurs = {}, []
    for brut in donnees:
        try:
            client = Client(**brut)                    # Pydantic vérifie chaque champ
            clients[client.id_client] = client
        except ValidationError as e:
            for err in e.errors():
                champ = ".".join(str(x) for x in err["loc"])
                erreurs.append(f"{brut.get('id_client', '?')} – {champ} : {err['msg']}")

    if erreurs:
        raise ValueError("Clients invalides :\n" + "\n".join(erreurs))
    if len(clients) != len(donnees):
        raise ValueError("Deux clients ont le même identifiant")
    return clients


def _nettoyer(valeur):
    """Retire les champs vides (None ou texte vide), y compris à l'intérieur de l'épargne ou de la fiscalité."""
    if isinstance(valeur, dict):
        propre = {k: _nettoyer(v) for k, v in valeur.items() if v not in (None, "")}
        return {k: v for k, v in propre.items() if v != {}}               # un sous-dictionnaire vide disparaît
    return valeur


def enregistrer_nouveau_client(fiche: dict, clients: dict[str, Client]) -> dict:
    """Vérifie une fiche de nouveau client. Si elle est complète et valide, l'enregistre et
    lui donne un identifiant ; sinon, renvoie les questions à poser et les erreurs à corriger."""
    numero = max(int(i[1:]) for i in clients) + 1 if clients else 1
    fiche = _nettoyer(fiche)                                              # on retire les champs vides
    fiche["id_client"] = f"C{numero:03d}"

    try:
        client = Client(**fiche)
    except ValidationError as e:
        manquants = sorted({str(err["loc"][0]) for err in e.errors() if err["type"] == "missing"})
        erreurs = [f"{'.'.join(str(x) for x in err['loc'])} : {err['msg']}"
                   for err in e.errors() if err["type"] != "missing"]
        return {"statut": "incomplet",
                "questions": [QUESTIONS.get(m, f"Quelle est la valeur de « {m} » ?") for m in manquants],
                "erreurs": erreurs}

    nouveaux = _lire(FICHIER_NOUVEAUX) + [client.model_dump()]
    with open(FICHIER_NOUVEAUX, "w", encoding="utf-8") as f:
        json.dump(nouveaux, f, ensure_ascii=False, indent=2)
    clients[client.id_client] = client                                    # disponible tout de suite
    return {"statut": "enregistré", "client_id": client.id_client, "nom": client.nom}

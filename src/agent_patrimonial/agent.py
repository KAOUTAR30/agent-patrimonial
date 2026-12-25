"""
L'agent patrimonial (LangGraph + Qwen via Ollama).

Le graphe :
    agent (Qwen réfléchit) ──► outils (les calculs) ──► agent … ──► contrôle ──► validation ──► fin
                                                                     │            (le conseiller)
                                         réponse à corriger ◄────────┘ (2 essais au plus)

Le nœud CONTRÔLE vérifie la réponse finale avant de la laisser passer :
1. chaque CHIFFRE de la réponse doit venir d'un outil (ou de la question) : Qwen n'invente pas de montant ;
2. chaque PRODUIT cité doit avoir été vérifié par l'outil de conformité.
Si ce n'est pas le cas, la réponse est renvoyée à Qwen avec la liste des problèmes.

Le nœud VALIDATION met le graphe en PAUSE : la proposition attend la décision du conseiller
(validée, refusée ou à corriger). Chaque analyse est ensuite écrite dans le journal.
"""
import re
import time
import uuid
from typing import Annotated, TypedDict

from langchain_core.messages import AIMessage, HumanMessage, SystemMessage, ToolMessage
from langchain_ollama import ChatOllama
from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import END, START, StateGraph
from langgraph.graph.message import add_messages
from langgraph.prebuilt import ToolNode
from langgraph.types import Command, interrupt

from agent_patrimonial import config, journal
from agent_patrimonial.outils_agent import OUTILS

# ---------------------------------------------------------------------
# 1. LES CONSIGNES : les règles du conseiller, tirées des premiers tests
# ---------------------------------------------------------------------
CONSIGNES = SystemMessage(content="""Tu es l'assistant d'un conseiller patrimonial dans une banque française.
Tu prépares une analyse POUR LE CONSEILLER : tu t'adresses à lui, jamais directement au client
(écris « la cliente » ou « le client », pas « vous »). La décision appartient toujours au conseiller.

Règles strictes :
1. Si la question concerne un client précis (identifiant de la forme C001), consulte d'abord son profil avec consulter_client.
   Pour une question générale (« c'est quoi un PER ? »), réponds directement, sans outil.
2. N'écris AUCUN chiffre (montant, taux, plafond, durée calculée) qui ne vienne pas du résultat d'un outil ou de la question.
   Ne fais jamais de calcul toi-même : pour une simulation, utilise simuler_un_placement.
3. Avant de citer un placement, vérifie-le avec verifier_conformite, avec l'enveloppe ET le support.
   Ne propose jamais un placement BLOQUANT. Pour une ALERTE, explique les motifs et les conditions.
4. Vérifie l'épargne de précaution avant de proposer un placement non disponible immédiatement.
5. Utilise lister_produits pour choisir une combinaison enveloppe + support valide.
6. S'il manque une information essentielle, pose la question au lieu de supposer.
   Pour un NOUVEAU client, décrit sans identifiant, appelle enregistrer_client avec uniquement les informations données.
   Si l'outil renvoie des questions, pose-les au conseiller et arrête-toi là, sans rien proposer.
   S'il renvoie un identifiant, utilise-le ensuite avec les autres outils.
7. Précise que les rendements sont des hypothèses et les montants des estimations.
8. Réponds en français, simplement. Termine par : « Proposition à valider par le conseiller. »""")

# Les mots qui désignent un produit dans une réponse, et l'enveloppe correspondante
PRODUITS = {"livret a": "livret_a", "ldds": "ldds", "assurance vie": "assurance_vie",
            "assurance-vie": "assurance_vie", "pea": "pea", "per": "per"}
NB_ESSAIS_MAX = 2


# ---------------------------------------------------------------------
# 2. L'ÉTAT : ce que le graphe garde en mémoire pendant une question
# ---------------------------------------------------------------------
class Etat(TypedDict):
    messages: Annotated[list, add_messages]    # la conversation, qui s'allonge à chaque étape
    essais: int                                # le nombre de corrections déjà demandées
    anomalies: list                            # les problèmes restants après le contrôle
    decision: dict                             # la décision du conseiller


# ---------------------------------------------------------------------
# 3. LE CONTRÔLE DES CHIFFRES ET DES PRODUITS
# ---------------------------------------------------------------------
# Un nombre : « 4 600 », « 227 134 », « 2,5 », « 0.017 »…
NOMBRE = re.compile(r"\d{1,3}(?:[ \u202f\u00a0]\d{3})+(?:[.,]\d+)?|\d+(?:[.,]\d+)?")


def extraire_nombres(texte: str) -> list[float]:
    """Les nombres d'un texte, au format français ou anglais."""
    nombres = []
    for brut in NOMBRE.findall(texte):
        propre = re.sub(r"[ \u202f\u00a0]", "", brut).replace(",", ".")
        try:
            nombres.append(float(propre))
        except ValueError:
            pass
    return nombres


def chiffres_inconnus(reponse: str, sources: str) -> list[float]:
    """Les chiffres de la réponse qu'on ne retrouve dans aucune source (avec une tolérance d'arrondi)."""
    connus = set()
    for n in extraire_nombres(sources):
        connus.update({n, n * 100, n / 100})                 # 0.017 et 1,7 % sont le même taux
    inconnus = []
    for trouve in NOMBRE.finditer(reponse):
        n = extraire_nombres(trouve.group())[0]
        pourcentage = reponse[trouve.end():trouve.end() + 2].strip().startswith("%")
        if n.is_integer() and n < 10 and not pourcentage:    # les petits entiers : 3 mois, 2 enfants…
            continue
        tolerance = 0.05 if pourcentage else max(1.0, abs(n) * 0.005)    # un taux doit être précis
        if not any(abs(n - c) <= tolerance for c in connus):
            inconnus.append(n)
    return inconnus


def produits_non_verifies(reponse: str, messages: list) -> list[str]:
    """Les produits cités dans la réponse sans avoir été vérifiés par verifier_conformite."""
    verifies = {appel["args"].get("enveloppe") for m in messages if isinstance(m, AIMessage)
                for appel in (m.tool_calls or []) if appel["name"] == "verifier_conformite"}
    texte = f" {reponse.lower()} "
    cites = {env for mot, env in PRODUITS.items() if re.search(rf"\b{re.escape(mot)}\b", texte)}
    return sorted(cites - verifies)


# ---------------------------------------------------------------------
# 4. LES NŒUDS DU GRAPHE
# ---------------------------------------------------------------------
llm = ChatOllama(model=config.OLLAMA_MODELE, base_url=config.OLLAMA_URL, temperature=config.TEMPERATURE,
                 reasoning=False, client_kwargs={"trust_env": False})
llm_avec_outils = llm.bind_tools(OUTILS)


def noeud_agent(etat: Etat):
    """Qwen lit la conversation et décide : appeler des outils, ou répondre."""
    return {"messages": [llm_avec_outils.invoke([CONSIGNES] + etat["messages"])]}


def noeud_controle(etat: Etat):
    """Vérifie la réponse finale ; s'il y a un problème, la renvoie à Qwen (2 essais au plus)."""
    messages = etat["messages"]
    reponse = messages[-1].content
    question = " ".join(m.content for m in messages if isinstance(m, HumanMessage))
    resultats_outils = " ".join(m.content for m in messages if isinstance(m, ToolMessage))

    anomalies = []
    inconnus = chiffres_inconnus(reponse, question + " " + resultats_outils)
    if inconnus:
        anomalies.append(f"chiffres qui ne viennent d'aucun outil : {inconnus}")
    non_verifies = produits_non_verifies(reponse, messages)
    if non_verifies:
        anomalies.append(f"produits cités sans vérification de conformité : {non_verifies}")

    if anomalies and etat.get("essais", 0) < NB_ESSAIS_MAX:
        correction = HumanMessage(content="CONTRÔLE AUTOMATIQUE : ta réponse a des problèmes. "
                                  + " ; ".join(anomalies)
                                  + ". Corrige-la : utilise les outils, et n'écris que des chiffres issus de leurs résultats.")
        return {"messages": [correction], "essais": etat.get("essais", 0) + 1, "anomalies": anomalies}
    return {"anomalies": anomalies}


def noeud_validation(etat: Etat):
    """Met le graphe en pause : la proposition attend la décision du conseiller."""
    reponse = etat["messages"][-1].content
    decision = interrupt({"proposition": reponse, "anomalies": etat.get("anomalies", [])})
    return {"decision": decision}


def apres_agent(etat: Etat):
    """Le carrefour : des outils demandés → outils ; sinon → contrôle."""
    return "outils" if etat["messages"][-1].tool_calls else "controle"


def apres_controle(etat: Etat):
    """Après le contrôle : une correction a été demandée → retour à l'agent ; sinon → fin."""
    return "agent" if isinstance(etat["messages"][-1], HumanMessage) else "validation"


# ---------------------------------------------------------------------
# 5. LE GRAPHE
# ---------------------------------------------------------------------
graphe = StateGraph(Etat)
graphe.add_node("agent", noeud_agent)
graphe.add_node("outils", ToolNode(OUTILS))
graphe.add_node("controle", noeud_controle)
graphe.add_node("validation", noeud_validation)
graphe.add_edge(START, "agent")
graphe.add_conditional_edges("agent", apres_agent, {"outils": "outils", "controle": "controle"})
graphe.add_edge("outils", "agent")
graphe.add_conditional_edges("controle", apres_controle, {"agent": "agent", "validation": "validation"})
graphe.add_edge("validation", END)
agent = graphe.compile(checkpointer=MemorySaver())       # la mémoire permet de reprendre après la pause


# ---------------------------------------------------------------------
# 6. POSER UNE QUESTION, PUIS VALIDER LA PROPOSITION
# ---------------------------------------------------------------------
def demander(question: str, afficher: bool = True) -> dict:
    """Pose une question à l'agent. Il s'arrête sur une proposition en attente de validation.
    Renvoie la proposition, les anomalies, et l'identifiant de l'analyse (pour la valider ensuite)."""
    analyse_id = uuid.uuid4().hex[:8]
    reglages = {"configurable": {"thread_id": analyse_id}, "recursion_limit": 40}
    debut = time.time()
    for etat in agent.stream({"messages": [HumanMessage(content=question)], "essais": 0, "anomalies": []},
                             reglages, stream_mode="values"):
        dernier = etat["messages"][-1]
        if afficher and isinstance(dernier, AIMessage) and dernier.tool_calls:
            for appel in dernier.tool_calls:
                print(f"🔧 {appel['name']} {appel['args']}")
        if afficher and isinstance(dernier, HumanMessage) and dernier.content.startswith("CONTRÔLE"):
            print(f"🛑 {dernier.content[:160]}…")
    etat = agent.get_state(reglages).values
    reponse = next(m.content for m in reversed(etat["messages"]) if isinstance(m, AIMessage))
    duree = round(time.time() - debut, 1)
    agent.update_state(reglages, {"decision": {"duree_secondes": duree, "question": question}})
    return {"analyse_id": analyse_id, "reponse": reponse, "anomalies": etat.get("anomalies", []),
            "duree_secondes": duree, "outils_appeles": journal.resumer_appels(etat["messages"]), "corrections_demandees": etat.get("essais", 0)}


def valider(analyse_id: str, decision: str, commentaire: str = "") -> dict:
    """Le conseiller donne sa décision : « validée », « refusée » ou « à corriger ».
    Le graphe reprend après la pause, et l'analyse est écrite dans le journal."""
    if decision not in ("validée", "refusée", "à corriger"):
        raise ValueError("La décision doit être « validée », « refusée » ou « à corriger ».")
    reglages = {"configurable": {"thread_id": analyse_id}}
    infos = agent.get_state(reglages).values.get("decision", {})
    agent.invoke(Command(resume={"decision": decision, "commentaire": commentaire}), reglages)
    etat = agent.get_state(reglages).values

    messages = etat["messages"]
    appels = journal.resumer_appels(messages)
    entree = {
        "analyse_id": analyse_id,
        "question": infos.get("question"),
        "clients": sorted({a["arguments"].get("client_id") for a in appels if a["arguments"].get("client_id")}),
        "outils_appeles": appels,
        "corrections_demandees": etat.get("essais", 0),
        "anomalies": etat.get("anomalies", []),
        "reponse": next(m.content for m in reversed(messages) if isinstance(m, AIMessage)),
        "decision": decision, "commentaire": commentaire,
        "duree_secondes": infos.get("duree_secondes"),
    }
    journal.ecrire(entree)
    return entree

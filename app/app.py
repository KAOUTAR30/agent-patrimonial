"""
Application Streamlit de l'agent patrimonial : le conseiller choisit un client, pose sa question,
lit l'analyse de l'agent, puis la valide, la refuse ou demande une correction.

Lancer depuis la racine du projet :
    streamlit run app/app.py
"""
import sys
from pathlib import Path

import streamlit as st

# Rend le paquet agent_patrimonial importable (comme sys.path.insert(0, 'src') dans nos essais)
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from agent_patrimonial.agent import demander, valider  # noqa: E402
from agent_patrimonial.donnees import charger_clients  # noqa: E402

st.set_page_config(page_title="Agent patrimonial", page_icon="💼", layout="wide")
st.title("💼 Agent d'aide au conseil patrimonial")
st.caption("Aide à la décision pour le conseiller : chaque proposition doit être validée par un humain.")


@st.cache_data
def liste_clients():
    """Les clients fictifs, chargés une seule fois : identifiant -> fiche."""
    return charger_clients()


clients = liste_clients()

# ---------- Colonne de gauche : le client ----------
with st.sidebar:
    st.header("Client")
    choix = st.selectbox(
        "Choisir un client",
        ["Nouveau client (décrit dans la question)"] + sorted(clients),
        format_func=lambda c: c if c not in clients else f"{c} – {clients[c].nom}",
    )
    if choix in clients:
        client = clients[choix]
        st.metric("Patrimoine net", f"{round(client.patrimoine_net()):,} ".replace(",", " "))
        # Quelques informations utiles, affichées seulement si elles existent dans la fiche
        for champ, libelle in [("age", "Âge"), ("profil_risque", "Profil de risque"),
                               ("objectif", "Objectif"), ("revenu_net_mensuel", "Revenu net mensuel")]:
            valeur = getattr(client, champ, None)
            if valeur is not None:
                st.write(f"**{libelle}** : {valeur}")

# ---------- La question ----------
question = st.text_area(
    "Question du conseiller",
    placeholder="Exemple : Que peut-on proposer pour préparer les études des enfants ?",
    height=100,
)

if st.button("Analyser", type="primary", disabled=not question.strip()):
    # Le client choisi est ajouté au début de la question, pour que l'agent sache de qui on parle
    texte = question if choix not in clients else f"Client {choix} : {question}"
    with st.spinner("L'agent analyse la situation (environ 30 à 60 secondes)…"):
        st.session_state["resultat"] = demander(texte)
    st.session_state["decision_enregistree"] = None

# ---------- Le résultat ----------
resultat = st.session_state.get("resultat")
if resultat:
    st.subheader("Analyse de l'agent")
    st.markdown(resultat["reponse"])

    # Les contrôles automatiques : ce que le conseiller doit savoir avant de valider
    if resultat.get("anomalies"):
        st.error(f"Anomalies détectées : {resultat['anomalies']}")
    if resultat.get("corrections_demandees"):
        st.info(f"L'agent a dû corriger sa réponse {resultat['corrections_demandees']} fois avant de répondre.")

    with st.expander("Outils appelés par l'agent"):
        for appel in resultat.get("outils_appeles", []):
            st.write(f"🔧 **{appel['outil']}** {appel['arguments']}")

    # ---------- La validation humaine ----------
    st.subheader("Décision du conseiller")
    decision = st.radio("Décision", ["validée", "refusée", "à corriger"], horizontal=True)
    commentaire = st.text_input("Commentaire (facultatif)")
    if st.button("Enregistrer la décision"):
        valider(resultat["analyse_id"], decision, commentaire)
        st.session_state["decision_enregistree"] = decision

    if st.session_state.get("decision_enregistree"):
        st.success(f"Décision « {st.session_state['decision_enregistree']} » enregistrée dans le journal.")

"""
Page « Suivi » : le monitoring de l'agent, à partir du journal des analyses.
Chaque analyse décidée par un conseiller (validée, refusée, à corriger) y est enregistrée.
"""
import json
from pathlib import Path

import pandas as pd
import streamlit as st

RACINE = Path(__file__).resolve().parents[2]          # le dossier du projet (app/pages/ → app/ → projet)
JOURNAL = RACINE / "logs" / "journal_analyses.jsonl"

st.set_page_config(page_title="Suivi de l'agent", page_icon="📊", layout="wide")
st.title("📊 Suivi de l'agent")
st.caption("Le comportement réel de l'agent, jugé par les décisions des conseillers.")


def lire_journal() -> pd.DataFrame:
    """Lit le journal ligne par ligne (une analyse par ligne). Une ligne abîmée est ignorée."""
    if not JOURNAL.exists():
        return pd.DataFrame()
    lignes = []
    for ligne in JOURNAL.read_text(encoding="utf-8").splitlines():
        try:
            lignes.append(json.loads(ligne))
        except json.JSONDecodeError:
            continue
    df = pd.DataFrame(lignes)
    if not df.empty:
        df["date"] = pd.to_datetime(df["date"], errors="coerce")
        df["jour"] = df["date"].dt.date
        df["a_des_anomalies"] = df["anomalies"].apply(lambda a: bool(a))
    return df


df = lire_journal()
if df.empty:
    st.info("Aucune analyse décidée pour l'instant : le journal est vide.")
    st.stop()

# ---------- Les indicateurs principaux ----------
n = len(df)
part = lambda decision: (df["decision"] == decision).mean()   # la part d'une décision parmi toutes

col1, col2, col3, col4, col5, col6 = st.columns(6)
col1.metric("Analyses décidées", n)
col2.metric("Validées", f"{part('validée'):.0%}")
col3.metric("À corriger", f"{part('à corriger'):.0%}")
col4.metric("Refusées", f"{part('refusée'):.0%}")
col5.metric("Corrections moyennes", f"{df['corrections_demandees'].mean():.2f}")
col6.metric("Durée moyenne", f"{df['duree_secondes'].mean():.0f} s")

if df["a_des_anomalies"].any():
    st.error(f"{df['a_des_anomalies'].sum()} analyse(s) avec des anomalies relevées par le contrôle automatique.")

# ---------- L'évolution dans le temps ----------
st.subheader("Décisions des conseillers, jour par jour")
st.bar_chart(pd.crosstab(df["jour"], df["decision"]))

# ---------- Les outils les plus utilisés ----------
st.subheader("Outils les plus appelés par l'agent")
outils = df["outils_appeles"].explode().dropna().apply(lambda appel: appel["outil"])
st.bar_chart(outils.value_counts())

# ---------- La comparaison des modèles (utile après un changement de modèle) ----------
if "modele" in df.columns and df["modele"].nunique() > 1:
    st.subheader("Par modèle")
    st.dataframe(df.groupby("modele").agg(
        analyses=("analyse_id", "count"),
        taux_validation=("decision", lambda d: (d == "validée").mean()),
        corrections_moyennes=("corrections_demandees", "mean"),
    ))

# ---------- Les cas à étudier : candidats pour le jeu d'évaluation ----------
st.subheader("Analyses refusées ou à corriger")
st.caption("Chacune est un cas réel où l'agent s'est trompé : à ajouter au jeu d'évaluation.")
a_etudier = df[df["decision"] != "validée"]
if a_etudier.empty:
    st.success("Aucune analyse refusée ou à corriger.")
else:
    st.dataframe(a_etudier[["date", "question", "decision", "commentaire"]].sort_values("date", ascending=False),
                 hide_index=True, use_container_width=True)

# ---------- Les dernières analyses ----------
with st.expander("Les 10 dernières analyses"):
    st.dataframe(df[["date", "question", "decision", "corrections_demandees", "duree_secondes"]]
                 .sort_values("date", ascending=False).head(10), hide_index=True, use_container_width=True)

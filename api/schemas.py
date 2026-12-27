"""Le format des données reçues et renvoyées par l'API (vérifié automatiquement par Pydantic)."""
from typing import Literal

from pydantic import BaseModel, Field


class Question(BaseModel):
    """Ce que le conseiller envoie : sa question, et éventuellement le client concerné."""
    question: str = Field(min_length=3, max_length=2000)
    client_id: str | None = None          # ex. "C007" ; absent pour un nouveau client décrit dans la question


class Analyse(BaseModel):
    """Ce que l'agent renvoie : sa proposition, en attente de la décision du conseiller."""
    analyse_id: str
    reponse: str
    anomalies: list
    outils_appeles: list
    corrections_demandees: int
    duree_secondes: float


class Decision(BaseModel):
    """La décision du conseiller sur une analyse."""
    decision: Literal["validée", "refusée", "à corriger"]   # toute autre valeur est refusée (erreur 422)
    commentaire: str = Field(default="", max_length=1000)

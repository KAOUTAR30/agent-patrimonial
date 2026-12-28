# Agent d'aide au conseil patrimonial

Un agent IA qui aide un **conseiller patrimonial** à analyser la situation d'un client et à préparer des propositions d'épargne **conformes à son profil**. L'agent calcule, vérifie et explique ; **le conseiller décide**.

> Projet personnel de Kaoutar Semkaoui (ML Engineer, ancienne conseillère patrimoniale). Toutes les données clients sont **fictives**.

## Principes

- **Aucun chiffre inventé** : chaque montant vient d'un outil de calcul en Python, jamais du modèle de langage.
- **Conformité d'abord** : aucun produit n'est proposé sans vérification (épargne de précaution, risque du support, perte acceptable, endettement).
- **Connaissance client** : s'il manque une information indispensable, l'agent ne propose rien et liste les questions à poser au client.
- **Validation humaine** : chaque analyse se termine par « Proposition à valider par le conseiller », et la décision (validée, refusée, à corriger) est enregistrée.
- **LLM local** : le modèle tourne avec Ollama, sur la machine ; aucune donnée n'est envoyée à une API externe.
- **Paramètres sourcés et datés** : taux, plafonds et barèmes 2026 sont rangés à part, avec leur source, et repérés quand ils doivent être revérifiés.

## Fonctionnement

1. Le conseiller choisit un client (ou décrit un nouveau client) et pose sa question dans l'application Streamlit.
2. L'agent LangGraph, avec un modèle Qwen servi par Ollama, choisit les outils à appeler.
3. Les outils calculent : situation du client, épargne de précaution, impôt (comparé à l'avis d'imposition), simulations de placement (3 scénarios, frais, inflation), économie d'impôt du PER, conformité.
4. Un **contrôle automatique** relit la réponse : un chiffre qui ne vient d'aucun outil, ou un produit cité sans vérification de conformité, est renvoyé à l'agent pour correction.
5. Le conseiller lit l'analyse, puis la valide, la refuse ou demande une correction. Tout est enregistré dans un journal.

## Organisation du projet

| Dossier ou fichier | Contenu |
| --- | --- |
| `src/agent_patrimonial/modeles.py` | la fiche client (Pydantic) : épargne, immobilier, fiscalité déclarée |
| `src/agent_patrimonial/donnees.py` | le chargement et le contrôle des clients |
| `src/agent_patrimonial/parametres.py` | la lecture des paramètres réglementaires |
| `src/agent_patrimonial/outils/` | les calculs : `impot.py`, `epargne.py`, `conformite.py` |
| `src/agent_patrimonial/outils_agent.py` | les outils mis à disposition de l'agent |
| `src/agent_patrimonial/agent.py` | l'agent LangGraph, ses consignes et le contrôle automatique |
| `src/agent_patrimonial/journal.py` | le journal des analyses et des décisions |
| `src/agent_patrimonial/config.py` | les réglages lus dans `.env` |
| `data/clients_fictifs.json` | 11 clients fictifs (avis d'impôt, biens immobiliers, épargne) |
| `parametres/` | les paramètres réglementaires et les hypothèses 2026 |
| `app/app.py` | l'application Streamlit du conseiller |
| `tests/` | les tests des données et des outils de calcul |

## Installation

Prérequis : Python 3.11 (testé avec Python 3.11.16), et [Ollama](https://ollama.com) avec un modèle capable d'appeler des outils (par exemple Qwen).

```bash
git clone https://github.com/KAOUTAR30/agent-patrimonial.git
cd agent-patrimonial
pip install -r requirements.txt

# Créer ses réglages à partir du modèle, puis choisir le modèle Ollama
cp .env.example .env
```

Derrière un proxy d'entreprise, ajouter `localhost` et `127.0.0.1` à la variable `NO_PROXY`, sinon les appels à Ollama sont envoyés au proxy.

## Utilisation

```bash
# L'application du conseiller (http://localhost:8501)
streamlit run app/app.py

# Ou une question directement en Python
python -c "import sys; sys.path.insert(0, 'src'); from agent_patrimonial.agent import demander; print(demander('Que propose-t-on à la cliente C007 pour les études de ses enfants ?')['reponse'])"
```

## Tests

```bash
pip install -r requirements-dev.txt
python -m pytest -v
```

Les tests vérifient les données clients et les outils de calcul (impôt, épargne, conformité). Ils n'utilisent pas le modèle de langage : ils sont rapides et reproductibles.

## Limites et pistes d'amélioration

- L'agent peut mal remplir un paramètre d'outil : par exemple, passer le solde actuel d'un livret à la place d'un nouveau versement. Piste : des noms de paramètres plus explicites, et un jeu d'évaluation qui couvre ce cas.
- Le contrôle automatique vérifie que les chiffres viennent d'un outil, mais pas que l'outil a été appelé avec les bons arguments.
- L'application traite une question à la fois : une conversation suivie permettrait de répondre directement aux questions de découverte de l'agent.
- Un nouveau client enregistré n'apparaît dans la liste qu'après le rechargement des données.
- La fiscalité à la sortie des placements n'est pas encore prise en compte dans les simulations.

## MLOps

| Étape | Mise en place |
| --- | --- |
| Environnement reproductible | versions figées dans `requirements.txt` et `requirements-dev.txt`, Python 3.11.16 |
| Intégration continue | GitHub Actions lance les tests à chaque pull request (`.github/workflows/ci.yml`) |
| Évaluation de l'agent | jeu de questions types et comportement attendu (`evaluation/`) |
| Suivi des expériences | chaque évaluation est un run MLflow : réglages, empreintes du code et des données, scores |
| API de service | FastAPI : santé, clients, analyses, décision du conseiller (`api/`) |
| Déploiement sans Docker | scripts de lancement et d'arrêt, démarrage automatique à l'ouverture de session (`deploiement/`) |
| Monitoring | page « Suivi » de l'application : décisions des conseillers, corrections, anomalies, durée |

```bash
# Évaluer l'agent et enregistrer le run dans MLflow
python evaluation/evaluer.py
mlflow ui --backend-store-uri sqlite:///mlflow.db --port 5000

# Lancer et arrêter l'API (port 8000) et l'application (port 8501)
powershell -ExecutionPolicy Bypass -File deploiement\lancer_services.ps1
powershell -ExecutionPolicy Bypass -File deploiement\arreter_services.ps1
```

Le script de lancement contient le chemin du Python de l'environnement : à adapter sur une autre machine.
"""Configuration commune des tests : rend le paquet agent_patrimonial importable."""
import sys
from pathlib import Path

# Ajoute le dossier src au chemin de Python (comme sys.path.insert(0, 'src') dans nos essais)
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

# EDF Horizon

Observatoire et prévision de l'électricité française et corse — défi 2 (EDF).
Version publiée de l'application : https://ines26236.github.io/edf-horizon/

## Données

Données ouvertes officielles : **RTE éCO2mix** (via ODRÉ) pour la France, **open data d'EDF** pour la Corse.
Elles sont **mises à jour chaque nuit** par la tâche GitHub `Mise à jour des données`
(`.github/workflows/maj-donnees.yml`) : téléchargement (`scripts/fetch_data.py`), recalcul
(`scripts/prepare_data.py`, `scripts/prepare_corse.py`), puis publication dans `data/`.
Le site lit `data/` au lancement : aucune recompilation n'est nécessaire.

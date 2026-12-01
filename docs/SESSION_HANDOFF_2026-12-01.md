# Point de reprise — 1er décembre 2026

Branche `laurent/lucy-qpu-pilot` (non fusionnée dans `main` ; ne pas fusionner
sans accord de Laurent). Tout le travail ci-dessous est **hors ligne** : aucune
soumission QPU, aucune requête distante, aucune heure TGCC.

## Où on en est

* Pilote du 30/11 : 3 × 1000 tirs faits, budget épuisé
  ([LUCY_TGCC_THRESHOLD.md](LUCY_TGCC_THRESHOLD.md)).
* Étape 1 (dossier P40) **livrée** :
  [LUCY_P40_CAMPAIGN.md](LUCY_P40_CAMPAIGN.md).
  * code : `hardware/lucy_p40.py` (campagne) et `hardware/p40_threshold.py`
    (modèle seuil, ajustement, analyse, puissance) ;
  * tests : `tests/test_lucy_p40.py`, `tests/test_p40_threshold.py` ;
  * sorties : `qpu/tgcc/p40-campaign-prep-2026-12-01/` (prédictions, budget
    Fisher + Monte-Carlo 200 répétitions, démonstration synthétique).
* Étape 3 (plan de la partie QPU du manuscrit) **rédigée** :
  [MANUSCRIT_QPU_PLAN.md](MANUSCRIT_QPU_PLAN.md). `paper/` n'est pas modifié.
* `lucy_threshold.py`, `lucy_tgcc.py`, les acquisitions et `results/validated`
  sont inchangés depuis `450b636`.

Commits de la session : `f4e492d` (adaptateur + modèle), `efda483` (doc,
budget, plan manuscrit), `0ab3a7a` (sorties de préparation), plus ce point.

## Chiffres clés

| Niveau | Tirs | Jobs | r=1/3 vs x=0 | r=1/5 vs x=0 | σ(x) calibration |
| --- | --- | --- | --- | --- | --- |
| naïf 7 × 1000 | 7 000 | 7 | 3,2σ | 1,2σ | 0,13 |
| minimal | 26 000 | 11 | 7,7σ | 3,4σ | 0,056 |
| recommandé | 56 000 | 20 | 10σ | 5,4σ | 0,042 |

À η = 2,82 % déclarée. Le nombre de tirs nécessaire varie comme 1/η, donc
×2,3 à 1,25 % ; règle : si l'η déclarée au `live-check` est < 2 %, arrêter
et réautoriser.

## Bloquants avant tout tir (Laurent)

1. Coût et unité de facturation à obtenir de TGCC (inconnus ici).
2. Générer plans + manifeste **dans `ccc-quantum`** : Perceval 1.2.3 sérialise
   autrement que 1.3.0, donc le SHA du manifeste diffère de celui produit en
   local.
3. Remplir `qpu/lucy-p40-campaign.local.json` (ignoré par Git) à partir de
   `qpu/configs/lucy_p40_authorization.example.json` avec le projet, les tirs
   et le coût ; valider avec `check-authorization`.
4. Autorisation explicite (projet, tirs, coût) avant `run`.

## Environnement local

* `.venv` créée le 01/12 depuis `requirements-research-lock.txt`, plus
  `pip install -e . --no-deps ruff` (Python 3.12.3, Perceval 1.3.0). Elle est
  ignorée par Git : à recréer sur une autre machine.
* `.venv/bin/python -m pytest` : 571 tests passent (~25 s).
* `.venv/bin/ruff check .` : 730 erreurs **préexistantes** (pas de config
  ruff dans le dépôt) ; les nouveaux fichiers sont propres
  (`ruff check` sur `lucy_p40.py`, `p40_threshold.py`, les deux tests et
  `scripts/lucy_p40_budget.py`).
* `.exclude` (ajout de `.pytest_cache`) : modification locale de Laurent,
  laissée non commitée.

## Suites possibles

* Après la campagne autorisée : `lucy_p40 analyze` sur les captures, puis
  rédiger le bloc (ii) du manuscrit avec `table_p40_qpu.tex` et
  `fig_p40_qpu.pdf`.
* Dès maintenant si souhaité : rédiger le bloc (i) (pilote) dans
  `paper/sections/06_pilot.tex`, et corriger les phrases « no hardware
  measurements » de l'abstract, de l'intro et de la discussion. Cela demande
  l'accord de Laurent, car `paper/` est sous `FROZEN.md`.
* Question au support TGCC : multiplexer plusieurs circuits de 4 modes dans un
  même job (12 entrées connectées) pour les garder dans la même fenêtre de
  calibration.
* Limites connues : fenêtre de calibration non contrôlable (attentes de 13 à
  29 min par job au pilote) ; sans bootstrap, les z sont un peu trop dispersés
  (sd 1,1–1,25) ; g2, temps mort et filtre fournisseur ne sont pas modélisés.

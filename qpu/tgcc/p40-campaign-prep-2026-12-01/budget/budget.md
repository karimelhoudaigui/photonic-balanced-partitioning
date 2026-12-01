# Budget P40 — sortie de scripts/lucy_p40_budget.py

Créé 2026-12-01T11:04:50.655817+00:00. Hypothèses : x = 0.88, asymétrie (1.0, 1.13, 1.0, 1.0), dark 1e-05, transmittances déclarées (0.0282, 0.0225, 0.0125).

## naive_5x1000_plus_calibration — 7000 tirs, 7 jobs

| η | σ_x calib | σ_x P40 seul | σ_x global | C2 r=1/3 | sép. r=1/3 | C2 r=1/5 | sép. r=1/5 | écart min. détectable r=1/5 |
|---|---|---|---|---|---|---|---|---|
| eta=0.0282 | 0.130 | 0.188 | 0.106 | 8 | 3.2 σ | 11 | 1.2 σ | 0.394 |
| eta=0.0225 | 0.146 | 0.211 | 0.119 | 7 | 2.8 σ | 9 | 1.1 σ | 0.442 |
| eta=0.0125 | 0.197 | 0.286 | 0.161 | 4 | 2.1 σ | 5 | 0.8 σ | 0.593 |

Temps d'exécution estimé : 2–47 min ; attentes : 1.5–3.4 h (deux jobs observés).

## minimal — 26000 tirs, 11 jobs

| η | σ_x calib | σ_x P40 seul | σ_x global | C2 r=1/3 | sép. r=1/3 | C2 r=1/5 | sép. r=1/5 | écart min. détectable r=1/5 |
|---|---|---|---|---|---|---|---|---|
| eta=0.0282 | 0.056 | 0.076 | 0.044 | 50 | 7.7 σ | 90 | 3.4 σ | 0.141 |
| eta=0.0225 | 0.062 | 0.085 | 0.049 | 40 | 6.9 σ | 72 | 3.0 σ | 0.158 |
| eta=0.0125 | 0.083 | 0.115 | 0.066 | 22 | 5.1 σ | 40 | 2.3 σ | 0.212 |

Temps d'exécution estimé : 6–173 min ; attentes : 2.4–5.3 h (deux jobs observés).

## recommended — 56000 tirs, 20 jobs

| η | σ_x calib | σ_x P40 seul | σ_x global | C2 r=1/3 | sép. r=1/3 | C2 r=1/5 | sép. r=1/5 | écart min. détectable r=1/5 |
|---|---|---|---|---|---|---|---|---|
| eta=0.0282 | 0.042 | 0.057 | 0.033 | 84 | 10.0 σ | 226 | 5.4 σ | 0.090 |
| eta=0.0225 | 0.047 | 0.064 | 0.038 | 67 | 8.9 σ | 180 | 4.8 σ | 0.101 |
| eta=0.0125 | 0.063 | 0.087 | 0.051 | 37 | 6.6 σ | 99 | 3.6 σ | 0.135 |

Temps d'exécution estimé : 13–373 min ; attentes : 4.3–9.7 h (deux jobs observés).

## Validation Monte-Carlo (η = 2,82 %)

| niveau | vérité | σ(x̂) | z r=1/3 (moy, sd) | P(\|z\|>1,96) r=1/3 | P(\|z\|>1,96) r=1/5 | P(test global p<0,05) |
|---|---|---|---|---|---|---|
| minimal | consistent | 0.055 | 0.00, 1.25 | 0.09 | 0.05 | 0.07 |
| minimal | p40_overlap_0.7 | 0.059 | -2.15, 1.30 | 0.57 | 0.07 | 0.34 |
| recommended | consistent | 0.043 | -0.01, 1.08 | 0.07 | 0.10 | 0.08 |
| recommended | p40_overlap_0.7 | 0.047 | -2.77, 1.35 | 0.70 | 0.26 | 0.58 |

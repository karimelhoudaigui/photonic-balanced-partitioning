# Répartition optimisée des tirs — campagne P40 multiplexée

Créé 2026-12-04T02:13:51.061676+00:00. Hors ligne ; x commun, dérive non modélisée.

## η = 0.0282

| plan | jobs | tirs | σ(x) calib | sép. r=1/3 | sép. r=1/5 | écart min. r=1/5 | C2 r=1/3 | C2 r=1/5 |
|---|---|---|---|---|---|---|---|---|
| plan simple recommandé | 20 | 56000 | 0.042 | 10.0 σ | 5.4 σ | 0.090 | 84 | 226 |
| multiplexé (Fisher du 4/12) | 7 | 56000 | 0.038 | 11.8 σ | 5.7 σ | 0.084 | 118 | 255 |
| multiplexé optimisé | 7 | 56000 | 0.025 | 7.5 σ | 5.3 σ | 0.089 | 47 | 221 |
| multiplexé optimisé, minimal (MDD r=1/5) | 7 | 54600 | 0.025 | 7.4 σ | 5.3 σ | 0.090 | 46 | 216 |
| minimal, HOM dans chaque job (MDD r=1/5) | 11 | 40700 | 0.031 | 5.1 σ | 5.3 σ | 0.090 | 22 | 219 |
| minimal, sans contrainte HOM par job (MDD r=1/5) | 8 | 32000 | 0.061 | 5.3 σ | 5.7 σ | 0.089 | 24 | 255 |

Tirs minimaux par nombre de jobs (HOM dans chaque job) : 4 jobs → 212000 (> 10 000/job), 5 jobs → 89500 (> 10 000/job), 6 jobs → 64800 (> 10 000/job), 7 jobs → 54600, 8 jobs → 48800, 9 jobs → 45000, 10 jobs → 43000, 11 jobs → 40700, 12 jobs → 43200
  Composition retenue : hom | hom | hom ; p40_r1_5 | p40_r1_5 | hom ; p40_r0 | hom | p40_r1_5 ; hom | p40_r1_20 | p40_r1_10 ; p40_r1_5 | p40_r1_5 | hom ; p40_r1_5 | p40_r1_5 | hom ; p40_r1_5 | p40_r1_3 | hom ; p40_r1_5 | p40_r1_5 | hom ; p40_r1_5 | p40_r1_5 | hom ; p40_r1_5 | p40_r1_5 | hom ; p40_r1_5 | hom | p40_r1_3
Tirs minimaux par nombre de jobs (sans contrainte HOM par job) : 4 jobs → 55200 (> 10 000/job), 5 jobs → 41000, 6 jobs → 35400, 7 jobs → 32900, 8 jobs → 32000, 9 jobs → 32400, 10 jobs → 36000, 11 jobs → 39600, 12 jobs → 43200
  Composition retenue : hom | hom | hom ; p40_r1_5 | p40_r1_5 | p40_r1_3 ; p40_r1_5 | p40_r0 | p40_r1_5 ; p40_r1_5 | p40_r1_20 | p40_r1_10 ; p40_r1_5 | p40_r1_5 | p40_r1_5 ; p40_r1_5 | p40_r1_5 | p40_r1_5 ; p40_r1_5 | p40_r1_3 | p40_r1_5 ; p40_r1_5 | p40_r1_5 | p40_r1_5

Jobs optimisés à 7 × 8 000 (blocs A | B | C) : hom | hom | hom ; p40_r1_5 | p40_r1_5 | hom ; p40_r1_3 | hom | p40_r1_5 ; hom | p40_r1_5 | p40_r1_3 ; p40_r1_5 | p40_r0 | hom ; p40_r1_20 | p40_r1_10 | hom ; p40_r1_5 | p40_r1_5 | hom

## η = 0.0125

| plan | jobs | tirs | σ(x) calib | sép. r=1/3 | sép. r=1/5 | écart min. r=1/5 | C2 r=1/3 | C2 r=1/5 |
|---|---|---|---|---|---|---|---|---|
| plan simple recommandé | 20 | 56000 | 0.063 | 6.6 σ | 3.6 σ | 0.135 | 37 | 99 |
| multiplexé (Fisher du 4/12) | 7 | 56000 | 0.058 | 7.7 σ | 3.7 σ | 0.129 | 51 | 109 |
| multiplexé optimisé | 7 | 56000 | 0.039 | 6.8 σ | 2.9 σ | 0.160 | 40 | 67 |
| multiplexé optimisé, minimal (MDD r=1/5) | 7 | 176400 | 0.022 | 12.1 σ | 5.2 σ | 0.090 | 126 | 212 |
| minimal, HOM dans chaque job (MDD r=1/5) | 12 | 103200 | 0.030 | 7.1 σ | 5.3 σ | 0.090 | 43 | 217 |
| minimal, sans contrainte HOM par job (MDD r=1/5) | 12 | 73200 | 0.059 | 6.0 σ | 5.6 σ | 0.090 | 31 | 249 |

Tirs minimaux par nombre de jobs (HOM dans chaque job) : 4 jobs → 496400 (> 10 000/job), 5 jobs → 620000 (> 10 000/job), 6 jobs → 250200 (> 10 000/job), 7 jobs → 176400 (> 10 000/job), 8 jobs → 144800 (> 10 000/job), 9 jobs → 127800 (> 10 000/job), 10 jobs → 117000 (> 10 000/job), 11 jobs → 108900, 12 jobs → 103200
  Composition retenue : hom | hom | hom ; p40_r1_5 | p40_r1_3 | hom ; p40_r1_3 | hom | p40_r1_5 ; hom | p40_r1_5 | p40_r1_10 ; p40_r1_5 | p40_r1_5 | hom ; p40_r1_5 | p40_r1_5 | hom ; p40_r1_5 | hom | p40_r1_3 ; p40_r1_5 | p40_r1_5 | hom ; p40_r1_5 | p40_r1_3 | hom ; p40_r1_5 | p40_r1_5 | hom ; p40_r1_20 | p40_r0 | hom ; p40_r1_5 | p40_r1_5 | hom
Tirs minimaux par nombre de jobs (sans contrainte HOM par job) : 4 jobs → 250800 (> 10 000/job), 5 jobs → 130500 (> 10 000/job), 6 jobs → 101400 (> 10 000/job), 7 jobs → 89600 (> 10 000/job), 8 jobs → 83200 (> 10 000/job), 9 jobs → 79200, 10 jobs → 77000, 11 jobs → 74800, 12 jobs → 73200
  Composition retenue : hom | hom | hom ; p40_r1_5 | p40_r1_5 | p40_r1_3 ; p40_r1_5 | p40_r1_5 | p40_r1_5 ; p40_r1_5 | p40_r1_20 | p40_r1_10 ; p40_r1_5 | p40_r1_5 | p40_r1_5 ; p40_r1_5 | p40_r1_3 | p40_r1_5 ; p40_r1_5 | p40_r1_5 | p40_r1_5 ; p40_r1_5 | p40_r1_5 | p40_r1_5 ; p40_r1_3 | p40_r1_5 | p40_r1_5 ; p40_r1_5 | p40_r0 | hom ; p40_r1_5 | p40_r1_5 | p40_r1_3 ; p40_r1_5 | hom | p40_r1_5

Jobs optimisés à 7 × 8 000 (blocs A | B | C) : hom | hom | hom ; p40_r1_5 | p40_r1_3 | hom ; p40_r1_3 | hom | p40_r1_5 ; hom | p40_r1_5 | p40_r1_3 ; p40_r1_5 | p40_r0 | hom ; p40_r1_20 | p40_r1_10 | hom ; p40_r1_5 | p40_r1_3 | hom


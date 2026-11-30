# Pilote Lucy/TGCC v2 — détection seuil

Version du 30 novembre 2026, branche `laurent/lucy-qpu-pilot`. Ce document
complète [LUCY_TGCC.md](LUCY_TGCC.md) : l'adaptateur v1 (PNR, entrée
`|1,1,0,0>`) est conservé mais **ne peut pas tourner** sur la machine
réellement exposée par TGCC. Le module `hardware/lucy_threshold.py` l'adapte.

## 1. Ce que la passerelle TGCC expose réellement

Sources : sonde en lecture seule du 2026-11-30 11:03 UTC
([extrait versionné](../qpu/tgcc/lucy-probe-2026-11-30.json), SHA-256 du
`probe.json` brut conservé sur TGCC), relevé du 2026-11-19 et
`get_job_info` du job SJob105058.

| Élément | Valeur observée | Conséquence |
| --- | --- | --- |
| Route | `qlmaas.qpus.QuandelaQPU()` + `perceval_interop.MyQLMHelper` | conforme au guide CEA ; `qat.qpus.QuandelaQPU` n'existe pas |
| Conteneur `ccc-quantum` | Python 3.12.3, perceval-quandela 1.2.3, perceval-interop 1.2.5, myqlm/qlmaas 1.14.1, numpy 2.5.5 | différent du venv local (Perceval 1.3.0) ; unitaire vérifiée identique (erreur 0.0) |
| Plateforme | `processor_name: qpu:bellatrix`, « Bellatrix QPU », type `PHYSICAL` | identité vérifiée avant soumission |
| Matériel (job info) | fabricant Quandela, modèle `EuroQCS_Device` | — |
| Détection | **`threshold`** (0/1 clic par mode) | pas de PNR : bunching `(2,0,0,0)` vu comme `(1,0,0,0)` |
| Entrées connectées | 0, 2, 5, 7, 8, 10, 13, 15, 16, 18, 20, 23 | **mode 1 non connecté** : `|1,1,0,0>` non préparable |
| Contraintes | 1–24 modes, 1–12 photons, pas de multiphoton par mode | 4 modes / 2 photons admis |
| Commandes | `sample_count`, `samples` | `sample_count` utilisé |
| Filtre `final_mode_number` | « états ayant un photon sur des modes non utilisés ignorés » | filtre fournisseur déclaré, non nié |
| `MyQLMHelper` | pas de `retrieve_name` | l'identité vient de `specs.processor_name` |

### Lucy et Bellatrix

**Établi** : la QPU photonique de TGCC se présente comme `qpu:bellatrix`
(« Bellatrix QPU ») et le job comme `EuroQCS_Device` de Quandela.

**Interprétation non vérifiée** : *Lucy* est le nom public de l'ordinateur
photonique Quandela installé au TGCC (EuroQCS-France, EuroHPC) ; *Bellatrix*
serait le nom de la plateforme/processeur côté Quandela (leurs machines portent
des noms d'étoiles). Très probablement Lucy = Bellatrix, mais aucune source
officielle consultée ne le confirme (documentation CEA en maintenance le
30/11). Le code vérifie donc `qpu:bellatrix` tel que renvoyé, et ce dépôt
n'écrit pas « Lucy » sans cette réserve. À confirmer auprès du support TGCC.

### Calibrations et statut de la plateforme

Le champ `platform_status` des specs prend notamment la valeur
`calibration`. Pendant ce temps la machine n'exécute pas les jobs utilisateurs ;
les performances affichées sont celles mesurées par la dernière calibration.
Description générale (non vérifiée pour Bellatrix) : réglage de la source à
boîte quantique (pureté g2, indiscernabilité HOM), recalage des déphaseurs de
la puce (~1 150 composants sur 24 modes, qui dérivent thermiquement), mesure
des pertes (transmittance). Ces calibrations sont déclenchées par le
fournisseur, pas par nos jobs ni par nos lectures.

| UTC (30/11) | Statut | File | Transmittance | HOM | g2 |
| --- | --- | --- | --- | --- | --- |
| 11:03 | `running` | 0 | 1,25 % | 89,66 % | 2,15 % |
| ≈12:00 | `calibration` (1er `run` refusé, rien soumis) | — | — | — | — |
| 12:14 | `running` | 0 | 2,82 % | 91,56 % | 1,94 % |
| 12:20 | SJob105058 soumis | — | — | — | — |
| 12:42 | `calibration` | 1 | 2,82 % | 91,56 % | 1,94 % |

Valeurs **déclarées par le fournisseur**, pas une calibration indépendante.
Statuts acceptés avant soumission : `available`, `running` ; tout autre
(`calibration`, maintenance…) bloque. Un job déjà en file attend la fin de la
calibration. Vue rapide : `tgcc-tools/qpu-status` du dépôt
quantum-maxcut-pasqal-ising-tgcc (lecture seule).

## 2. Protocole adapté

* **Entrée physique `|1,0,1,0>` puis `PERM(0,2,1,3)`** : le photon du mode 2 est
  routé vers le mode logique 1, les sorties gardent les étiquettes logiques.
  Vérifié : `U_phys = U_log·P` exactement, loi SLOS physique = loi logique
  scellée (écart ≤ 5×10⁻³²), dans le venv local et dans le conteneur.
* **Observables seuil** : motifs de clics sur les 4 modes, jamais requalifiés
  PNR. Paramètres : `min_detected_photons=1`, `use_photon_recycling=false`
  (demandé, non confirmé côté fournisseur), `final_mode_number=4`.
* **Shots** = détections non vides du fournisseur, pas des tentatives
  d'émission. `physical_attempts=null` partout.

Lois idéales sans perte, en clics :

| Circuit | Bosons indiscernables | Distinguables |
| --- | --- | --- |
| identity | `1100` : 1 | `1100` : 1 |
| hom | `1000`, `0100` : ½ chacun ; `1100` : 0 | `1100` : ½ ; `1000`, `0100` : ¼ |
| pair_mixing | `1100`, `1001`, `0110`, `0011` : ¼ | identique |

Analyse (`analyze`, séparée des données natives) :

* **clics simples** : avec η ≈ 1–3 %, ~97–99 % des 1 000 shots ont un seul clic ;
  leur répartition par mode teste les taux de séparation et le routage
  (idéal : identity/hom ½,½,0,0 ; pair_mixing ¼ partout) ;
* **coïncidences** : fraction `c = C₂/N` ; HOM via `r = c_hom / c_identity`,
  visibilité `V = 1 − 2r` sous hypothèses (transmissions égales, taux non vide
  indépendant du bunching en détection seuil, g2 et dark counts négligés,
  même calibration) ; bornes de ratio conservatrices (Bonferroni, ≥ 95 %) ;
* attendu statistique : ~6 (η=1,25 %) à ~14 (η=2,82 %) coïncidences pour
  l'identité sur 1 000 shots — la visibilité HOM sera peu contrainte.

## 3. Garde-fous

* Plafonds du pilote (délégation de Karim, 30/11) : 3 acquisitions,
  1 000 shots et 1 000 échantillons chacune, 3 000 shots au total.
* **Registre** `results/qpu/lucy-pilot-ledger/` : une entrée créée en exclusif
  *avant* `submit`, donc les soumissions interrompues comptent.
* Autorisation par plan (`qpu/configs/lucy_threshold_authorization.example.json`,
  copie locale `qpu/lucy-tgcc-<circuit>.local.json` ignorée par Git) : SHA du
  plan, plafonds, fournisseur et détecteur attendus, cinq confirmations.
* Juste avant soumission : fournisseur, détecteur, entrées connectées,
  contraintes et statut relus en direct.
* `submit` de qlmaas 1.14.1 peut **ne pas rendre la main** pendant que le job
  est en file : les ids QLMaaS sont relevés avant `submit` et après
  interruption. Aucune resoumission automatique ; `status`/`fetch` par id.

## 4. Commandes (conteneur `ccc-quantum`, racine du dépôt)

```sh
export PYTHONPATH="$PWD/src" OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
M=photonic_balanced_partitioning.hardware.lucy_threshold
python3 qpu/tgcc/lucy_probe.py --output results/qpu/lucy-probe-NN --allow-remote-query
python3 -m $M ledger-init --output results/qpu/lucy-pilot-ledger          # une fois
python3 -m $M plan --circuit identity --output results/qpu/lucy-identity-plan-01
python3 -m $M preflight --plan .../plan.json --output results/qpu/lucy-identity-preflight-01
python3 -m $M live-check --authorization qpu/lucy-tgcc-identity.local.json --output results/qpu/lucy-live-check-<UTC>
python3 -m $M run --execute-qpu --plan .../plan.json --authorization ... --output results/qpu/lucy-identity-capture-NN
python3 -m $M status --job-id SJobNNNNNN
python3 -m $M fetch --job-id SJobNNNNNN --plan .../plan.json --output results/qpu/lucy-identity-fetch-NN
python3 -m $M analyze --capture <dir> [--capture <dir> ...] --output results/qpu/lucy-analysis-NN
```

`plan`, `preflight`, `ledger-*` et `analyze` n'ouvrent aucune connexion ;
`live-check`, `status` et `fetch` lisent sans soumettre ; seul `run` soumet.

## 5. Journal d'acquisition

| # | Circuit | Plan SHA-256 | Commit | Job | État |
| --- | --- | --- | --- | --- | --- |
| — | identity | `8e60461b…3f14` | `0ff247c` | aucun | 12:10 et 12:11 UTC, refusés avant soumission (`calibration`) ; traces `lucy-identity-capture-01--`, `-01` |
| 1 | identity | `8e60461b…3f14` | `0ff247c` | **SJob105058** | soumis 12:20:08, exécuté 12:48:49–12:49:03 UTC (attente d'une calibration) ; **capturé** |

Registre : 1 acquisition, 1 000 shots réservés sur 3 000.
Enregistrement versionné : [01-identity-SJob105058.json](../qpu/tgcc/acquisitions/01-identity-SJob105058.json)
(comptes, empreintes des fichiers natifs, provenance, analyse). Les fichiers
natifs restent sur TGCC (et copie opérateur), hors Git.

Comportement client constaté : avec qlmaas 1.14.1, `QuandelaQPU.submit()`
**ne rend la main qu'à la fin du job** (identifiants et résultat écrits à
12:49). Le délai local doit donc couvrir file d'attente et calibrations.

### Résultat 1 — identité (SJob105058)

1 000 détections non vides (shots fournisseur), `physical_attempts=null` :

| Motif de clics (modes logiques 0123) | Counts |
| --- | --- |
| `0100` | 523 |
| `1000` | 463 |
| `1100` | 14 |
| tout autre motif (clics en 2 ou 3, ≥ 3 clics) | 0 |

* **Routage conforme** : 986/986 clics simples en modes 0/1 (borne Wilson
  95 % basse 0,996) et 14/14 coïncidences sur `1100` (borne basse 0,785).
  Aucun clic en modes 2/3 : diaphonie < 0,39 % (borne haute) à ce niveau de
  statistique.
* **Fraction de coïncidences** `c = 0,014` [0,0084 ; 0,0234]. Pour comparaison
  seulement, η/(2−η) avec la transmittance *déclarée* 2,82 % donne 0,0143 ; ce
  n'est pas une mesure indépendante de η (hypothèses : transmissions égales,
  dark counts négligés).
* **Clics simples asymétriques** : mode 1 = 0,530 [0,499 ; 0,561] au lieu de
  0,5 (écart à la limite de l'intervalle). Avec η petit, cela indiquerait une
  efficacité du chemin du mode 1 (entrée physique 2) ≈ 13 % plus élevée que celle
  du mode 0. À surveiller : l'analyse HOM suppose des transmissions égales ; un
  écart de cet ordre biaise peu le rapport r mais doit être reporté comme limite.
* Champs fournisseur conservés sans interprétation : `physical_perf = 0,00197`,
  `logical_perf = 1`, `computed_circuit` (circuit compilé sur la puce).

Conclusion : la préparation, le routage et la chaîne de mesure sont validés
pour ce circuit ; les contrôles permettent de poursuivre avec HOM.

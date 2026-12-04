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
| 2 | hom | `0d210db0…9243` | `fe236d0` | **SJob105078** | soumis 14:29:39, relayé 14:42:17, exécuté 14:42:18–14:48:58 UTC ; **capturé** |
| 3 | pair_mixing | `628aa630…3e4d` | `fe236d0` | **SJob105083** | specs vérifiées 15:01:53 UTC puis soumis ; **capturé** |

Registre : **3 acquisitions, 3 000 shots réservés sur 3 000 — budget du pilote épuisé.**
Enregistrements : [02-hom-SJob105078.json](../qpu/tgcc/acquisitions/02-hom-SJob105078.json),
[03-pair_mixing-SJob105083.json](../qpu/tgcc/acquisitions/03-pair_mixing-SJob105083.json),
analyse croisée [pilot-analysis-2026-11-30.json](../qpu/tgcc/acquisitions/pilot-analysis-2026-11-30.json).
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

### Résultats 2 et 3 — HOM (SJob105078) et pair_mixing (SJob105083)

Transmittance déclarée à la soumission : identité 2,82 %, HOM 2,25 %,
pair_mixing 2,45 % (une calibration a eu lieu entre identité et HOM).

| Motif (modes 0123) | identité | HOM | pair_mixing |
| --- | --- | --- | --- |
| `1000` | 463 | 466 | 224 |
| `0100` | 523 | 531 | 281 |
| `0010` | 0 | 2 | 243 |
| `0001` | 0 | 0 | 237 |
| `1100` | 14 | **1** | 5 |
| `0110` | 0 | 0 | 6 |
| `1001` | 0 | 0 | 3 |
| `0011` | 0 | 0 | 1 |
| **coïncidences / 1000** | **14** | **1** | **15** |

**Interférence HOM.** Test binomial conditionnel exact (coïncidences
poissoniennes ; sachant le total, C_hom suit une binomiale) contre l'hypothèse
de photons distinguables (r = ½), intervalle de Clopper-Pearson 95 % sur
r = c_hom / c_ref, V = 1 − 2r :

| Référence | p (unilatéral) | V estimée [IC 95 %] |
| --- | --- | --- |
| identité + pair_mixing | **0,011** | 0,86 [0,17 ; 0,997] |
| idem, corrigée par η déclarée (sensibilité) | 0,023 | 0,84 [0,02 ; 0,996] |
| pair_mixing seule | 0,014 | 0,87 [0,13 ; 0,997] |
| identité seule | 0,019 | 0,86 [0,06 ; 0,997] |
| identité seule, corrigée par η déclarée | 0,046 | 0,82 [−0,18 ; 0,996] |

Lecture : le creux de coïncidences est **significatif à environ 1–5 %** selon la
référence et la correction ; l'estimation centrale (0,82–0,87) est compatible
avec le HOM déclaré par le fournisseur (≈ 90 %), mais **la visibilité est
très peu contrainte** (une seule coïncidence HOM). Les bornes Wilson/Bonferroni
de la première passe (`lucy-pilot-analysis-01`) étaient trop conservatrices
pour conclure ; elles restent conservées.

**pair_mixing.** 15/15 coïncidences sur les quatre motifs idéaux, répartition
5/6/3/1 (idéal ¼ chacun ; compatible, χ² ≈ 3,9 pour 3 ddl). Rapport de
coïncidences pair_mixing/identité 1,07 [0,34 ; 3,39] : compatible avec 1, comme
attendu (pas d'interférence à deux photons utile dans ce circuit). Clics simples
répartis sur les 4 modes (0,227 / 0,285 / 0,247 / 0,241 ; idéal ¼).

**Asymétrie de détection récurrente.** Le mode logique 1 reçoit plus de clics
simples que le mode 0 dans les trois circuits (identité 0,530/0,470, HOM
0,532/0,466, pair_mixing 0,285/0,227). Comme elle ne dépend pas de la lame
séparatrice, elle suggère une efficacité de sortie (chemin ou détecteur) plus
élevée sur le mode 1. Elle biaise peu les rapports de coïncidences mais fait
partie des limites.

**Anomalies conservées.** 2 clics en mode 2 pour HOM (0,2 %, idéalement nul) :
dark counts ou faible diaphonie, non corrigés.

### Conclusion du pilote

* Chaîne complète validée sur le matériel : soumission QLMaaS, routage
  `|1,0,1,0>` + PERM, détection seuil, récupération et analyse séparée.
* Contrôle identité conforme ; pair_mixing conforme ; **signal d'interférence
  HOM significatif** mais visibilité imprécise.
* Ce pilote ne teste **aucun avantage d'optimisation** et ne fournit ni
  rendement physique par tentative, ni TV non conditionnelle (shots = détections
  non vides, `physical_attempts=null`).
* Limites : faible statistique (14, 1, 15 coïncidences) ; calibrations entre
  jobs (η déclarée 2,25–2,82 %) ; transmissions inégales entre modes ;
  recycling demandé désactivé mais non confirmé ; filtre `final_mode_number` ;
  g2 (≈ 2 %) et dark counts négligés ; valeurs fournisseur non indépendantes.
* Suite possible (nouvelle autorisation nécessaire) : HOM avec ~10⁴ shots pour
  contraindre V à quelques %, identité et HOM entrelacés dans la même fenêtre
  de calibration, et estimation des efficacités par mode.


## Mini-test identité + HOM dans une acquisition

Le script [lucy_multiplex_mini.py](../qpu/tgcc/lucy_multiplex_mini.py)
prépare un circuit de 8 modes avec quatre photons injectés sur les entrées
0, 2, 5 et 7. Le bloc identité occupe les modes 0 et 2, le bloc HOM les
modes 5 et 7. Le calcul SLOS local vérifie les deux motifs de clics idéaux.

Dans le conteneur `ccc-quantum`, depuis la racine du dépôt :

```sh
export PYTHONPATH="$PWD/src"
python3 qpu/tgcc/lucy_multiplex_mini.py
python3 qpu/tgcc/lucy_multiplex_mini.py --execute-qpu --authorized-project qss
```

La première commande est hors ligne. La seconde est réservée au compte TGCC
rattaché à `qss`, avec un seul job, au plus 1 000 tirs fournisseur et un coût
de 0 € d'après l'opérateur. Le projet est consigné par déclaration opérateur :
l'interface QLMaaS utilisée hérite du compte et n'expose pas de champ
d'imputation observé sur le pilote. Les capacités et le statut sont relus
avant soumission. Le dossier exclusif
`results/qpu/lucy-multiplex-mini-20261203-repeat-01/` conserve la requête, le
résultat natif et la réponse décodée du nouvel essai autorisé le 3 décembre.
Le premier dossier reste celui de SJob105479, annulé côté Bellatrix.
En cas d'interruption après création du dossier,
rechercher le job existant dans QLMaaS.

Le test vérifie l'acceptation d'un seul circuit sur la QPU et la présence de
clics dans chacun des deux blocs. Les sorties sont lues en détection seuil.
Une visibilité HOM et une stabilité de calibration demandent des mesures
supplémentaires. Le filtre fournisseur sur les modes omis est reconnu et le
nombre de tentatives physiques reste inconnu.

### Résultat du mini-test multiplexé — SJob105597 (4 décembre 2026)

Répétition de SJob105479, autorisée explicitement par Laurent le 4/12 (projet
`qss`, un job, au plus 1 000 événements, 0 €). Code déployé : tampon
`tgcc-sync` `603e476` ; le `git_commit` `fe236d0` des fichiers de capture vient
du `.git` périmé de la copie TGCC et ne vaut pas preuve. Enregistrement :
[05-multiplex-mini-repeat-SJob105597.json](../qpu/tgcc/acquisitions/05-multiplex-mini-repeat-SJob105597.json).

Plateforme `running`, file vide ; valeurs déclarées : transmittance 3,09 %,
HOM 91,0 %, g2 1,89 %. Durée d'exécution déclarée : 6 s.

| Motif (modes 0…7) | Événements | Lecture |
| --- | --- | --- |
| `10000000` / `00100000` | 193 / 271 | simples, bloc identity |
| `00000100` / `00000001` | 257 / 239 | simples, bloc HOM |
| `10100000` | 8 | coïncidence identity |
| `00000101` | 1 | coïncidence HOM |
| `00100100`, `00100001`, `10000001`, `10000100` | 6, 16, 2, 7 | coïncidences entre blocs (31) |
| ≥ 3 clics, ou clic sur les modes 1, 3, 4, 6 | 0 | — |

* **Le multiplexage est accepté** : un job de 8 modes / 4 photons avec deux
  blocs indépendants s'exécute et renvoie des comptes cohérents (réponse
  empirique à la question 5 posée au support).
* **Référence interne** : les coïncidences entre blocs viennent de photons
  indépendants. En prenant leur taux proportionnel au produit des clics
  simples, elles prédisent 7,0 coïncidences identity (observé : 8) et 4,1
  coïncidences HOM pour des photons discernables.
* **Creux HOM non significatif** : 1 observée contre 4,1 attendues, test
  binomial conditionnel unilatéral p = 0,086 ; V = 0,76, IC 95 %
  [−0,39 ; 0,99]. Hypothèses : efficacités constantes dans le job, survies
  d'entrée égales dans le bloc HOM, g2 et clics parasites négligés.
* **Asymétrie de détection** : mode 2 / mode 0 = 1,40 (contre ≈ 1,13 au
  pilote). Les efficacités par mode changent entre fenêtres de calibration :
  une campagne multiplexée doit calibrer chaque bloc sur ses propres modes.
* Le premier essai SJob105479 reste annulé côté fournisseur (« Cancel
  requested from web interface »), cause inconnue.

# Campagne P40 multiplexée — relecture guidée du chemin d'exécution

4 décembre 2026 (soir). Relecture faite par l'assistant, à valider par Laurent avant
tout tir (décision 3 du point de reprise du 4/12). Module :
`src/photonic_balanced_partitioning/hardware/lucy_p40_multiplex.py`. Point de
comparaison : `lucy_p40.py` (plan simple), déjà relu.

Rien n'a été soumis et personne ne s'est connecté au TGCC pendant cette
relecture. Les chiffres viennent de simulations locales (`local_synthetic`) et
des 1 000 événements de `SJob105597`.

## 1. Ce qui a été corrigé pendant la relecture

| # | Défaut | Conséquence | Correction | Test |
| --- | --- | --- | --- | --- |
| 1 | `checkpoint` : la diaphonie d'un bloc de calibration était divisée par **tous** les événements du job, au lieu des seuls événements où ce bloc clique | Avec 3 blocs, le seuil de 1 % valait en pratique environ 3 % | Normalisation par les événements du bloc, comme dans le plan simple | `test_checkpoint_crosstalk_is_relative_to_the_block_events` |
| 2 | La transmittance déclarée n'était contrôlée qu'**après** le job, par `checkpoint` | Un job lancé sous 2 % consommait ses 5 000 tirs avant l'arrêt | `check_live` refuse **avant** `submit` une transmittance déclarée sous 2 % (même seuil que `checkpoint`). Une valeur absente ne bloque pas, mais elle est enregistrée | paramètre `transmittance` de `test_live_checks_block_before_any_ledger_claim`, `test_missing_transmittance_does_not_block` |
| 3 | Un échec entre la réservation du plan et `submit` (par exemple le relevé des jobs du compte) était étiqueté `querying_live_specs` | `interruption.json` laissait croire que rien n'était réservé | Nouvelle étape `claimed_submit_not_called` ; `interruption.json` indique `submit_called` et une consigne propre à ce cas | `test_failure_after_claim_is_labelled_submit_not_called` |
| 4 | L'analyse multiplexée ne savait pas faire l'analyse de sensibilité g2 (`batch_laws` ignorait le photon parasite) | Décision 4 impossible à appliquer au plan multiplexé | `noise` propagé dans `batch_laws`, `fit`, le bootstrap, `x_uniformity` et `analyze`. Options `--g2-sensitivity` et `--noise-epsilon`, aussi dans le plan simple | `test_batch_laws_match_click_law` (avec bruit, à 1e-14), `test_fit_with_noise_photon_matches_reference_likelihood`, `test_noise_setting_rules`, `test_g2_sensitivity_analysis_records_its_setting` |
| 5 | Le modèle d'autorisation était réglé sur 8 000 tirs (job M0 du niveau `multiplex3`) | Plafond plus large que le job 1 de `frugal9` (5 000 tirs) | Plafonds du modèle ramenés à 5 000 tirs et 1 job | `test_authorization_example_is_inert_and_complete` |

Suite complète : 617 tests passent ; ruff ne signale rien sur les fichiers
modifiés.

Les corrections 2 et 3 n'ont pas été reportées dans le plan simple, que tu as
déjà relu (voir §5).

## 2. `execute` : ordre des opérations

Ordre dans le code, avec ce qui reste sur disque si le processus s'arrête à
chaque étape :

| Étape | Opération | Si ça s'arrête ici |
| --- | --- | --- |
| 1 | Lecture du plan ; autorisation liée au SHA du manifeste ; plan présent dans le manifeste ; position dans le préfixe autorisé | Rien n'est écrit |
| 2 | `ledger_check` : plan absent du registre, prochain dans l'ordre, plafonds de jobs et de tirs | Rien n'est écrit |
| 3 | `submission-claim.json` absent ; dossier de sortie créé ; `request.json` écrit | Dossier de sortie sans contact distant : on peut relancer avec un **nouveau** dossier de sortie |
| 4 | Délai borné (`wall_seconds`, 3 600 s, SIGALRM) ; construction du job ; `request.job` | Idem |
| 5 | Lecture des specs en direct ; `live-specs.json` ; `check_live` | `interruption.json` (étape `querying_live_specs`) ; rien n'est réservé ; on peut relancer |
| 6 | `ledger_check` à nouveau ; écriture **exclusive** de `submission-claim.json` | Plan réservé, `submit` non appelé (étape `claimed_submit_not_called`) |
| 7 | Entrée du registre (écriture exclusive `entry-NN.json`) ; relevé des jobs du compte (`jobs-before-submit.json`) | Idem ; le job compte dans le registre |
| 8 | `submit` : **la seule soumission du module** | `interruption.json` (étape `submission_may_have_occurred`) et `jobs-after-interruption.json`, qui liste les jobs apparus depuis l'étape 7 |
| 9 | `job-identifiers.json` ; attente de `join` | Idem (étape `waiting_for_existing_job`) : récupérer avec `fetch <job_id>` |
| 10 | Conservation : `.res` natif, métadonnées, `perceval-result.json`, `threshold-counts.json`, `receipt.json` (empreintes) | Les fichiers déjà écrits restent (écriture exclusive, jamais d'écrasement) |

Propriétés vérifiées :

* toutes les écritures passent par `open("x")` : deux lancements simultanés du
  même plan ne peuvent pas créer deux entrées ni deux réservations, le second
  échoue ;
* la réservation précède `submit`, donc une soumission interrompue compte
  toujours dans les plafonds : on peut perdre des tirs, jamais en ajouter ;
* aucune relance automatique ; une réservation existante bloque le plan.

**À trancher (D1) :** si l'arrêt a lieu à l'étape 6 ou 7 (`submit_called:
false`), le plan reste réservé. La libération serait une opération manuelle :
vérifier dans `jobs-after-…` ou avec `qlmaas` qu'aucun job n'est apparu, puis
archiver la réservation et l'entrée du registre. Je propose de **ne pas** coder
de commande de libération : le cas est rare et il vaut mieux qu'il passe par
nous deux.

## 3. `check_live` : contrôles avant `submit`

| Contrôle | Valeur | Observé le 4/12 (`SJob105597`) | Commentaire |
| --- | --- | --- | --- |
| Type de fournisseur | `qpu` ou `physical` | `PHYSICAL` | |
| Nom du fournisseur | égal à `expected_provider_name` de l'autorisation | `qpu:bellatrix` | |
| Statut | `available` ou `running` ; absent : accepté | `running` | **D2** : refuser aussi un statut absent ? Le plan simple l'accepte ; je propose de garder le même comportement |
| Détecteur | `threshold` | `threshold` | |
| Entrées connectées | contiennent 0, 2, 5, 7, 8, 10 | 0, 2, 5, 7, 8, 10, 13, 15, 16, 18, 20, 23 | |
| Commande | `sample_count` proposé (si la liste existe) | oui | |
| Contraintes | admettent 12 modes et 6 photons | mini-test : 8 modes, 4 photons acceptés ; 12 modes / 6 photons jamais essayés | Le job 1 est le premier essai à 6 photons |
| Transmittance déclarée | ≥ 2 % ; absente : acceptée | 3,09 % | **Nouveau.** **D3** : refuser une transmittance absente ? Je propose non (une clé renommée par le fournisseur bloquerait tout), la valeur est de toute façon enregistrée |

## 4. `checkpoint` : seuils à figer avant les tirs

`checkpoint` ne regarde jamais q (pas d'arrêt optionnel sur le résultat).
Verdict GO, CHECK (décision humaine) ou STOP.

Marges mesurées : plan `frugal9` simulé 3 fois (graines 1 à 3), x = 0,88, à
η = 3,09 % (valeur du 4/12) puis à η = 2 % (le plancher). Diaphonie mesurée sur
`SJob105597`.

| Seuil | Valeur | Simulé à 3,09 % | Simulé à 2 % | Réel (`SJob105597`) | Marge |
| --- | --- | --- | --- | --- | --- |
| Transmittance déclarée | ≥ 2 % → sinon STOP | — | — | 3,09 % | désormais aussi contrôlée avant `submit` |
| Part des événements où chaque bloc clique | ≥ 10 % → sinon STOP | 0,31 à 0,38 | 0,32 à 0,38 | — | facteur 3 ; un bloc éteint tombe vers 0 |
| Diaphonie des blocs de calibration (modes 2/3), par événement du bloc | ≤ 1 % → sinon STOP | ~0 (clics parasites seuls) | ~0 | **0** sur ~500 événements par bloc (modes 1, 3, 4, 6) | borne supérieure à 95 % ≈ 0,6 % |
| Part minimale des clics simples par mode P40 | ≥ 5 % → sinon STOP | 0,205 à 0,216 | 0,212 à 0,219 | — | facteur 4 |
| Creux HOM de chaque bloc HOM, contre la référence entre blocs | p ≤ 0,05 → sinon CHECK | p max 1e-3 à 5e-3 sur 11 blocs HOM | p max 0,07 à 0,09 : **CHECK** probable | p = 0,086 (1 000 événements) | suffisant à 3 % ; sous 2,5 % il faut s'attendre à des CHECK |

Remarques :

* **Référence du creux HOM.** La référence (½ · s₀ · s₁ contre les produits de
  clics simples entre blocs) surestime de (η_a + η_b)² / (4 η_a η_b) le taux
  attendu pour des photons discernables quand les deux entrées n'ont pas la même
  efficacité. Au rapport 1,40 mesuré le 4/12, l'écart est de 2,9 %. Il favorise
  légèrement GO, sur un contrôle qui ne déclenche de toute façon que CHECK.
  Aucune correction proposée.
* Le plan simple contient aussi un contrôle `coincidence_ratio_to_declared`
  (coïncidences d'identity contre la transmittance déclarée). Le plan `frugal9`
  n'a pas de bloc identity : ce contrôle n'a pas d'équivalent direct. Les
  coïncidences entre blocs fixent les efficacités absolues dans l'ajustement.

**À trancher (D4) :** figer ces seuils tels quels. Je le recommande : marges
d'un facteur 3 ou plus sur les contrôles qui arrêtent la campagne, et des CHECK
seulement près du plancher de transmittance.

## 5. Écarts avec le plan simple

| Point | Plan simple | Multiplexé (après relecture) |
| --- | --- | --- |
| Transmittance avant `submit` | non (seulement `checkpoint`) | oui (≥ 2 %) |
| Étape `claimed_submit_not_called` | non | oui |
| Sensibilité g2 en ligne de commande | oui (ajoutée le 4/12) | oui |

**À trancher (D5) :** reporter les corrections 2 et 3 dans le plan simple. Elles
sont plus strictes, mais elles touchent `lucy_threshold.check_live`, que le
pilote partage. Je propose de ne le faire que si le plan simple est choisi.

## 6. Commandes en lecture seule, une fois les décisions prises

Au TGCC (Laurent), après la préparation du point de reprise du 4/12
(`C=results/qpu/lucy-p40-mux-campaign-01`). Aucune ne soumet :

```sh
M=photonic_balanced_partitioning.hardware.lucy_p40_multiplex
C=results/qpu/lucy-p40-mux-campaign-01
python3 -m $M check-authorization --manifest $C/plan/manifest.json \
    --authorization tgcc-local/lucy-p40-mux-authorization.json
python3 -m $M live-check --authorization tgcc-local/lucy-p40-mux-authorization.json \
    --output $C/live-check-01
python3 -m $M next --manifest $C/plan/manifest.json --ledger $C/ledger
```

La commande `run` du job 1 ne sera écrite qu'avec l'autorisation chiffrée
(projet, 5 000 tirs, coût).

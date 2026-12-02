# Campagne P40 — prêt pour le retour de la machine

Version du 1er décembre 2026, branche `laurent/lucy-qpu-pilot`. Complète
[LUCY_P40_CAMPAIGN.md](LUCY_P40_CAMPAIGN.md), qui reste la référence sur le
protocole et l'analyse.

Règles :
* **Laurent lance toutes les commandes TGCC.** Claude ne se connecte jamais au
  TGCC : il prépare les commandes et relit ce qui revient.
* TGCC ne facture plus, mais on ne consomme que le nécessaire : autorisation
  par étapes et arrêt technique dès qu'un contrôle échoue (§4).

## 1. Ce qui est prêt (hors ligne)

| Élément | État |
| --- | --- |
| Plans, analyse, budget | dossier P40 du 01/12 ([LUCY_P40_CAMPAIGN.md](LUCY_P40_CAMPAIGN.md)) |
| Ajustement de calibration | corrigé le 01/12 : il ne dépend plus du point de départ (avant : jusqu'à ~0,3 σ d'écart en x) |
| g2, temps mort, filtre fournisseur | chiffrés : [LUCY_P40_SYSTEMATICS.md](LUCY_P40_SYSTEMATICS.md) |
| Contrôle entre jobs | `lucy_p40 checkpoint` (GO / CHECK / STOP, critères techniques seulement) |
| Autorisation par étapes | une autorisation peut ne couvrir que le bloc 1 |
| Préparation dans `ccc-quantum` | `qpu/tgcc/p40_prepare.sh` (plan, preflight, registre ; aucune soumission ; exige le tampon `tgcc-sync`) |
| Question au support | [LUCY_TGCC_SUPPORT_QUESTION.md](LUCY_TGCC_SUPPORT_QUESTION.md) |

## 2. Dès maintenant (machine en panne)

Synchronisation : `tgcc-sync` (`~/portable/bin/tgcc-sync.md`). Le local fait
foi pour le code ; on ne pousse que du commité ; chaque `push --do` laisse au
TGCC un tampon `.tgcc-sync-stamp` (commit, date, poste) ; du TGCC on ne
rapporte que les fichiers nouveaux de `results/` et `qpu/tgcc/`
(`.tgcc-results`) ; ce qu'on crée à la main au TGCC va dans `tgcc-local/`
(exclu, ignoré par git). Git n'est pas utilisé au TGCC : le `.git` resté dans
la copie (HEAD `fe236d0`) est ignoré, et la provenance des sorties P40 prend le
commit du tampon (`lucy_p40.metadata`).

### Étape 1 — pousser le code (poste)

```sh
cd ~/scratch/photonic-balanced-partitioning
git status --short          # doit être vide (push refusé sinon)
tgcc-sync push              # à blanc : vérifier la liste
tgcc-sync push --do
tgcc-sync                   # TGCC code = <dernier commit>
```

### Étape 2 — préparation dans le conteneur (TGCC, aucune soumission)

```sh
cd ~/photonic-balanced-partitioning
pcocc-rs run ccc-quantum
sh qpu/tgcc/p40_prepare.sh                  # niveau recommended par défaut
# attendu en fin de sortie : "<sha256>  results/qpu/lucy-p40-campaign-01/plan/manifest.json"
#                            "OK: plan, offline preflight (PASS) and ledger ..."
```

Le script refuse de tourner sans tampon, ou si le tampon signale des fichiers
non commités. Il refuse aussi un dossier existant. Il enregistre dans
`environment.txt` les versions, le tampon et les empreintes des modules.

### Étape 3 — rapatrier pour relecture (poste)

```sh
tgcc-sync pull              # à blanc : results/qpu/lucy-p40-campaign-01/... en « résultat nouveau »
tgcc-sync pull --do
```

Claude vérifie alors en local :
* le manifeste et chaque plan (`read_manifest` recalcule les empreintes et
  compare chaque conception aux circuits scellés) ;
* le preflight (`PASS`, `submit_called: false`, erreur d'unitaire installée) ;
* que le tampon et les empreintes de modules de `environment.txt` sont ceux
  du commit poussé.

### Étape 4 — question au support

Envoyer [LUCY_TGCC_SUPPORT_QUESTION.md](LUCY_TGCC_SUPPORT_QUESTION.md). Si la
réponse sur le multiplexage est positive, Claude adapte le plan **avant** la
campagne. Le plan scellé change alors, et il faut reprendre l'étape 2.

## 3. Au retour de la machine

### Étape 5 — sonde et contrôle en direct (lecture, aucune soumission)

```sh
pcocc-rs run ccc-quantum
export PYTHONPATH="$PWD/src" OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
python3 qpu/tgcc/lucy_probe.py --output results/qpu/lucy-probe-$(date -u +%Y%m%dT%H%M%SZ) \
  --allow-remote-query
```

Envoyer la sortie à Claude. Après réparation, il vérifie que le fournisseur,
les entrées connectées (0 et 2 au minimum), le détecteur seuil et les
contraintes de 4 modes et 2 photons sont inchangés, et relève la transmittance
déclarée. **Si elle est inférieure à 2 %, on ne lance pas** (budget × 2,82/η).

### Étape 6 — autorisation du bloc 1 seulement

Au TGCC, créer `tgcc-local/lucy-p40-campaign.json` (exclu des synchros,
ignoré par git) à partir de `qpu/configs/lucy_p40_authorization.example.json` :

```sh
mkdir -p tgcc-local
cp qpu/configs/lucy_p40_authorization.example.json tgcc-local/lucy-p40-campaign.json
```

Champs à remplir :

* `manifest_sha256` : celle de l'étape 2 ;
* `campaign_ledger` : `results/qpu/lucy-p40-campaign-01/ledger` ;
* `max_total_shots` : **28000**, `max_jobs` : **10**, `max_shots_each` : 5000
  (bloc 1 seulement) ;
* `cost_estimate` : par exemple « 0 : TGCC ne facture plus (consigne du
  01/12/2026) ; consommation limitée au bloc 1 » ;
* les huit confirmations, après relecture.

```sh
C=results/qpu/lucy-p40-campaign-01
M=photonic_balanced_partitioning.hardware.lucy_p40
python3 -m $M check-authorization --manifest $C/plan/manifest.json \
  --authorization tgcc-local/lucy-p40-campaign.json
# attendu : "authorized_prefix": {"through_position": 10, "ends_on_block_boundary": true, ...}
```

### Étape 7 — exécution, un job à la fois, avec point de contrôle

```sh
python3 -m $M next --manifest $C/plan/manifest.json --ledger $C/ledger
S=01-B1-identity                                # le slot donné par next
python3 -m $M run --execute-qpu --plan $C/plan/plans/$S/plan.json \
  --manifest $C/plan/manifest.json --authorization tgcc-local/lucy-p40-campaign.json \
  --output $C/captures/$S
python3 -m $M checkpoint --manifest $C/plan/manifest.json \
  $(for d in $C/captures/*/; do [ -f $d/threshold-counts.json ] && echo --capture $d; done)
```

* `GO` : job suivant.
* `CHECK` : s'arrêter et envoyer la sortie à Claude (coïncidences loin de la
  transmittance déclarée, creux HOM pas encore significatif). On peut
  reprendre ensuite, car le registre garde la position.
* `STOP` : ne pas continuer (transmittance déclarée < 2 %, diaphonie sur les
  modes 2 et 3 des calibrations, routage identity cassé, un mode P40 sans clics
  simples). Envoyer à Claude.
* Une calibration en cours bloque `run` avant toute réservation : attendre.
* Si `run` est interrompu après `SUBMITTED job identifiers` : **ne pas
  relancer**, utiliser `status` et `fetch` (§7.2 du dossier P40).

`checkpoint` ne regarde jamais la fraction q des circuits P40. Les arrêts ne
dépendent donc pas du résultat testé, et le test pré-enregistré reste valide.

### Étape 8 — décision sur le bloc 2

Après le bloc 1, Claude lance `analyze` sur les captures rapatriées. Règle
fixée **avant** la campagne :

* on continue avec le bloc 2 (nouvelle autorisation : 56000 tirs, 20 jobs)
  sauf raison technique : point de contrôle STOP, transmittance < 2 %, dérive
  entre jobs répétés incompatible (test d'homogénéité p < 0,01 sur la
  fraction de coïncidences d'identity ou de HOM) ;
* on ne s'arrête **pas** parce que le résultat sur q paraît déjà clair ou
  mauvais : le dimensionnement (5σ sur r = 1/5) suppose les deux blocs ;
* en cas d'arrêt après le bloc 1, l'analyse porte sur le bloc 1 et le
  rapport le dit (objectifs du niveau minimal environ).

## 4. Ce qui reste ouvert

* Réponse du support (recalibration, multiplexage, recyclage).
* Le chiffrage du g2 suppose le photon parasite totalement discernable
  (hypothèse usuelle) : voir [LUCY_P40_SYSTEMATICS.md](LUCY_P40_SYSTEMATICS.md).

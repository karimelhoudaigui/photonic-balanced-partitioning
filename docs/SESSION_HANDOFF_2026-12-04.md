# Point de reprise — 4 décembre 2026 (Lucy / photonique)

Branche `laurent/lucy-qpu-pilot`, poussée sur GitHub au commit `2c6d996`, plus
ce point de reprise. Laurent a fait `tgcc-sync push` le 4/12. À vérifier en
début de session : `tgcc-sync` doit afficher `TGCC code = 2c6d996` ou plus
récent. Ne pas fusionner dans `main` sans l'accord de Laurent. Le point du
1er décembre ([SESSION_HANDOFF_2026-12-01.md](SESSION_HANDOFF_2026-12-01.md))
reste valable pour l'historique.

## Règles de travail (rappel)

* **Laurent lance toutes les commandes au TGCC.** L'assistant ne s'y connecte
  jamais : il écrit les commandes et relit ce qui revient.
* Aucune soumission QPU sans autorisation explicite pour un run précis
  (projet, nombre de tirs, coût). TGCC ne facture plus, mais on ne consomme que
  le nécessaire.
* Demander avant tout calcul local long, ou qui occupe tous les cœurs (le
  poste est un i5 à 4 cœurs).
* Synchronisation par `tgcc-sync` (`~/portable/bin/tgcc-sync.md`) :
  * on ne pousse que du commité, et un tampon `.tgcc-sync-stamp` donne le
    commit déployé ;
  * on ne rapporte que les fichiers nouveaux de `results/` et `qpu/tgcc/` ;
  * ce qui est créé à la main au TGCC va dans `tgcc-local/` ;
  * le `.git` de la copie TGCC est figé à `fe236d0` : son `git_commit` ne fait
    pas foi, seul le tampon compte (`lucy_p40.metadata` le lit).

## Ce qui s'est passé depuis le 1er décembre

| Date | Fait | Référence |
| --- | --- | --- |
| 1–2/12 | Modèle g2 (photon parasite), ajustement de calibration corrigé (il pouvait s'arrêter à 0,3 σ de l'optimum), systématiques chiffrées, `checkpoint` entre jobs, autorisation par étapes, provenance par le tampon, runbook | [LUCY_P40_SYSTEMATICS.md](LUCY_P40_SYSTEMATICS.md), [LUCY_P40_READINESS.md](LUCY_P40_READINESS.md) |
| 1/12 | Manuscrit : la section 6 rapporte le pilote du 30/11 (chiffres générés depuis les enregistrements) ; résumé, introduction et discussion corrigés. **`main.pdf` n'est pas recompilé.** | `paper/`, `scripts/build_pilot_table.py` |
| 1/12 | Question au support sur la recalibration, envoyée par Laurent : pas de réponse au 4/12 | [LUCY_TGCC_SUPPORT_QUESTION.md](LUCY_TGCC_SUPPORT_QUESTION.md) |
| 3/12 | (autre session) Doc sur le simulateur Qaptiva ; mini-test multiplexé `SJob105479` (8 modes, 4 photons) **annulé côté fournisseur** (« Cancel requested from web interface »), cause inconnue | [QAPTIVA_EMULATORS.md](QAPTIVA_EMULATORS.md), `qpu/tgcc/acquisitions/04-…` |
| 4/12 | Répétition `SJob105597`, autorisée par Laurent : **1 000 événements, multiplexage accepté**. Coïncidences identity 8 pour 7,0 attendues d'après la référence entre blocs ; creux HOM non significatif (p = 0,086) | `qpu/tgcc/acquisitions/05-…`, [LUCY_TGCC_THRESHOLD.md](LUCY_TGCC_THRESHOLD.md) |
| 4/12 | Modèle multiplexé validé sur `SJob105597`, étude, calcul de Fisher, code complet de la campagne multiplexée (hors ligne et exécution), répartition optimisée des tirs | [LUCY_P40_MULTIPLEX_STUDY.md](LUCY_P40_MULTIPLEX_STUDY.md) |
| 4/12 | Règle commune ajoutée avant tout tir : le χ² global ne retient que les circuits où l'on attend au moins 5 réussites et 5 échecs (r = 0 et r = 1/20 sont jugés par leur test binomial exact) | [LUCY_P40_CAMPAIGN.md](LUCY_P40_CAMPAIGN.md) §4 |

État de la machine au 4/12 (valeurs déclarées) : `qpu:bellatrix` en `running`,
file vide ; transmittance 3,09 %, HOM 91,0 %, g2 1,89 %, horloge 5 MHz.

## Deux campagnes P40 prêtes

| | Plan simple | Plan multiplexé `multiplex3_frugal9` |
| --- | --- | --- |
| Module | `hardware/lucy_p40.py` | `hardware/lucy_p40_multiplex.py` |
| Jobs × tirs | 20 jobs, 56 000 tirs | 9 jobs de 5 000 tirs, 45 000 tirs (−20 %) |
| Job | 4 modes, 2 photons | 12 modes, 6 photons, 3 blocs (entrées 0/2, 5/7, 8/10) |
| Calibration | identity + HOM entrelacés | HOM dans chaque job ; efficacités fixées par les coïncidences entre blocs |
| r = 1/3, r = 1/5 (séparation de x = 0, η = 2,82 %) | 10,0 σ, 5,4 σ | 5,9 σ, 5,3 σ |
| Écart minimal détectable sur q(1/5) | 0,090 | 0,090 |
| σ(x) de calibration | 0,042 | 0,029 |
| Préparation au TGCC | `sh qpu/tgcc/p40_prepare.sh` | `sh qpu/tgcc/p40_multiplex_prepare.sh results/qpu/lucy-p40-mux-campaign-01 multiplex3_frugal9` |
| État | relu, prêt | code testé (26 tests, faux transport) ; **chemin d'exécution à relire par Laurent** |

Les deux scripts de préparation exigent le tampon et ne soumettent rien. Les
deux campagnes refusent de tourner sous une transmittance déclarée de 2 %.

## Décisions et blocages (à Laurent)

1. **Support** : pas de réponse aux questions 1 à 7. Le message 2 (questions 8
   et 9 : cause de l'annulation de `SJob105479`, et limites admises pour le
   multiplexage) est un brouillon **non envoyé**.
2. **Choisir la campagne** : simple ou multiplexée. Le multiplexé est
   recommandé si le support ne s'y oppose pas.
3. **Relire le chemin d'exécution multiplexé** : relecture guidée faite le 4/12
   au soir ([LUCY_P40_MULTIPLEX_REVIEW.md](LUCY_P40_MULTIPLEX_REVIEW.md)),
   avec cinq corrections testées. Restent les décisions D1 à D5 (libération
   manuelle d'une réservation, statut ou transmittance absents, seuils de
   `checkpoint` à figer, report dans le plan simple).
4. **Pré-enregistrer** l'analyse de sensibilité g2 : texte proposé dans
   [LUCY_P40_CAMPAIGN.md](LUCY_P40_CAMPAIGN.md) §4 point 5, et code prêt
   (`analyze --g2-sensitivity`, deux plans). **À valider par Laurent.**
5. **Monte-Carlo de validation** (dispersion des z avec bootstrap, plan
   multiplexé) : jamais fait. Calcul long, environ 1 h 30 avec 3 processus :
   seulement avec l'accord de Laurent.
6. **`main.pdf`** : à recompiler avec Tectonic avant toute diffusion (pas de
   LaTeX sur le poste).
7. **Une seule convention pour les autorisations** : `tgcc-local/` (runbooks)
   ou `qpu/*.local.json` exclus des synchros (ajouté par l'autre session).

## Prochaine étape suggérée (multiplexé, si décidé)

Au TGCC, sans aucune soumission :

```sh
pcocc-rs run ccc-quantum
cd ~/photonic-balanced-partitioning
head -1 .tgcc-sync-stamp                     # 2c6d996… ou plus récent
sh qpu/tgcc/p40_multiplex_prepare.sh results/qpu/lucy-p40-mux-campaign-01 multiplex3_frugal9
```

Puis, sur le poste : `tgcc-sync pull --do`. L'assistant vérifie le plan, le
preflight et `environment.txt`.

Ensuite, une autorisation dans `tgcc-local/` à partir de
`qpu/configs/lucy_p40_multiplex_authorization.example.json`, pour le **seul
job 1** (HOM | HOM | HOM, 5 000 tirs) : il dit si x est le même pour toutes
les paires d'entrées. Puis `run`, `checkpoint` et décision.

Pour le plan simple, suivre [LUCY_P40_READINESS.md](LUCY_P40_READINESS.md).

## Points connus

* `qpu/tgcc/lucy_multiplex_mini.py` (mini-test du 3/12) n'a ni registre ni
  relevé des jobs : il est remplacé par `lucy_p40_multiplex` pour toute
  campagne.
* Les fichiers natifs de `SJob105479` et `SJob105597` sont au TGCC et sur le
  poste, dans `results/qpu/`, hors git ; ils sont hachés dans les
  enregistrements versionnés.
* La `.venv` locale est en Python 3.11, avec ruff installé :
  `.venv/bin/python -m pytest` (617 tests, environ 1 min 30), et
  `.venv/bin/ruff check <fichiers>`. Le dépôt contient des erreurs ruff
  antérieures : ne vérifier que les fichiers modifiés.
* Les résultats synthétiques et de planification portent `local_synthetic` ou
  « local planning calculation » : ce ne sont jamais des données QPU.

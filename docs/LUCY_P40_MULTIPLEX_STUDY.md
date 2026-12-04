# Campagne P40 multiplexée — étude hors ligne

Version du 4 décembre 2026, branche `laurent/lucy-qpu-pilot`. Calcul hors
ligne, quelques secondes sur un cœur. Rien n'a été soumis.

Sorties : `qpu/tgcc/p40-multiplex-study-2026-12-04/` ; script
`scripts/lucy_multiplex_study.py` ; modèle `p40_threshold.multiplex_law`.

Point de départ : le mini-test SJob105597 (4/12) montre que la plateforme
accepte un job de 8 modes et 4 photons fait de deux blocs indépendants
([05-multiplex-mini-repeat-SJob105597.json](../qpu/tgcc/acquisitions/05-multiplex-mini-repeat-SJob105597.json)).

## 1. Le modèle multiplexé reproduit le mini-test

Des blocs sur des modes disjoints, avec des entrées disjointes, n'interfèrent
pas. La loi d'un job est donc le produit (Kronecker) des lois non
conditionnées des blocs, vide compris, conditionné sur « au moins un clic dans
le job ».

Ajustement sur SJob105597 (4 efficacités par mode et x_HOM, aucun autre
paramètre) :

| Classe d'événements | Observé | Attendu |
| --- | --- | --- |
| clics simples, bloc identity (modes 0, 2) | 464 | 465,0 |
| clics simples, bloc HOM (modes 5, 7) | 496 | 495,6 |
| deux clics identity 0+2 | 8 | 7,0 |
| deux clics HOM 5+7 | 1 | 0,9 |
| deux clics entre blocs | 31 | 31,0 |
| autres (≥ 3 clics) | 0 | 0,5 |

Efficacités ajustées : d0 = 2,49 %, d2 = 3,57 %, d5 = 3,26 %, d7 = 3,10 %,
soit 3,1 % en moyenne. La transmittance déclarée était de 3,09 %.
x_HOM = 0,77, IC 95 % [0,00 ; 0,98] : non contraint, comme attendu avec une
seule coïncidence HOM.

**Point nouveau** : les coïncidences entre blocs viennent de photons
indépendants. Elles mesurent donc les efficacités **absolues** par mode, au
lieu de se fier à la transmittance déclarée par le fournisseur. Ici, elles
concordent avec la valeur déclarée.

## 2. Le multiplexage ne réduit pas le budget de tirs

Le fournisseur compte des événements non vides. Avec B blocs de 2 photons,
ces événements sont environ B fois plus fréquents, alors que chaque bloc garde
le même taux de coïncidences internes par impulsion. Calcul à η = 3,09 %, avec
identity dans chaque bloc :

| Blocs B | Photons | Événements par impulsion (× B = 1) | 2 clics dans un bloc donné, par événement | Somme sur les blocs | 2 clics entre blocs | ≥ 3 clics |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | 2 | 1,00 | 1,57 % | 1,57 % | 0 | 0 |
| 2 | 4 | 1,94 | 0,81 % | 1,62 % | 3,0 % | 0,10 % |
| 3 | 6 | 2,82 | 0,56 % | 1,67 % | 5,9 % | 0,32 % |
| 6 | 12 | 5,16 | 0,30 % | 1,83 % | 13,3 % | 1,7 % |

Lecture :

* Pour obtenir les mêmes coïncidences par circuit, il faut **à peu près le
  même nombre total de tirs** : 56 000 au niveau recommandé, avec un gain de
  l'ordre de 5 % pour B = 3.
* Le multiplexage n'est donc pas une économie de tirs. Ses gains sont
  ailleurs (§3).

## 3. Ce que le multiplexage apporte

1. **Moins de jobs, donc moins d'attente.** Le même budget tient en environ
   6 jobs de 9 000 à 10 000 tirs (B = 3), au lieu de 20. Les attentes en file
   observées sont de 9 à 29 min par job : on passe d'environ 4 à 10 h
   d'attente à environ 1 à 3 h.
2. **Calibration et mesure dans la même fenêtre.** Un bloc HOM et des blocs
   P40 dans le même job voient la même calibration du fournisseur. La dérive
   entre calibration et mesure, principale faiblesse du plan actuel,
   disparaît à l'intérieur d'un job.
3. **Efficacités absolues mesurées** par les coïncidences entre blocs (§1).
   Le circuit identity, qui servait surtout de référence de taux de
   coïncidences, devient redondant. Le calcul de Fisher le confirme (§5 bis) :
   environ 10 % des tirs passent aux circuits P40.

## 4. Ce qu'il exige

1. **Une calibration par bloc.** Chaque bloc a ses propres modes, donc ses
   propres efficacités. Au mini-test, le rapport mode 2 / mode 0 vaut 1,40,
   contre environ 1,13 au pilote. On ne peut pas transférer les efficacités
   d'un bloc à l'autre ; le modèle les ajuste par bloc, ce que permettent les
   clics simples et les coïncidences entre blocs.
2. **Le recouvrement x pour chaque paire d'entrées.** Le HOM du bloc B mesure
   x pour les entrées 5/7. Un circuit P40 placé dans le bloc A utilise les
   entrées 0/2, dont le x peut différer (canaux du démultiplexeur et lignes à
   retard différents). D'où un premier job « HOM | HOM | HOM » : il mesure x
   pour chaque paire dans une même fenêtre et teste s'il est commun.
   * Si x est commun, un bloc HOM par job suffit à le suivre dans chaque
     fenêtre.
   * Sinon, chaque circuit P40 doit être calibré par un HOM sur ses propres
     entrées, et le plan change.
3. **Un nouveau code de plan et d'analyse.** Il faut :
   * un routage par bloc (les entrées connectées sont aux positions relatives
     (0, 2) pour les blocs 0–3, 8–11 et 16–19, mais (1, 3) pour 4–7 et 12–15) ;
   * des plans scellés multiplexés ;
   * une vraisemblance globale (produit des blocs, conditionné).

   La base existe : `multiplex_law` et le modèle par bloc. C'est un travail de
   taille comparable à l'adaptateur P40 actuel.
4. **L'accord de la plateforme.** On ne sait pas encore si cet usage est admis
   ni dans quelles limites : nombre de photons, de modes, de tirs par job. Le
   premier essai (SJob105479) a été annulé côté fournisseur, pour une raison
   inconnue. Les questions 8 et 9 du message de relance
   ([LUCY_TGCC_SUPPORT_QUESTION.md](LUCY_TGCC_SUPPORT_QUESTION.md)) n'ont pas
   encore de réponse.

## 5. Plan candidat (à valider, non scellé)

Trois blocs sur 12 modes, 6 photons : A = modes 0–3 (entrées 0, 2),
B = 4–7 (entrées 5, 7), C = 8–11 (entrées 8, 10).

* **M0** : HOM | HOM | HOM, environ 9 000 tirs. Donne x par paire et les
  efficacités de chaque bloc.
* **M1 à M5** : chaque job contient un HOM et deux circuits P40, en rotation
  pour que chaque circuit P40 passe dans plusieurs blocs, ce qui moyenne les
  systématiques propres à un bloc. Environ 9 000 à 10 000 tirs par job.
* Répartition des tirs par circuit : la même que le niveau recommandé
  (r = 1/5 en priorité, puis r = 1/3, puis HOM), à réoptimiser par Fisher sur
  le modèle multiplexé.
* Critères pré-enregistrés, `checkpoint` entre jobs et autorisation par
  étapes : inchangés dans leur principe.

## 5 bis. Calcul de Fisher : plan multiplexé contre plan actuel (4/12)

Script `scripts/lucy_multiplex_fisher.py`, sorties
`qpu/tgcc/p40-multiplex-fisher-2026-12-04/`. Hypothèses du budget P40 :
x = 0,88, asymétrie mode 1 × 1,13 dans chaque bloc, clics parasites 10⁻⁵.
Même total de 56 000 tirs. Dérive non modélisée (comme dans le budget).

Pour la calibration, les événements où un bloc P40 a deux clics ou plus sont
écartés : aucune information à deux photons des P40 n'y entre. **Contrôle** :
avec un seul bloc, le script retrouve exactement le budget pré-enregistré
(σ(x) = 0,04176 et séparation de 5,388 σ pour r = 1/5).

Plans multiplexés comparés : 7 jobs de 8 000 tirs sur 3 blocs, avec un
premier job HOM | HOM | HOM, puis des rotations HOM / P40.

| η déclarée 2,82 % | Jobs | σ(x) calibration | Séparation r = 1/3 | Séparation r = 1/5 | Écart min. détectable r = 1/5 | C₂ r = 1/3 | C₂ r = 1/5 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| plan actuel (recommandé) | 20 | 0,042 | 10,0 σ | 5,4 σ | 0,090 | 84 | 226 |
| multiplexé, sans identity | 7 | 0,038 | 11,8 σ | 5,7 σ | 0,084 | 118 | 255 |
| multiplexé, avec 2 identity | 7 | 0,038 | 11,8 σ | 4,9 σ | 0,097 | 118 | 190 |
| multiplexé, x propre à chaque paire | 7 | 0,053 / 0,075 / 0,075 | 11,8 σ | 5,7 σ | 0,085 | 118 | 255 |

À η = 1,25 %, le classement est le même : 3,6 σ contre 3,7 σ pour r = 1/5,
et 6,6 σ contre 7,7 σ pour r = 1/3.

Lecture :

* **À tirs égaux, le plan multiplexé est au moins aussi précis**, un peu
  meilleur (+5 % sur r = 1/5, +18 % sur r = 1/3), avec **7 jobs au lieu
  de 20**. Le gain vient de la suppression d'identity et des environ 5 %
  d'efficacité par tir du §2. La répartition n'est pas optimisée.
* **Identity est bien redondant en multiplexé** : remplacer deux créneaux
  r = 1/5 par identity ne change pas σ(x) (0,038 dans les deux cas). Les
  coïncidences entre blocs fixent déjà les efficacités. On perd seulement des
  tirs P40.
* **Si x diffère d'une paire d'entrées à l'autre**, chaque x n'est connu qu'à
  0,05–0,08 près. La prédiction de q regroupée sur les blocs reste aussi
  bonne (σ_q de prédiction 0,008), mais une comparaison bloc par bloc devient
  peu précise. Le job HOM | HOM | HOM sert à trancher ce point en premier.
* Le principal avantage attendu, la calibration dans la même fenêtre que la
  mesure, **n'apparaît pas dans un calcul de Fisher sans dérive**. Il s'ajoute
  à ces chiffres.

## 6. Recommandation

* **Garder le plan non multiplexé prêt**
  ([LUCY_P40_READINESS.md](LUCY_P40_READINESS.md)) : il ne dépend d'aucune
  réponse du support.
* **Ne pas basculer avant la réponse aux questions 8 et 9.**
* Le calcul de Fisher (§5 bis) confirme l'intérêt du multiplexage : même
  précision ou un peu mieux, avec 7 jobs au lieu de 20, sans identity.
  **Étape suivante, si les réponses du support le permettent** : le code de
  plan et d'analyse multiplexés, puis une répartition optimisée des tirs.

## 7. Limites

* Le modèle suppose des blocs strictement indépendants : pas de diaphonie
  entre blocs sur la puce. Le mini-test n'en montre pas (aucun clic sur les
  modes non utilisés), mais avec seulement 1 000 événements.
* Il ne tient pas compte du g2. Les photons parasites augmentent avec le
  nombre de photons injectés, dans la même proportion.
* L'ajustement du mini-test repose sur 40 événements à deux clics ; il valide
  la structure du modèle, pas une précision.

## 8. Code multiplexé — partie hors ligne (4/12)

Module `src/photonic_balanced_partitioning/hardware/lucy_p40_multiplex.py`,
tests `tests/test_lucy_p40_multiplex.py` (9 tests, réseau interdit).

**Fait :**

* **Conception d'un job** (`design_job`) :
  * routage par bloc vers les modes logiques 0 et 1 : `[0, 2, 1, 3]` pour les
    entrées (0, 2), comme au pilote, et `[2, 0, 3, 1]` pour les entrées (1, 3) ;
  * vérifications à 10⁻¹⁰ : U_phys = U_log·P par bloc, compilation Perceval,
    unitaires P40 identiques à l'archive scellée, absence d'amplitude hors
    blocs, et loi SLOS du job complet (12 modes, 6 photons) égale au produit
    des lois des blocs.
* **Plans et manifeste scellés** (`plan`), niveau `multiplex3` : les 7 jobs du
  calcul de Fisher. `read_plan` recalcule la conception et refuse toute
  modification.
* **`preflight`** : construit chaque job hors ligne dans `ccc-quantum`, sans
  objet QPU ni soumission.
* **Analyse** (`analyze`) :
  * étape 1 sans information à deux photons des P40 ;
  * prédictions regroupées par circuit, z, test binomial exact, statistique G ;
  * x estimé sur les seuls P40 ;
  * test d'uniformité de x entre paires d'entrées (rapport de vraisemblance,
    commun contre un x par bloc) ;
  * bootstrap paramétrique.

  L'ajustement est vectorisé (environ 4 s). Il ne dépend pas du point de départ
  et donne la même vraisemblance que l'implémentation de référence.
* **`synthesize`** : captures étiquetées `local_synthetic`.

**Contrôle sur données synthétiques** (7 × 8 000 tirs, η = 3,09 %, x = 0,88,
efficacités différentes par bloc, dérive de 3 % par job) :
* x de calibration : 0,902 ;
* q prédit / vrai : 0,316 / 0,311 pour r = 1/5, et 0,778 / 0,763 pour r = 1/3 ;
* x sur les seuls P40 : 0,86 [0,74 ; 0,95] ;
* uniformité de x entre paires : p = 0,76.

## 9. Chemin d'exécution (4/12) — à relire avant tout usage

Même module. Il reprend `lucy_p40`, déjà relu, en l'adaptant à 12 modes et
6 photons. 16 tests supplémentaires avec un faux transport et le réseau
interdit (25 tests au total).

| Élément | Comportement |
| --- | --- |
| Autorisation | schéma `pbp.lucy-p40-multiplex-authorization.v1`, liée au SHA du manifeste ; huit confirmations du plan simple plus `multiplexing_reviewed` ; modèle inerte `qpu/configs/lucy_p40_multiplex_authorization.example.json`, réglé sur le seul premier job (5 000 tirs, job 1 de `frugal9` ; 8 000 tirs avant le 4/12) |
| Autorisation par étapes | l'autorisation couvre le plus long préfixe du manifeste dans ses plafonds ; `run` refuse les jobs suivants |
| Registre | schéma propre ; les registres du pilote et du plan simple sont refusés ; entrée créée en exclusif **avant** `submit`, donc une soumission interrompue compte ; ordre strict ; aucune resoumission |
| Contrôles en direct | type physique, fournisseur, statut `available`/`running`, détecteur seuil, entrées 0, 2, 5, 7, 8, 10 connectées, `sample_count` proposé, contraintes admettant 12 modes et 6 photons |
| Soumission | délai borné ; jobs du compte relevés avant `submit` et après interruption ; `interruption.json` ; aucune relance automatique |
| Résultats | fichiers natifs conservés ; comptes au format `pbp.threshold-counts.multiplex.v1`, sans aucun événement retiré ni requalifié ; reçu avec empreintes |
| `fetch`, `status`, `live-check` | lecture seule |
| `checkpoint` | GO / CHECK / STOP par job : transmittance déclarée ≥ 2 % ; chaque bloc présent dans au moins 10 % des événements ; pas plus de 1 % d'événements sur les modes 2/3 d'un bloc de calibration ; chaque mode P40 reçoit au moins 5 % des clics simples ; creux HOM de chaque bloc HOM testé contre la référence entre blocs. Ne regarde jamais q. |
| Préparation au TGCC | `qpu/tgcc/p40_multiplex_prepare.sh` : tampon exigé, plan, preflight, registre ; aucune soumission |

**Points à relire en priorité :**

1. `execute` (`lucy_p40_multiplex.py`) : l'ordre des opérations entre la
   création de l'entrée du registre et `submit`.
2. `check_live` : les seuils sur les contraintes (12 modes, 6 photons).
3. `checkpoint` : les seuils (10 % par bloc, 1 % de diaphonie, 5 % par mode
   P40, p = 0,05 pour le creux HOM), à fixer avant les tirs.
4. Le premier job (M0 : HOM | HOM | HOM) tient seul dans le modèle
   d'autorisation, pour une première étape de 5 000 tirs (niveau `frugal9`).

**Relecture guidée faite le 4/12 au soir :**
[LUCY_P40_MULTIPLEX_REVIEW.md](LUCY_P40_MULTIPLEX_REVIEW.md). Cinq corrections,
dont la normalisation de la diaphonie dans `checkpoint`, le contrôle de
transmittance avant `submit` et l'analyse de sensibilité g2 ; il reste cinq
décisions (D1 à D5).

**Toujours en attente :** les réponses du support (questions 8 et 9) et une
répartition des tirs optimisée.

Règle commune ajoutée le 4/12 (plan simple et plan multiplexé) : le χ² global ne
retient que les circuits où l'on attend au moins 5 réussites et 5 échecs.

## 10. Répartition optimisée des tirs (4/12)

Script `scripts/lucy_multiplex_allocation.py` (13 s sur un cœur), sorties
`qpu/tgcc/p40-multiplex-allocation-2026-12-04/`. Même modèle et même étape 1
que le §5 bis ; x commun aux paires ; dérive non modélisée.

**Méthode.** L'information de Fisher s'additionne d'un job à l'autre.
L'information par tir de chacune des 216 compositions possibles (6 circuits
sur 3 blocs) est calculée une fois, puis une recherche locale assemble les
jobs. Règles :
* job 1 = HOM | HOM | HOM ;
* au moins un créneau pour r = 0, 1/10 et 1/20 (contrôles) ;
* pas d'identity ;
* au plus 10 000 tirs par job.

**Cibles** : celles du plan simple recommandé. r = 1/5 à au moins 5 σ de
x = 0, écart minimal détectable sur q(1/5) d'au plus 0,09 (puissance 80 %,
5 % bilatéral), et r = 1/3 à au moins 5 σ.

Plus petit total de tirs qui atteint les cibles, à η = 2,82 % :

| Jobs | HOM dans chaque job | Sans contrainte HOM par job |
| --- | --- | --- |
| 5 | (> 10 000 tirs par job) | 41 000 |
| 7 | 54 600 (r = 1/3 à 7,4 σ) | 32 900 |
| 8 | 48 800 (6,5 σ) | **32 000** (5,3 σ, σ(x) 0,061) |
| 9 | **45 000 (5,9 σ, σ(x) 0,029)** | 32 400 |
| 11 | 40 700 (5,1 σ) | 39 600 |
| plan simple recommandé | 56 000 en 20 jobs | — |

Lecture :

* **Sans HOM dans chaque job**, 32 000 tirs suffisent (−43 %). Mais x n'est
  alors calibré que par le premier job : on suppose qu'il ne change pas d'une
  calibration du fournisseur à l'autre. C'est justement le risque que le
  multiplexage devait couvrir.
* **Avec un HOM dans chaque job**, x est suivi dans chaque fenêtre, et
  l'économie reste nette : 40 700 tirs (−27 %) à l'optimum strict.
  L'optimum strict laisse toutefois r = 1/3 à 5,1 σ sur 22 coïncidences
  seulement, ce qui est fragile.
* **Niveau retenu, `multiplex3_frugal9`** : 9 jobs de 5 000 tirs, soit
  45 000 (−20 % par rapport au plan simple, 9 jobs au lieu de 20). r = 1/5 à
  5,3 σ, écart minimal détectable de 0,090, r = 1/3 à 5,9 σ, σ(x) = 0,029.

  | Job | A | B | C |
  | --- | --- | --- | --- |
  | 1 | HOM | HOM | HOM |
  | 2 | r = 1/5 | r = 1/5 | HOM |
  | 3 | r = 0 | HOM | r = 1/5 |
  | 4 | HOM | r = 1/20 | r = 1/10 |
  | 5, 6, 8 | r = 1/5 | r = 1/5 | HOM |
  | 7 | r = 1/5 | r = 1/3 | HOM |
  | 9 | r = 1/5 | HOM | r = 1/3 |

  Il est scellé et testé comme `multiplex3`, et accepté par
  `p40_multiplex_prepare.sh`.
* **À η = 1,25 %, aucune variante n'atteint les cibles** sous 10 000 tirs par
  job : la règle d'arrêt sous 2 % reste valable.

**Limites** :
* calcul asymptotique, non validé par Monte-Carlo (ce Monte-Carlo demanderait
  un calcul long, donc ton accord) ;
* l'analyse réelle ajuste une échelle d'efficacité par job, ce que ce calcul
  ignore. Cela touche surtout les échelles absolues, auxquelles q est peu
  sensible ;
* modèle supposé correct, sans diaphonie entre blocs ;
* avec des jobs de 5 000 tirs, les petits circuits ont peu de coïncidences
  (r = 1/3 : 29 attendues ; r = 0, 1/10 et 1/20 : contrôles seulement).

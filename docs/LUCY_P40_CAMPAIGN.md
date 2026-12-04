# Campagne P40 sur Lucy/TGCC — dossier d'exécution (détection seuil)

Version du 1er décembre 2026, branche `laurent/lucy-qpu-pilot`. Ce document
suit [LUCY_TGCC_THRESHOLD.md](LUCY_TGCC_THRESHOLD.md) (pilote du 30/11,
3 × 1000 tirs, budget épuisé) et répond à l'étape 1 demandée par le collègue.

> Mise à jour du 1er décembre 2026 au soir : voir
> [LUCY_P40_READINESS.md](LUCY_P40_READINESS.md) (commandes de reprise,
> autorisation par étapes, `checkpoint` entre jobs) et
> [LUCY_P40_SYSTEMATICS.md](LUCY_P40_SYSTEMATICS.md) (g2, temps mort, filtre,
> ajustement corrigé). TGCC ne facture plus ; on ne consomme que le nécessaire.

**Statut : préparation hors ligne uniquement.** Aucun job n'a été soumis,
aucune requête distante n'a été faite, aucune heure TGCC consommée. La
campagne exige une **autorisation explicite** (projet TGCC, nombre de tirs,
coût) avant le moindre tir. C'est Laurent qui lance les commandes sur TGCC.

| Élément | Emplacement |
| --- | --- |
| Adaptateur campagne (plan, preflight, live-check, run, fetch, analyze) | `src/photonic_balanced_partitioning/hardware/lucy_p40.py` |
| Modèle seuil, ajustement, analyse, puissance | `src/photonic_balanced_partitioning/hardware/p40_threshold.py` |
| Tests (faux transport, réseau interdit) | `tests/test_lucy_p40.py`, `tests/test_p40_threshold.py` |
| Budget justifié | `scripts/lucy_p40_budget.py` → `qpu/tgcc/p40-campaign-prep-2026-12-01/budget/` |
| Prédictions en motifs de clics | `qpu/tgcc/p40-campaign-prep-2026-12-01/predictions/predictions.json` |
| Démonstration synthétique (table + figure) | `qpu/tgcc/p40-campaign-prep-2026-12-01/synthetic-demo/` |
| Modèle d'autorisation | `qpu/configs/lucy_p40_authorization.example.json` |
| Plan de la partie QPU du manuscrit | [MANUSCRIT_QPU_PLAN.md](MANUSCRIT_QPU_PLAN.md) |

Le module du pilote `lucy_threshold.py` n'est **pas modifié** : son empreinte
reste celle qui a produit les trois acquisitions historiques. Le nouveau
module en réutilise les fonctions (construction du job, contrôles en direct,
préservation des résultats natifs).

## 1. Les cinq circuits P40 sur les entrées connectées

Circuits du contrat P40 (`research/P40_SHARPNESS_PILOT_CONTRACT.md`), ordre
fixé : `BS.Rx(4·atan r)` sur (0,1), `PERM(0,2,1,3)`, `BS.Rx(π/2)` sur (0,1),
`BS.Rx(π/2)` sur (2,3), avec r ∈ {0, 1/20, 1/10, 1/5, 1/3},
c = (1−r²)/(1+r²), s = 2r/(1+r²), M = 2c²s².

Adaptation identique au pilote : entrée physique `|1,0,1,0>`, puis
`PERM(0,2,1,3)` ajouté **avant** le circuit logique. Sorties = modes
logiques 0..3. Pour chaque circuit, `plan` vérifie et enregistre :

* les fichiers P40 scellés (contrat, `raw.jsonl`, `circuits.json`) par leur
  SHA-256 (mêmes empreintes que `scripts/replay_sharpness_pilot.py`) ;
* que l'ordre des portes du contrat reproduit l'unitaire archivée (≤ 10⁻¹²) ;
* `U_phys = U_log · P` (écart ≤ 10⁻¹⁰) et la compilation Perceval (à une phase
  globale près) ;
* la loi SLOS de l'entrée physique contre la loi bosonique idéale scellée
  (≤ 10⁻¹⁰) ;
* les lois seuil sans perte (bosons et distinguables) dérivées des lois scellées.

| id | r | M | q sans perte, x = 1 | simples sans perte, x = 1 (= P_collision) |
| --- | --- | --- | --- | --- |
| `p40_r0` | 0 | 0 | 0 | 0 |
| `p40_r1_20` | 1/20 | 0,0197 | 0,020 | 0,020 |
| `p40_r1_10` | 1/10 | 0,0753 | 0,082 | 0,075 |
| `p40_r1_5` | 1/5 | 0,2521 | 0,337 | 0,252 |
| `p40_r1_3` | 1/3 | 0,4608 | 0,855 | 0,461 |

Les circuits de calibration `identity` et `hom` sont repris tels quels du
pilote (même conception scellée et mêmes vérifications).

## 2. Prédictions en motifs de clics seuil

### 2.1 Modèle

Deux photons sur les entrées logiques 0 et 1, recouvrement interne
x = |S₁₂|² (le x du contrat), survie d'entrée τ = (τ₀, τ₁), efficacité de
sortie par mode d₀..d₃ (chemin et détecteur), détecteurs seuil, clic parasite
indépendant δ par mode et par tir. Un tir est un événement non vide : le vide
n'est jamais enregistré. Convention τ₀ = 1 : seuls les produits τ·d sont
identifiables. Loi à deux photons :
p(i,j) = |U_i0 U_j1|² + |U_j0 U_i1|² + 2x Re(U_i0 U_j1 conj(U_j0 U_i1)) et
p(i,i) = (1+x)|U_i0 U_i1|².

**Vérifié** (tests) : ce modèle coïncide à 10⁻¹² avec le module de bruit du
dépôt pour des pertes de sortie inégales, et reproduit **exactement les 45
lois scellées** de P40 (η uniforme, τ = 1, δ = 0) projetées en clics (écart
max. 5,6 × 10⁻¹⁷).

Émission multiphotonique (g2 ≈ 2 % déclaré) : photon parasite discernable
optionnel, fixé à 0 dans l'analyse pré-enregistrée et utilisé en analyse de
sensibilité ([LUCY_P40_SYSTEMATICS.md](LUCY_P40_SYSTEMATICS.md)). Non
modélisé : temps mort (négligeable à 5 MHz), dérive à l'intérieur d'un job,
photon recycling (demandé désactivé, non confirmé), filtre fournisseur des
événements ayant un photon sur des modes non utilisés (borné dans le même
document).

### 2.2 Observables mesurables

* **q_r** : fraction des événements à deux clics tombant sur les motifs
  optimaux `1100` et `0011`. C'est l'observable principale : elle ne dépend
  que du rapport entre motifs à deux clics, donc ni de l'échelle globale de
  transmission ni de sa dérive. Limite η → 0 avec efficacités égales :
  q = a/(1−a), avec a = (1+x)M/2.
* **Loi des 6 motifs à deux clics** (`1100, 1010, 1001, 0110, 0101, 0011`),
  pondérée par d_i·d_j.
* **c_r/c₀** : rapport de la fraction de coïncidences du circuit r à celle
  de `p40_r0` (aucune interférence utile). Le déficit 1 − c_r/c₀ ≈ a est la
  **signature indirecte du groupement** (paires groupées vues comme un seul
  clic). Il dépend de l'échelle de transmission, donc de la dérive.
* **Clics simples par mode** : servent à estimer les efficacités relatives.
  Ils ne dépendent pas de x au premier ordre.

Prédictions (η = 2,82 % déclarée, mode 1 + 13 %, δ = 0), extraites de
`predictions.json` :

| r | q (x = 0) | q (x = 0,88) | q (x = 1) | c_r/c₀ (x = 0) | c_r/c₀ (x = 0,88) | c_r/c₀ (x = 1) | coïncidences/tir (x = 0,88) |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 0 | 0 | 0 | 0 | 1 | 1 | 1 | 1,48 % |
| 1/20 | 0,010 | 0,019 | 0,020 | 0,990 | 0,981 | 0,980 | 1,45 % |
| 1/10 | 0,039 | 0,076 | 0,081 | 0,962 | 0,929 | 0,925 | 1,37 % |
| 1/5 | 0,144 | 0,311 | 0,337 | 0,874 | 0,763 | 0,748 | 1,13 % |
| 1/3 | 0,299 | 0,764 | 0,855 | 0,770 | 0,567 | 0,539 | 0,84 % |

Avec l'asymétrie de détection, `1100` et `0011` ne sont plus équiprobables
(r = 1/3, x = 0,88 : 0,405 contre 0,359 parmi les deux clics).

### 2.3 Ce que la détection seuil ne permet pas de mesurer

| Quantité scellée P40 | Pourquoi elle n'est pas mesurable ici |
| --- | --- |
| P_collision = η²(1+x)M/2 | Une paire groupée (2 photons dans un mode) donne **un seul clic**, indiscernable d'une paire dont un photon est perdu. À η ≈ 2–3 %, les simples dus aux pertes sont ~70 fois plus nombreux que les paires groupées. Seule la signature indirecte c_r/c₀ subsiste. (À η = 1, les simples seraient exactement les collisions.) |
| TV(p_S, p_D) = η²xM | Exige la loi complète : vide, secteur à un photon, secteur groupé. |
| P_succès par tentative = η²(1+x)M/2 | Nombre de tentatives inconnu (`physical_attempts = null`). On mesure seulement q_r, fraction **conditionnelle** aux deux clics. |
| Secteurs perdus | Vide non enregistré ; un photon et paires groupées fusionnés en clics simples. |
| Bunching par mode | Pas de PNR : `(2,0,0,0)` est vu comme `1000`. |

Conséquence : la campagne teste la **dépendance en x et en r de la loi à
deux clics** prédite par P40, pas les trois formules scellées elles-mêmes.

## 3. Contrôles de calibration

### 3.1 Blocs entrelacés

Chaque bloc suit l'ordre `identity → hom → P40 (r = 1/3, 1/5, 0, 1/10, 1/20,
1/5…) → hom → identity`. Le manifeste fixe cet ordre et le registre l'impose
(`Out of order` sinon). Le niveau recommandé répète le bloc deux fois. Le
niveau minimal place deux fois les points essentiels (identity, HOM, r = 1/3,
r = 1/5) en début et en fin de bloc.

**Limite à connaître** : on ne contrôle pas la fenêtre de calibration. Au
pilote, les jobs ont attendu 29 min (SJob105058, calibration entre-temps) et
13 min (SJob105078) avant exécution, et `submit` ne rend la main qu'à la fin
du job. Un bloc de 10 jobs peut donc couvrir plusieurs heures et plusieurs
calibrations. Le protocole ne suppose pas une fenêtre unique, il **mesure la
dérive** :

* encadrement de chaque bloc par identity et HOM ;
* performances déclarées relevées juste avant chaque soumission
  (`live-specs.json`) ;
* une échelle d'efficacité libre par bloc dans l'ajustement ;
* tests d'homogénéité entre jobs répétés d'un même circuit (fraction de
  coïncidences, et q pour les P40).

### 3.2 Efficacités par mode

L'étape 1 de l'analyse ajuste par maximum de vraisemblance :

* d₀..d₃ (absolues pour le bloc 1), τ₁/τ₀, δ, une échelle par bloc suivant,
  et x_HOM ;
* à partir des motifs complets d'identity et HOM, et des **seuls clics
  simples** des circuits P40.

Les modes 2 et 3 ne sont jamais atteints par identity ou HOM : leurs
efficacités viennent des simples P40, qui ne dépendent pas de x au premier
ordre. Aucune information à deux photons des P40 n'entre dans la calibration.
La prédiction de l'étape 2 est donc **hors échantillon**.

### 3.3 Répétition

Points répétés au niveau recommandé :

* identity 4 jobs, HOM 4 ;
* r = 1/3 : 2 jobs ; r = 1/5 : 4 ; r = 0 : 2 ; r = 1/10 : 2 ; r = 1/20 : 2.

## 4. Analyse pré-enregistrée

1. **Étape 1 (calibration)** : comme au §3.2 ; incertitude par bootstrap
   paramétrique (200 répétitions par défaut).
2. **Étape 2 (prédiction)** : q_r, loi des 6 motifs et c_r/c₀ pour chaque
   circuit P40, **sans paramètre libre**, avec une bande bootstrap à 95 %.
3. **Étape 3 (comparaison)** :
   * z = (q_mes − q_préd) / √(q(1−q)/C₂ + σ_préd²) par circuit, plus un test
     binomial exact ;
   * statistique G de la loi des 6 motifs ;
   * χ² global = Σ z² sur les seuls circuits où l'on attend au moins 5 réussites
     et 5 échecs (corrélations ignorées, signalé). Règle ajoutée le 4/12, avant
     tout tir : pour r = 0 et r = 1/20, q est presque nul, et une seule réussite
     fortuite donnait z ≈ 3. Ces circuits sont jugés par leur test binomial
     exact ;
   * c_r/c₀ par binomiale conditionnelle (Clopper-Pearson) ;
   * x ajusté sur les seules données P40 (profil de vraisemblance, IC 95 %,
     rapport de vraisemblance contre x = 0) ;
   * ajustement global ;
   * homogénéité entre répétitions.
4. **Critères de lecture, fixés avant les tirs** :
   * **interférence P40 détectée** si le rapport de vraisemblance P40 contre
     x = 0 dépasse 1,92 (IC à 95 % du profil excluant 0) ;
   * **prédiction compatible** si |z| < 2 pour r = 1/3 et r = 1/5 et si le
     test global donne p > 0,05 ;
   * sinon **écart**, rapporté tel quel avec ses causes candidates (dérive,
     g2, diaphonie, recouvrement différent dans l'interféromètre P40) ;
   * r = 1/10 et 1/20 sont des contrôles de cohérence, **pas dimensionnés**
     pour un test (§5).
5. **Analyse secondaire de sensibilité au g2** (texte proposé le 4/12,
   **à valider par Laurent avant le premier tir de la campagne** ;
   [LUCY_P40_SYSTEMATICS.md](LUCY_P40_SYSTEMATICS.md) §2) :
   * l'analyse **primaire** reste celle des points 1 à 4, sans photon parasite
     (ε = 0) ;
   * on rapporte **toujours** une analyse secondaire, identique en tout point
     sauf le photon parasite : ε = moyenne des g2 déclarés / 2, chaque g2 étant
     relevé dans le `live-specs.json` du job analysé. Commande : `analyze ...
     --g2-sensitivity` (plan simple et plan multiplexé), qui refuse de tourner
     s'il manque un g2 déclaré ;
   * ε n'est jamais ajusté ; il est le même pour les deux entrées ;
   * si les verdicts du point 4 diffèrent entre les deux analyses, on le
     rapporte tel quel, sans choisir après coup. Le verdict primaire reste celui
     de l'analyse à ε = 0 ;
   * x_HOM est un recouvrement effectif : on ne le compare pas au HOM déclaré
     par le fournisseur, en général corrigé du g2.

## 5. Budget justifié

Méthode (`scripts/lucy_p40_budget.py`) : information de Fisher attendue du
modèle complet (multinomiale sur les 15 motifs non vides), puis validation
Monte-Carlo de l'analyse réelle sur des campagnes synthétiques. Hypothèses :

* x = 0,88 (HOM déclaré 89,7–91,6 %, V du pilote 0,86) ;
* mode 1 + 13 % ; δ = 10⁻⁵ ;
* transmittance déclarée de 2,82 %, 2,25 % ou 1,25 % (valeurs du 30/11) ;
* coïncidences ≈ 1,5 % des tirs pour identity et r = 0, mais **0,84 %
  seulement pour r = 1/3** (les paires groupées y perdent leur second clic).

Pourquoi pas 5 réglages × 1000 tirs : avec 1000 tirs, r = 1/3 ne donne
qu'environ 8 coïncidences et r = 1/5 environ 11. La sensibilité à x décroît
vite avec M : séparer x = 0,88 de x = 0 à 5σ demande ≈ 3 × 10³ tirs pour
r = 1/3, ≈ 2 × 10⁴ pour r = 1/5, ≈ 10⁵ pour r = 1/10, et c'est hors de portée
pour r = 1/20. Les tirs vont donc surtout à r = 1/5, r = 1/3 et HOM.

| Niveau | Tirs | Jobs | identity | HOM | r=1/3 | r=1/5 | r=0 | r=1/10 | r=1/20 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| naïf (7 × 1000, pour comparaison) | 7 000 | 7 | 1 000 | 1 000 | 1 000 | 1 000 | 1 000 | 1 000 | 1 000 |
| **minimal** | **26 000** | 11 | 2 000 | 6 000 | 6 000 | 8 000 | 2 000 | 1 000 | 1 000 |
| **recommandé** | **56 000** | 20 | 6 000 | 10 000 | 10 000 | 20 000 | 4 000 | 4 000 | 2 000 |

Précision attendue (Fisher, η = 2,82 % ; entre parenthèses η = 1,25 %) :

| | naïf | minimal | recommandé |
| --- | --- | --- | --- |
| σ(x) calibration (identity + HOM) | 0,13 | 0,056 (0,083) | **0,042** (0,063) |
| σ(x) global | 0,11 | 0,044 (0,066) | 0,033 (0,051) |
| C₂ attendu r = 1/3 | ≈ 8 | 50 (22) | 84 (37) |
| séparation x = 0,88 / x = 0, r = 1/3 | 3,2σ | 7,7σ (5,1σ) | **10σ** (6,6σ) |
| C₂ attendu r = 1/5 | ≈ 11 | 90 (40) | 226 (99) |
| séparation r = 1/5 | 1,2σ | 3,4σ (2,3σ) | **5,4σ** (3,6σ) |
| écart minimal détectable sur q, r = 1/5 (80 %, 5 %) | 0,39 | 0,14 | 0,09 |
| écart minimal détectable sur q, r = 1/3 | 0,49 | 0,20 | 0,16 |
| σ relatif de c_r/c₀ | — | 21–33 % | 15–23 % |

Lecture :

* **Minimal (26 000 tirs)** : interférence P40 établie sur r = 1/3 ; r = 1/5
  seulement indicatif (3σ) ; x connu à ±0,06.
* **Recommandé (56 000 tirs)** : r = 1/3 et r = 1/5 séparés tous deux de
  x = 0 à 5σ ou plus ; prédiction testée à ±0,09 sur q(1/5) ; deux répétitions
  complètes pour la dérive.
* Ton ordre de grandeur de **5 à 7 × 10⁴ est confirmé** pour la cible
  « 5σ sur r = 1/5 » à η ≈ 2,8 %. Au-delà, le gain est lent (σ ∝ 1/√N) :
  passer à σ(x) = 0,03 demanderait environ 1,1 × 10⁵ tirs.
* c_r/c₀ reste peu contraint à tous les niveaux. C'est une observable
  secondaire.
* **Règle de transmittance** : la fraction de coïncidences vaut environ
  η/(2−η), donc le nombre de tirs nécessaire varie comme 1/η. Si la
  transmittance déclarée au premier `live-check` est inférieure à 2 %, il
  faudrait environ 2,82/η fois plus de tirs, soit **×2,3 à 1,25 %**, ce qui
  dépasse le plafond recommandé. Dans ce cas : arrêter, et soit accepter les objectifs
  réduits (colonne entre parenthèses), soit demander une nouvelle autorisation.
  Ne jamais rallonger la campagne sans nouvelle autorisation.

Validation Monte-Carlo : 200 campagnes synthétiques par cas, η = 2,82 %,
dérive de 10 % entre blocs, analyse réelle sans bootstrap
(`budget/budget.md`).

| Niveau | Vérité | σ(x̂) MC (Fisher) | z r=1/3 : moy., sd | P(\|z\|>1,96) r=1/3 | P(\|z\|>1,96) r=1/5 | P(χ² global p<0,05) | P(x = 0 rejeté) |
| --- | --- | --- | --- | --- | --- | --- | --- |
| minimal | cohérente (x = 0,88) | 0,055 (0,056) | 0,00 ; 1,25 | 0,09 | 0,05 | 0,07 | 1,00 |
| minimal | P40 à x = 0,70, HOM 0,88 | 0,059 | −2,15 ; 1,30 | 0,57 | 0,07 | 0,34 | 1,00 |
| recommandé | cohérente | 0,043 (0,042) | −0,01 ; 1,08 | 0,07 | 0,10 | 0,08 | 1,00 |
| recommandé | P40 à x = 0,70, HOM 0,88 | 0,047 | −2,77 ; 1,35 | 0,70 | 0,26 | 0,58 | 1,00 |

Lecture du Monte-Carlo :

* Les précisions de Fisher sont confirmées. x̂ est sans biais notable
  (0,874–0,881 pour 0,88).
* Sans bootstrap, les z sont un peu trop dispersés (sd 1,1–1,25, faux
  positifs 7–10 % au lieu de 5 %) parce que l'incertitude de la prédiction
  est omise. L'analyse réelle l'inclut (bootstrap à 200 répétitions), ce qui
  ramène les z vers 1. Lire tout de même |z| entre 2 et 2,5 avec prudence.
* Un recouvrement P40 dégradé de 0,18 par rapport à HOM est détecté environ
  7 fois sur 10 au niveau recommandé (r = 1/3), contre environ 6 fois sur 10
  au niveau minimal. Pour détecter de façon fiable un écart de 0,1 en x, il
  faudrait environ 3 fois plus de tirs. Ce n'est pas l'objectif fixé.

**Temps et coût.** Le temps d'exécution observé au pilote est de 14 s à
400 s pour 1000 tirs, avec 13 à 29 min d'attente par job. Pour le niveau
recommandé (20 jobs) :

* exécution : 13 min à 6 h ;
* attentes cumulées : 4 h à 10 h ;
* à répartir sur plusieurs sessions (le registre permet de reprendre).

Ces chiffres reposent sur deux jobs seulement. **Coût : TGCC ne facture plus
(consigne de Laurent du 01/12/2026).** Ce n'est pas une raison pour consommer
davantage : le niveau recommandé reste un plafond, autorisé par étapes (bloc 1
d'abord, [LUCY_P40_READINESS.md](LUCY_P40_READINESS.md) §3).

## 6. Garde-fous

* **Une autorisation de campagne** (`tgcc-local/lucy-p40-campaign.json`,
  dans `tgcc-local/`, exclu des synchros et ignoré par Git, modèle dans `qpu/configs/`). Elle contient :
  * la SHA-256 du `manifest.json` **généré sur TGCC** ;
  * le projet TGCC, le plafond de tirs et de jobs, le coût annoncé ;
  * le fournisseur et le détecteur attendus ;
  * huit confirmations : les cinq du pilote, plus ordre d'entrelacement,
    justification du budget et coût examinés.
* **Registre de campagne** distinct de celui du pilote (épuisé, refusé par
  `lucy_p40`). Il est créé à partir du manifeste et ses plafonds sont ceux du
  manifeste. Une entrée est créée en exclusif **avant** `submit`, donc une
  soumission interrompue compte.
* **Ordre strict** : seul le prochain job du manifeste est accepté. Aucune
  resoumission d'un plan déjà inscrit.
* **Contrôles en direct juste avant chaque soumission** (identiques au
  pilote) :
  * nom du fournisseur et type physique ;
  * statut `available` ou `running` (une `calibration` bloque) ;
  * détecteur `threshold` ;
  * entrées 0 et 2 connectées ;
  * contraintes de 4 modes et 2 photons.
* Plafonds en dur dans le code, au-dessus des niveaux : 10 000 tirs par job,
  150 000 au total, 60 jobs. Le plafond effectif est le plus bas des trois :
  autorisation, manifeste, code. Depuis le 01/12, une autorisation peut couvrir
  seulement un préfixe du manifeste (par exemple le bloc 1) ; `run` refuse les
  jobs suivants tant qu'une nouvelle autorisation ne relève pas les plafonds.
* Entre deux jobs : `checkpoint` (GO / CHECK / STOP, critères techniques
  seulement, jamais la fraction q des P40).
* `submit` peut ne pas rendre la main : les ids sont relevés avant et après
  interruption ; on récupère ensuite avec `fetch --job-id`.

## 7. Commandes exactes (conteneur `ccc-quantum`, racine du dépôt)

Pousser le code avec `tgcc-sync push --do` depuis un clone propre (voir
[LUCY_P40_READINESS.md](LUCY_P40_READINESS.md)) ; le tampon
`.tgcc-sync-stamp` donne le commit source. Puis :

```sh
pcocc-rs run ccc-quantum
export PYTHONPATH="$PWD/src" OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
M=photonic_balanced_partitioning.hardware.lucy_p40
C=results/qpu/lucy-p40-campaign-01          # dossier frais
```

### 7.1 Vérification (aucune soumission)

```sh
# 1. Plans + manifeste, générés DANS le conteneur (Perceval 1.2.3) ; aucune connexion
python3 -m $M plan --level recommended --campaign-id P40-TGCC-01 --output $C/plan
sha256sum $C/plan/manifest.json            # -> manifest_sha256 de l'autorisation
# 2. Construction de chaque job hors ligne (unitaire installée vs scellée)
python3 -m $M preflight --manifest $C/plan/manifest.json --output $C/preflight
#    attendu : "verdict": "PASS", "submit_called": false
# 3. Registre de campagne (une fois)
python3 -m $M ledger-init --manifest $C/plan/manifest.json --output $C/ledger
# 4. Autorisation : copier le modèle, remplir APRÈS accord explicite (projet, tirs, coût)
mkdir -p tgcc-local && cp qpu/configs/lucy_p40_authorization.example.json tgcc-local/lucy-p40-campaign.json
python3 -m $M check-authorization --manifest $C/plan/manifest.json \
  --authorization tgcc-local/lucy-p40-campaign.json
# 5. Lecture de l'état de la plateforme (lit, ne soumet pas)
python3 -m $M live-check --authorization tgcc-local/lucy-p40-campaign.json \
  --output results/qpu/lucy-p40-live-check-$(date -u +%Y%m%dT%H%M%SZ)
```

Avant de passer au §7.2, vérifier que la transmittance déclarée dans
`live-check.json` est d'au moins 2 % (§5).

### 7.2 Exécution (après autorisation ; un job à la fois, dans l'ordre)

```sh
python3 -m $M next --manifest $C/plan/manifest.json --ledger $C/ledger
#   -> "next": {"slot": "01-B1-identity", "plan": "plans/01-B1-identity/plan.json", ...}
S=01-B1-identity
python3 -m $M run --execute-qpu --plan $C/plan/plans/$S/plan.json \
  --manifest $C/plan/manifest.json --authorization tgcc-local/lucy-p40-campaign.json \
  --output $C/captures/$S
# répéter next / run pour chaque slot ; arrêter si live-check bloque (calibration)
```

Si `run` est interrompu après `SUBMITTED job identifiers` (ou si
`interruption.json` indique `submission_may_have_occurred`), ne pas relancer :

```sh
python3 -m $M status --job-id SJobNNNNNN
python3 -m $M fetch --job-id SJobNNNNNN --plan $C/plan/plans/$S/plan.json \
  --output $C/captures/$S-fetch
```

### 7.3 Analyse (hors ligne ; de préférence sur la copie locale)

```sh
python3 -m $M analyze --manifest $C/plan/manifest.json \
  $(for d in $C/captures/*/; do [ -f $d/threshold-counts.json ] && echo --capture $d; done) \
  --output $C/analysis-01
# -> analysis.json, table_p40_qpu.tex, table_p40_qpu.md, fig_p40_qpu.pdf/.png
```

`matplotlib` est absent du conteneur. La figure y est alors remplacée par
`figure-skipped.txt`. Relancer `analyze` en local (`.venv`) sur les captures
rapatriées pour obtenir la figure. Un job manquant est listé dans
`missing_manifest_jobs` ; l'analyse se fait avec ce qui existe.

### 7.4 Démonstration synthétique (local, déjà produite)

```sh
P=qpu/tgcc/p40-campaign-prep-2026-12-01/synthetic-demo
python3 -m $M plan --level recommended --campaign-id P40-SYNTHETIC-DEMO --output $P/plan
python3 -m $M synthesize --manifest $P/plan/manifest.json --output $P/captures
python3 -m $M analyze --manifest $P/plan/manifest.json \
  $(for d in $P/captures/*/; do echo --capture $d; done) --output $P/analysis
```

Les sorties portent `local_synthetic`, l'étiquette « SYNTHETIC OR MIXED: NOT
QPU EVIDENCE » et la légende « Synthetic data, not QPU ». Elles ne sont jamais
des données QPU.

## 8. Limites

* Valeurs fournisseur (transmittance, HOM, g2) déclarées, non mesurées
  indépendamment ; enregistrées à chaque job.
* Modèle seuil sans temps mort, recycling ni filtre fournisseur ; g2 traité
  en analyse de sensibilité seulement. Le bootstrap paramétrique suppose le
  modèle correct. Le χ² global ignore les
  corrélations dues à la calibration partagée.
* Convention τ₀ = 1 : produits τ·d seulement identifiables. La séparation
  pertes d'entrée / pertes de sortie est fixée par convention, à O(d) près.
* Les tirs sont des détections non vides : aucune probabilité par tentative,
  aucune TV complète.
* La campagne teste la loi à deux photons d'un petit interféromètre. Elle ne
  teste **aucun avantage d'optimisation**. Les contrôles du contrat P40
  (uniforme η²/3, identité η²) sont dans d'autres unités de ressource.
* Le temps repose sur deux jobs observés.

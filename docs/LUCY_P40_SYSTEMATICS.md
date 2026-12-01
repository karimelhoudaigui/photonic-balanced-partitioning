# Campagne P40 — systématiques et robustesse de l'analyse

Version du 2 décembre 2026, branche `laurent/lucy-qpu-pilot`. Calculs hors
ligne uniquement. Sorties : `qpu/tgcc/p40-systematics-2026-12-02/`
(`systematics.json`, `systematics.md`), script `scripts/lucy_p40_systematics.py`.
Ces sorties sont synthétiques (`local_synthetic`) : ce ne sont pas des données QPU.

## 1. Correction de l'ajustement de calibration (01/12)

L'ancienne version minimisait la NLL brute (environ 7 × 10⁴). Le critère
d'arrêt relatif de L-BFGS-B pouvait alors laisser x jusqu'à environ 0,3 σ de
l'optimum, selon le point de départ. Exemple : 0,8315 au lieu de 0,8436, pour
σ ≈ 0,04. Depuis `b18b3a5` :

* l'objectif est décalé par la NLL saturée, ce qui le ramène à l'ordre du
  nombre de degrés de liberté ;
* les tolérances sont resserrées et une seconde passe d'affinage est faite ;
* les jobs répétés d'un même circuit dans un même bloc sont fusionnés (même
  vraisemblance) ;
* x ne dépend plus du point de départ (écart < 10⁻⁵), et l'ajustement est
  environ 4 fois plus rapide.

Les tableaux du dossier P40 (§5) ont été calculés avant cette correction. Les
précisions de Fisher n'en dépendent pas. Les colonnes Monte-Carlo, elles, sont
à confirmer (§5 ci-dessous).

## 2. Émission multiphotonique (g2)

**Modèle.** Chaque entrée k porte, avec une probabilité ε_k, un photon
supplémentaire **totalement discernable** des deux photons signal. C'est
l'hypothèse usuelle pour les photons de bruit d'une boîte quantique. Ce photon
subit la même survie d'entrée et les mêmes efficacités de sortie. Comme il est
discernable, il se propage indépendamment : son clic se combine par OU au motif
à deux photons.

Le code est `click_law(..., noise=(ε0, ε1))`. Il est vérifié à 10⁻¹³ près
contre une énumération indépendante du sort de chaque photon
(`tests/test_p40_threshold.py`). Lien avec le g2 : g2 ≈ 2ε à brillance
unité, et ε ≤ g2/2 en général. Le g2 déclaré (1,94–2,15 %) donne donc
ε ≤ 0,011.

**Biais de l'analyse pré-enregistrée** (ε fixé à 0) quand la vérité contient
ε. Données « attendues », sans bruit de tir, η = 2,82 %, x = 0,88, dérive de
0,9 entre blocs. Biais en unités de σ de mesure de q au niveau recommandé :

| ε (g2 ≈ 2ε) | x_HOM ajusté | q r = 1/3 | q r = 1/5 | q r = 1/10 |
| --- | --- | --- | --- | --- |
| 0 | 0,880 | 0 | 0 | 0 |
| 0,005 (1 %) | 0,862 | −0,05 σ | −0,14 σ | −0,13 σ |
| **0,01 (2 %, déclaré)** | **0,844** | **−0,09 σ** | **−0,28 σ** | −0,25 σ |
| 0,02 (4 %) | 0,808 | −0,19 σ | −0,55 σ | −0,47 σ |

Lecture :

* Le g2 abaisse surtout le x_HOM ajusté, d'environ 3,6 ε, parce qu'il remplit
  le creux HOM. La prédiction de q en hérite partiellement. Le biais reste
  inférieur à 0,3 σ au g2 déclaré, mais il est systématique et de même signe
  pour tous les circuits.
* L'analyse de sensibilité, avec ε fixé à la vraie valeur, supprime
  entièrement le biais (|biais| < 10⁻³ σ dans tous les cas).
* **Décision proposée, à fixer avant les tirs :** l'analyse primaire reste
  celle pré-enregistrée (ε = 0). On rapporte en plus une analyse de
  sensibilité avec ε = g2 déclaré / 2, relevé dans `live-specs.json` de chaque
  job (`analyze_campaign(..., noise=(ε, ε))`). Si les verdicts diffèrent, on le
  rapporte tel quel.
* x_HOM n'est pas l'indiscernabilité de la source : c'est un recouvrement
  effectif qui inclut l'effet du g2. Les valeurs HOM déclarées par le
  fournisseur sont en général corrigées du g2 ; elles ne sont donc pas
  directement comparables.

## 3. Temps mort des détecteurs

L'horloge de la source déclarée au pilote est de 5 MHz
(`provider_declared_at_submission`), soit 200 ns entre impulsions. C'est bien
plus que le temps de recouvrement habituel d'un SNSPD (10 à 50 ns). Dans une
même impulsion, deux photons sur un même mode donnent déjà un seul clic en
détection seuil. Le temps mort ne devrait donc pas jouer.

Test de robustesse quand même : une perte d'efficacité dépendant du circuit,
d_i → d_i (1 − D n_i), où n_i est le flux moyen dans le mode i (1 pour les
modes 0 et 1 d'identity et HOM, environ 0,5 pour les P40). Pour D jusqu'à
0,1, le biais sur q reste inférieur à 0,01 σ. Le temps mort est négligeable.

## 4. Filtre fournisseur et recyclage

* **Filtre `final_mode_number`** (événements avec un photon sur des modes non
  utilisés, ignorés). Avec deux photons dans un circuit de 4 modes, il ne
  retire que deux types d'événements :
  * ceux avec un clic parasite sur l'un des 20 autres modes. Ce retrait est
    indépendant du motif sur les modes 0–3, donc toutes les lois
    conditionnelles sont inchangées ;
  * ceux où un photon fuit hors du bloc de 4 modes et y est détecté. C'est une
    perte dépendant du mode, absorbée dans les d_i, sauf que l'événement est
    supprimé au lieu de compter comme un simple. Cela n'affecte pas q, qui ne
    porte que sur des événements à deux clics dans les modes 0–3. Cela modifie
    la fraction de coïncidences à l'ordre (fuite × η), donc de façon
    négligeable.
* **Recyclage de photons** : demandé désactivé, sans confirmation. Avec
  `min_detected_photons = 1`, il n'y a en principe rien à recycler. La
  question est posée au support
  ([LUCY_TGCC_SUPPORT_QUESTION.md](LUCY_TGCC_SUPPORT_QUESTION.md), question 6).

## 5. Calibration des z avec bootstrap : non vérifiée par simulation

Le dossier P40 (§5) montre que, **sans** bootstrap, les z sont un peu trop
dispersés (sd 1,1–1,25). L'analyse réelle inclut le bootstrap paramétrique,
censé ramener cette dispersion vers 1. La vérification par Monte-Carlo
(`--mc`) a été lancée le 01/12 sans accord préalable, puis interrompue. Aucun
résultat n'a été conservé.

Coût estimé sur le poste (i5 4 cœurs) : environ 30 min par cas avec
8 processus pour 100 répétitions et 50 bootstraps, ou environ 1 h 30 pour les
deux cas utiles (niveau recommandé, avec et sans g2) avec 3 processus. **À ne
relancer qu'avec l'accord de Laurent.** En attendant, lire les |z| entre 2 et
2,5 avec prudence.

## 6. Limites

* Photon de bruit supposé totalement discernable. Un photon de bruit
  partiellement discernable donnerait un biais différent, probablement plus
  petit, mais ce n'est pas calculé ici.
* Les biais sont asymptotiques (données attendues). Ils ne remplacent pas le
  Monte-Carlo du §5.
* Dérive à l'intérieur d'un job, diaphonie dans la puce et non-linéarité des
  détecteurs : non modélisées.

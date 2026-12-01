# Plan de la partie QPU du manuscrit (étape 3)

Version du 1er décembre 2026, branche `laurent/lucy-qpu-pilot`. Plan de
rédaction seulement : `paper/` n'est pas modifié. Il remplacera la section
actuelle `paper/sections/06_pilot.tex`, §§ « A falsifiable four-mode
measurement », qui affirme encore qu'aucune donnée matérielle n'entre dans
l'article. Le bloc (ii) ne peut être rédigé qu'après une campagne P40
autorisée et réalisée ; d'ici là il reste au futur, avec les prédictions.

Principe directeur : séparer partout ce qui est **prédit** (lois P40
scellées + modèle de détection seuil, fixés avant les tirs), ce qui est
**mesuré** (comptes de motifs de clics, intervalles) et ce qui est **déclaré
par le fournisseur** (transmittance, HOM, g2 : jamais présentés comme
mesures). Aucune affirmation d'avantage d'optimisation.

## (i) Pilote initial — 30 novembre 2026 (3 × 1000 tirs)

Sources : `qpu/tgcc/acquisitions/01-identity-SJob105058.json`,
`02-hom-SJob105078.json`, `03-pair_mixing-SJob105083.json`,
`pilot-analysis-2026-11-30.json`, `docs/LUCY_TGCC_THRESHOLD.md`.

1. **Plateforme réellement exposée** (un paragraphe + une ligne de tableau) :
   `qpu:bellatrix` via `qlmaas.qpus.QuandelaQPU` au TGCC, détection seuil,
   entrées connectées {0,2,5,7,8,10,13,15,16,18,20,23}, mode 1 non connecté.
   Réserve sur l'identité Lucy = Bellatrix (non confirmée officiellement).
2. **Adaptation du protocole** : entrée physique |1,0,1,0> + PERM(0,2,1,3) ;
   identité exacte U_phys = U_log P (écart ≤ 5×10⁻³²) ; observables = motifs
   de clics ; tir = détection non vide (pas de tentative d'émission) ;
   paramètres (`min_detected_photons=1`, recycling demandé désactivé non
   confirmé, filtre `final_mode_number`).
3. **Résultats** (tableau 1 : motifs × circuits, 1000 tirs chacun) :
   routage validé (986/986 simples en modes 0/1 ; 14/14 coïncidences sur
   1100) ; pair_mixing conforme (15/15 sur les 4 motifs idéaux) ; creux HOM
   1 coïncidence contre 14 et 15, p = 0,011 (test binomial conditionnel exact),
   V = 0,86, IC 95 % [0,17 ; 0,997].
4. **Ce que le pilote établit / n'établit pas** : chaîne matérielle complète
   validée et interférence à deux photons détectée ; V non contrainte ; pas
   de rendement par tentative ; asymétrie de détection mode 1/mode 0 (~13 %) ;
   transmittance déclarée variable (2,25–2,82 %) entre jobs ; calibrations
   entre jobs.
5. Transition : ces limites dimensionnent la campagne P40 (budget fondé sur
   ~1,4 % de coïncidences, calibrations entrelacées, efficacités par mode).

## (ii) Expérience P40 — prédictions, mesures, incertitudes

Sources : `docs/LUCY_P40_CAMPAIGN.md`, `qpu/tgcc/p40-campaign-prep-2026-12-01/`
(prédictions, budget, démonstration synthétique), puis le dossier de
capture et d'analyse de la campagne réelle.

1. **Rappel de la prédiction scellée** (éq. `calibration` actuelle) et de la
   famille des cinq circuits r ∈ {0, 1/20, 1/10, 1/5, 1/3} ; contrat P40 et
   rejeu (45 lois) cités, non refaits.
2. **Traduction en détection seuil** (encadré méthodologique) :
   * modèle : survies d'entrée, efficacités de sortie par mode, clics
     parasites, recouvrement x ; identité exacte avec les 45 lois scellées
     quand η est uniforme ;
   * observables mesurables : q_r = fraction des événements à deux clics sur
     1100/0011 ; loi des 6 motifs à deux clics ; rapport de coïncidences
     c_r/c_0 (déficit = signature indirecte du groupement) ; limite η → 0 :
     q = a/(1−a), c_r/c_0 = 1−a, a = (1+x)M/2 ;
   * **non mesurables** (tableau court) : P_collision, TV complète, succès
     par tentative, secteurs perdus ; pourquoi (groupement → un clic,
     noyé dans les simples dus aux pertes ~70:1 ; vide non enregistré).
3. **Protocole pré-enregistré** : manifeste ordonné et scellé (SHA), blocs
   identity → HOM → P40 → HOM → identity, répétés ; budget justifié par
   calcul de puissance (tableau 2 : niveaux, σ_x, séparation x vs 0,
   écart minimal détectable) ; autorisation (projet, tirs, coût) avant tirs.
4. **Analyse** : étape 1 calibration (identity, HOM complets ; simples des
   P40) → d_i, τ, clics parasites, échelle par bloc, x_HOM ; étape 2
   prédiction des observables P40 sans paramètre libre (bande bootstrap
   paramétrique) ; étape 3 comparaison (z binomial, G sur 6 motifs, χ²
   global, x ajusté sur P40 seul vs x_HOM, homogénéité entre répétitions).
5. **Résultats** : tableau 3 (`table_p40_qpu.tex` généré) et figure
   (`fig_p40_qpu.pdf` : q_r et c_r/c_0 contre M, prédiction vs mesure, courbes
   x = 0 et x = 1). Énoncer le verdict selon les critères fixés à l'avance,
   y compris un rejet éventuel.

## (iii) Comparaison et limites

1. **Pilote vs P40** : V du pilote (1 coïncidence) vs x_HOM et x_P40 de la
   campagne ; cohérence ou non des efficacités par mode et de l'asymétrie ;
   évolution des valeurs déclarées.
2. **Modèle vs données** : où le modèle seuil suffit ; écarts (dérive,
   g2 ≈ 2 % négligé, diaphonie, filtre fournisseur, recycling non confirmé) ;
   ce que la convention τ₀ = 1 rend non identifiable.
3. **Ce que l'expérience ne montre pas** : aucun avantage d'optimisation ;
   le succès 1100/0011 est un taux conditionnel à deux clics, pas un rendement
   par tentative ; les contrôles du contrat P40 (uniforme η²/3, identité η²)
   restent les bons comparateurs et sont dans des unités différentes ;
   le théorème à k fixe ne s'applique pas aux moments des secteurs perdus.
4. **Statistique** : intervalles marginaux, test global ignorant les
   corrélations de la calibration partagée, bootstrap paramétrique (modèle
   supposé correct) ; nombre réel de coïncidences rapporté pour chaque cellule.
5. **Perspectives** : détection PNR (mesure directe des collisions), mesure
   d'attempts, multiplexage spatial de plusieurs circuits dans un même job (à
   valider avec le support TGCC), puis seulement une hypothèse d'optimisation
   nouvelle selon `docs/EXPERIMENTAL_PROTOCOL.md`.

## Éléments à produire au moment de la rédaction

| Élément | Source | État |
| --- | --- | --- |
| Tableau 1 (pilote) | `pilot-analysis-2026-11-30.json` | données disponibles |
| Tableau 2 (budget) | `p40-campaign-prep-2026-12-01/budget/budget.json` | disponible (hypothèses) |
| Tableau 3 + figure (P40) | `lucy_p40 analyze` sur les captures | après campagne autorisée |
| Encadré « non mesurable » | `p40_threshold.UNMEASURABLE` | disponible |
| Mise à jour abstract/intro/discussion | phrases « no hardware measurements » | après (i) au minimum |

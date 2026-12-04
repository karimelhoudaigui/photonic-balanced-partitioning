# Émulateur photonique Qaptiva du TGCC (`QuandelaSimQPU`) : une option à envisager

En plus de la QPU photonique (`QuandelaQPU`, plateforme `qpu:bellatrix`), la passerelle QLMaaS du TGCC expose un **simulateur photonique Perceval**, `QuandelaSimQPU`. Il ne consomme pas de tirs QPU, mais il utilise des ressources Qaptiva / TGCC. **La règle « QPU Access » d'`AGENTS.md` s'applique donc aussi** : il faut une autorisation explicite pour le projet, l'émulateur et le volume, et rien ne part automatiquement.

## Ce que l'on sait (inventaire, pas une vérification)

Source : inventaire de la passerelle produit dans le dépôt Pasqal (`quantum-maxcut-pasqal-ising-tgcc`, `tgcc-tools/qlmaas_QPUs_infos.txt`, relevé du 19/11/2026), où il apparaît sous le nom `qat.qpus:QuandelaSimQPU`. Cet inventaire liste 28 cibles : 2 matériels (`PasqalQPU`, `QuandelaQPU`), des simulateurs analogiques et de portes, et `QuandelaSimQPU`, seul simulateur photonique. Le classement complet figure dans `tgcc-tools/docs/QAPTIVA_EMULATORS.md` du dépôt Pasqal. Rien de ceci n'a été vérifié depuis ce dépôt.

| élément | `QuandelaSimQPU` (simulateur) | `QuandelaQPU` (Bellatrix, pour comparaison) |
|---|---|---|
| type | `simulator` | `PHYSICAL` |
| commandes | `samples`, `sample_count`, **`probs`** | `sample_count`, `samples` |
| photons | 2 à 12, **multiphoton par mode admis** | 1 à 12, pas de multiphoton |
| détection, modes connectés, HOM / g2 / transmission | non annoncés | seuil, 12 entrées connectées, HOM 91,8 %, g2 2,1 %, transmission 3,65 % |
| logiciel | perceval-quandela 1.2.4, exqalibur 1.4.1 | — |

À vérifier avant tout usage, par découverte et non d'après ce tableau :
- **Le nom de la route** : la QPU passe par `qlmaas.qpus.QuandelaQPU` (`qat.qpus.QuandelaQPU` n'existe pas, voir [LUCY_TGCC_THRESHOLD.md](LUCY_TGCC_THRESHOLD.md)). Par analogie, le simulateur passerait par `qlmaas.qpus.QuandelaSimQPU`, mais ce n'est pas confirmé.
- **Le modèle de bruit** : simulation idéale, ou modèle de la machine (pertes, distinguabilité, g2, détection seuil) ? L'inventaire ne le dit pas. Faute de preuve, on le traite comme un simulateur **idéal**.
- L'adaptateur `hardware/lucy_tgcc.py` ne cible aujourd'hui que `QuandelaQPU`. Utiliser le simulateur demanderait une option explicite, qui reste à écrire et à tester avant tout emploi.

## Ce que dit la documentation officielle du TGCC

Source : [CEA/TGCC, *Quantum Software Stack*](https://www-hpc.cea.fr/tgcc-public/en/html/toc/QuantumSoftwareStack.html#quantum-computing-at-tgcc), mise à jour du 8/9/2026, lue le 3/12/2026.

- **`QuandelaSimQPU` n'y figure pas.** Pour simuler du photonique, la page ne documente que **Perceval en local**, avec le processeur `pcvl.Processor("SLOS", experiment)`. Le calcul tourne dans le conteneur `ccc-quantum` (`pcocc-rs run ccc-quantum`) sur un nœud de calcul (`ccc_mprun -C ccc-quantum -p <partition> -c <cœurs>`), jamais sur un nœud de connexion.
- **Elle documente un modèle de bruit** : `pcvl.NoiseModel(transmittance=0.02, indistinguishability=0.87, g2=0.03)`, passé en `noise=` à `pcvl.Experiment`. On peut donc obtenir en local, et sans passer par la passerelle, une simulation « à la Lucy », avec des valeurs indicatives. C'est sans doute la voie la plus simple pour les comparaisons, en plus de [NOISE_MODEL.md](NOISE_MODEL.md).
- Valeurs moyennes annoncées pour Lucy, « indicatives et susceptibles de changer » : indistinguabilité 90 %, transmittance 2 %, et 2 % pour ce que la page appelle « purity », dont la clé dans le code est `'g2 (%)'`. Elles diffèrent de l'inventaire de la passerelle (HOM 91,8 %, transmittance 3,65 %, g2 2,05 %) : seule la lecture de `get_specs()` au moment de la mesure fait foi.
- Route QPU officielle : `from qlmaas.qpus import QuandelaQPU`, `MyQLMHelper.retrieve_perf / retrieve_specs`, `MyQLMHelper.make_job("sample_count", experiment, max_shots=..., max_samples=...)`, soumission asynchrone. Elle concorde avec l'adaptateur.
- L'appliance Qaptiva (24 To de RAM, 16 GPU A30, file interne) et Qaptiva-HPC sur Irène (`qat.qpus.DLinAlg`, etc.) n'y sont décrits que pour la simulation de portes. Rien n'y concerne le photonique.
- **La page ne dit rien** des règles de décompte des heures pour les émulateurs, ni de la route, du bruit ou des quotas de `QuandelaSimQPU`. L'existence de ce simulateur ne repose que sur l'inventaire de la passerelle : à confirmer par découverte ou auprès du support avant de s'en servir.

## Quand s'en servir

- **Valider la chaîne de bout en bout** (conteneur `ccc-quantum`, `MyQLMHelper`, sérialisation, soumission, récupération, décodage) sans consommer de tirs QPU.
- **Vérifier la conversion** : le circuit et l'état d'entrée tels que la passerelle les reçoit doivent redonner, avec `probs`, la distribution calculée localement (références Fock, exports Perceval). Un écart signale un problème de conversion ou de version (Perceval 1.2.x au TGCC contre 1.3.0 en local), pas un effet matériel.
- **Avoir une référence côté fournisseur** pour les circuits P40 ou les pilotes à seuil, à comparer à `src/photonic_balanced_partitioning/hardware/lucy_threshold.py`.
- **Disposer de calcul** pour des simulations trop lourdes en local, après autorisation.

## Ce qu'il ne fait pas

- Il ne certifie ni la machine, ni la calibration du jour, ni les modes réellement connectés. Une concordance avec le simulateur ne prouve rien sur Bellatrix ; il ne remplace pas une mesure.
- Pour qu'une comparaison soit loyale, on la fait **à budget et conditions égaux** (`AGENTS.md`). Le multiphoton admis par le simulateur et la détection non annoncée peuvent rendre ses distributions incomparables avec celles de la QPU à seuil.
- Enregistrer comme pour tout run : dossier neuf, versions du conteneur, hash du plan, identifiant du job, données brutes intactes.

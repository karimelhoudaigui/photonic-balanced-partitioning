# Article de référence — 2 décembre 2026

Le manuscrit réécrit en anglais est **[main.pdf](main.pdf)** (20 pages).
La source **[main.tex](main.tex)** inclut `sections/`, `appendices/`,
`tables/`, `figures/` et `references.bib`. Ces éléments sont tous versionnés.

*Collision Certificates and Resource Accounting in Photonic Graph Bisection*

| Ce que l'article établit | Preuves et données |
| --- | --- |
| Une borne de remplacement classique sous une hypothèse précise de densité | [P33](../theory/phase3_density_certificate.md), preuve dans l'article, famille de saturation et contre-exemple |
| L'optimum du nombre de photons dépend du coût par tentative ou par photon | [P37](../theory/phase3_loss_source_selection.md), calculs exacts archivés |
| Aucun bénéfice d'optimisation démontré sur les instances et budgets testés | [756 trajectoires E05b réconciliées](../results/validated/recovery_2026-11-24/), tous les contrôles conservés |
| Trois acquisitions matérielles de Laurent sur TGCC | Section 6.1, compteurs complets, intervalles de Wilson et [relevés archivés](../research/local_lab/certificate040/lucy_audit/PROVENANCE.json) |
| Un protocole P40 adapté aux détecteurs à seuil | Section 6.2, rapports de coïncidences et [vérification locale](../docs/P40_REPRODUCTION.md). Acquisition QPU à réaliser. |

Les preuves complémentaires figurent dans les annexes A et B. Le supplément
de reproductibilité en annexe C donne les identifiants d'acquisition, les
sources des données et les corrections historiques.

Le résultat négatif porte sur les expériences rapportées. L'article ne démontre
pas un avantage quantique. L'originalité de la composition complète de la borne
reste à établir : [évaluation de publication](../reports/PUBLICATION_READINESS.md).
Les métadonnées d'auteurs sont encore à finaliser avant diffusion académique.

Empreinte SHA-256 du PDF du 2 décembre 2026
`e56dbbc471377ed9fa24c0c2f75ca3d8f482c4e785e85051f73e8a106f6b2221`.

Depuis la racine :

```sh
.venv/bin/python scripts/build_publication.py --check
make paper TECTONIC=/chemin/vers/tectonic
```

Le journal et les reçus de la livraison du 24 novembre sont dans
[reports/recovery_2026-11-24/](../reports/recovery_2026-11-24/).
L'ancien manuscrit aux claims retirés reste dans l'historique Git `6154b46`.

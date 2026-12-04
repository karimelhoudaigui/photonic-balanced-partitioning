# Étude du multiplexage — sortie de scripts/lucy_multiplex_study.py

Créé 2026-12-04T01:22:19.396773+00:00. Hors ligne.

## Ajustement sur SJob105597 (identity 0,2 + HOM 5,7)

| classe | observé | attendu |
|---|---|---|
| singles identity (0, 2) | 464 | 465.0 |
| singles HOM (5, 7) | 496 | 495.6 |
| two-click identity 0+2 | 8 | 7.0 |
| two-click HOM 5+7 | 1 | 0.9 |
| two-click cross-block | 31 | 31.0 |
| other patterns (3+ clicks, bunched HOM unseen as 2) | 0 | 0.5 |

Efficacités ajustées : d0 = 0.0249, d2 = 0.0357, d5 = 0.0326, d7 = 0.0310 ; x_HOM = 0.77, IC 95 % (profil) [0.00, 0.98], LLR(x = 0) = 1.69. Déclaré : {'Clock (MHz)': 5, 'HOM (%)': 91.02, 'Transmittance (%)': 3.09, 'g2 (%)': 1.89}.

## Bilan par événement fournisseur (identity partout, η = 0.0309)

| blocs B | photons | événements / impulsion (× B=1) | 2 clics dans un bloc donné | somme sur les blocs | 2 clics entre blocs | ≥ 3 clics |
|---|---|---|---|---|---|---|
| 1 | 2 | 1.00 | 0.0157 | 0.0157 | 0.0000 | 0.00000 |
| 2 | 4 | 1.94 | 0.0081 | 0.0162 | 0.0304 | 0.00098 |
| 3 | 6 | 2.82 | 0.0056 | 0.0167 | 0.0589 | 0.00320 |
| 6 | 12 | 5.16 | 0.0030 | 0.0183 | 0.1334 | 0.01677 |

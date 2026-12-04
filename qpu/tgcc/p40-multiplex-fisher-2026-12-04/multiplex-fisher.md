# Fisher : campagne P40 multiplexée contre plan actuel

Créé 2026-12-04T01:34:56.124892+00:00. Hors ligne ; mêmes hypothèses que le budget P40.

Contrôle (un bloc) : {'sigma_x_calibration_power_summary': 0.04176170652523577, 'sigma_x_calibration_this_script': 0.04176171329456835, 'sep_r1_5_power_summary': 5.387594368405033, 'sep_r1_5_this_script': np.float64(5.38759436840503)}

## η = 0.0282

| plan | jobs | tirs | σ(x) calib | σ(x) global | sép. r=1/3 | sép. r=1/5 | σ_q préd. r=1/5 | écart min. r=1/5 | C2 r=1/3 | C2 r=1/5 |
|---|---|---|---|---|---|---|---|---|---|---|
| single_block_recommended | 20 | 56000 | 0.042 | 0.033 | 10.0 σ | 5.4 σ | 0.009 | 0.090 | 84 | 226 |
| multiplex3_no_identity | 7 | 56000 | 0.038 | 0.030 | 11.8 σ | 5.7 σ | 0.008 | 0.084 | 118 | 255 |
| multiplex3_with_identity | 7 | 56000 | 0.038 | 0.030 | 11.8 σ | 4.9 σ | 0.008 | 0.097 | 118 | 190 |
| multiplex3_no_identity_x_per_block | 7 | 56000 | 0.053/0.075/0.075 | 0.047/0.061/0.050 | 11.8 σ | 5.7 σ | 0.008 | 0.085 | 118 | 255 |

## η = 0.0125

| plan | jobs | tirs | σ(x) calib | σ(x) global | sép. r=1/3 | sép. r=1/5 | σ_q préd. r=1/5 | écart min. r=1/5 | C2 r=1/3 | C2 r=1/5 |
|---|---|---|---|---|---|---|---|---|---|---|
| single_block_recommended | 20 | 56000 | 0.063 | 0.051 | 6.6 σ | 3.6 σ | 0.014 | 0.135 | 37 | 99 |
| multiplex3_no_identity | 7 | 56000 | 0.058 | 0.046 | 7.7 σ | 3.7 σ | 0.012 | 0.129 | 51 | 109 |
| multiplex3_with_identity | 7 | 56000 | 0.058 | 0.046 | 7.7 σ | 3.2 σ | 0.012 | 0.148 | 50 | 81 |
| multiplex3_no_identity_x_per_block | 7 | 56000 | 0.082/0.116/0.116 | 0.073/0.094/0.077 | 7.7 σ | 3.7 σ | 0.013 | 0.130 | 51 | 109 |


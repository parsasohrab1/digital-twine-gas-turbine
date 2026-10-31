# Gas turbine NOx: fixed conformal vs ACI (measured by src/gt_aci_study.py)

Split fit/cal/test = 5187/2224/29322; nominal 0.90.

| Model and method | Coverage | Median width | 2012 | 2013 | 2014 | 2015 |
|---|---|---|---|---|---|---|
| ridge, fixed | 0.861 | 22.0 | 0.915 | 0.803 | 0.895 | 0.829 |
| ridge, ACI g = 0.001 | 0.898 | 21.0 | 0.897 | 0.902 | 0.906 | 0.888 |
| ridge, ACI g = 0.005 | 0.900 | 20.4 | 0.898 | 0.902 | 0.899 | 0.899 |
| ridge, ACI g = 0.02 | 0.900 | 18.0 | 0.900 | 0.900 | 0.900 | 0.900 |
| boosting, fixed | 0.526 | 12.9 | 0.811 | 0.631 | 0.377 | 0.272 |
| boosting, ACI g = 0.001 | 0.897 | 23.8 | 0.895 | 0.897 | 0.905 | 0.892 |
| boosting, ACI g = 0.005 | 0.899 | 21.8 | 0.899 | 0.899 | 0.901 | 0.898 |
| boosting, ACI g = 0.02 | 0.900 | 21.2 | 0.900 | 0.899 | 0.901 | 0.899 |

RMSE (mg/m3): ridge: fit 5.43, calibration 11.42, test 9.40; boosting: fit 2.97, calibration 4.82, test 9.19

## Label-share sweep (ACI, g = 0.005; labels revealed at random with share p)

| Model | p | coverage mean (min-max over seeds) | coverage 2015 | median width | share infinite |
|---|---|---|---|---|---|
| ridge | 1.0 | 0.900 (0.900-0.900) | 0.899 | 20.4 | 0.000 |
| ridge | 0.2 | 0.900 (0.895-0.904) | 0.892 | 21.2 | 0.000 |
| ridge | 0.05 | 0.899 (0.889-0.912) | 0.879 | 22.8 | 0.000 |
| ridge | 0.01 | 0.885 (0.858-0.908) | 0.866 | 23.9 | 0.000 |
| boosting | 1.0 | 0.899 (0.899-0.899) | 0.898 | 21.8 | 0.002 |
| boosting | 0.2 | 0.898 (0.891-0.901) | 0.894 | 23.5 | 0.001 |
| boosting | 0.05 | 0.886 (0.876-0.896) | 0.876 | 24.3 | 0.000 |
| boosting | 0.01 | 0.834 (0.792-0.880) | 0.842 | 22.8 | 0.000 |

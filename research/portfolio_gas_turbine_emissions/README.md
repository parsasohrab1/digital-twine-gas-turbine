# Gas turbine measured emissions soft sensors — 2026-12-28

Official UCI dataset 551, Gas Turbine CO and NOx Emission Data Set: https://archive.ics.uci.edu/dataset/551/gas+turbine+co+and+nox+emission+data+set. All five official CSVs downloaded and SHA-256 checked, 36,733 measurements. Attribute UCI and its cited original authors.
```sh
mkdir -p research-data/portfolio-gas-turbine/official
curl -fL 'https://archive.ics.uci.edu/static/public/551/gas+turbine+co+and+nox+emission+data+set.zip' -o research-data/portfolio-gas-turbine/source.zip
unzip -o research-data/portfolio-gas-turbine/source.zip -d research-data/portfolio-gas-turbine/official
python -m pip install numpy==2.3.5 pandas==2.2.3 scikit-learn==1.8.0 joblib
python research/portfolio_gas_turbine_emissions/run.py research-data/portfolio-gas-turbine/official --out research-data/portfolio-gas-turbine/model_outputs
```
Three candidates for each emission target, trained using 2011–2012, selected on 2013, refit on 2011–2013, calibrated in 2014, tested on 2015 (7,384 rows). All nine sensor inputs are contemporaneous; exclude both target measurements. No within-year timestamps are inferred. Fitted weights and raw files remain local/reproducible, not Git artifacts.

CO: ExtraTrees chosen on validation; test MAE 0.876 mg/m³ vs 1.690 median baseline, R² 0.575, empirical coverage 96.14% at nominal 95%.
NOx: ExtraTrees chosen on validation, but test MAE 12.282 mg/m³ vs 11.372 median, R² -0.466, coverage 83.23%. **Reject as deployment candidate.** No post-hoc switching based on test. Next step: new independent data, drift detection, robust calibration, and operational validation.

This soft-sensor experiment is not a forecast, emissions compliance assessment, fault prediction, remaining useful life, digital twin convergence or a TRL-5 validation. A field historian with fault/maintenance records and integration tests remain required.

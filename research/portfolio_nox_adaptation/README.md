# NOx temporal-drift remediation

Follow-up to research/portfolio_gas_turbine_emissions. UCI 551 official gas turbine measured data (five yearly CSVs, 36,733 observations; original SHA-256 checked, DOI/source https://archive.ics.uci.edu/dataset/551/gas+turbine+co+and+nox+emission+data+set). Use the official archive and prior module download instructions.
```sh
python -m pip install pandas==2.2.3 numpy==2.3.5 scikit-learn==1.8.0 joblib
python research/portfolio_nox_adaptation/run.py research-data/portfolio-gas-turbine/official research-data/portfolio-gas-turbine/nox_adaptation
```
Five model strategies, including recency-weighted and most-recent-year fitting. Select by mean chronological-validation MAE on 2013 and 2014 only; then refit through 2014. Selected recent-only histogram gradient boosting, 2015 retrospective MAE 7.083 mg/m³ vs 12.282 prior model and 8.184 most-recent-year median; R² 0.305. Bias +4.952 mg/m³ remains. The earlier fit had less recent training data, so comparative gain reflects both adaptation and updated labels, not algorithm-only superiority. Other candidates reported without switching after inspection. 2015 was previously inspected, so this is not fresh independent confirmation. Further independent year/site, drift monitoring, calibration and operational tests are required. No forecast, regulatory compliance, RUL or TRL-5 inference.

Repository placement: unmodified CC BY 4.0 official archive at `data/uci551.zip` beside this README, SHA-256 55fdb1acc25f05bd9c77aac285c424e9154ffb0dbf1bbadb56b69a1142231295. Cite: Gas Turbine CO and NOx Emission Data Set (2019), UCI Machine Learning Repository, https://doi.org/10.24432/C5WC95; license https://creativecommons.org/licenses/by/4.0/. Extract the archive to the data folder passed to the runner. Selected research weights at `models/recent_only_hgb.joblib`; all other candidates regenerated locally. Verify hashes before loading trusted joblib files.

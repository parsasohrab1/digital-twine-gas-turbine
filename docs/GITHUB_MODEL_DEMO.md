# GitHub Actions: model inference demo

Open **Actions → SGT400 - Model inference and validation → Run workflow**,
select the main branch and model `uci`, then click **Run workflow**.
Open the new run and the **Model - uci** job. Expand **Run actual model
inference and acceptance gates**; the summary and downloadable JSON
artifact contain newly calculated metrics and the Git revision and model
SHA-256.

This step loads the shipped model and runs inference against the last 40%
of source rows of the historical UCI Gas Turbine CO and NOx Emission data
(2011–2015, DOI 10.24432/C5159Q). This is a previously inspected holdout,
not an independent SGT400 field validation. The emissions predictions
require previous measured emissions; CO additionally uses measured TEY.
The model is not retrained during the demo; failure of a threshold returns
a nonzero exit code. No industrial command is issued.

Other choices:
- `rtm`: deployed ONNX inference, temporal project-generated holdout;
  not field telemetry.
- `rul`: NASA C-MAPSS bundle schema-only inference; raw trajectories are
  not committed, so this is not a new accuracy validation.
- `vibration`: shipped ONNX and hybrid sample-window inference plus
  previously measured benchmark checks, synthetic project data.
- `rto`: offline next-step dynamics and constrained policy evaluation,
  synthetic project data; not authorization to change turbine controls.
- `all`: run all five jobs. Push and pull-request events also run all five.

For the software demo, also show the **Python CI Pipeline** and **CI/CD
Pipeline** for the same commit. A skipped publish step on pull requests
does not prove that a container was published. The existing security scan
is report-only; its success does not certify zero vulnerabilities.

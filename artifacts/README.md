# Model artifacts

Trained model binaries and scalers used by backend inference live here. These are generated/binary assets, not application source code. Candidate model versions are grouped under `candidates/`.


## Vibration forecasting bundle

- farid_kaki_vibration_transformer.onnx: sequence model; expects one 60 x 6 normalized sensor window.
- scaler_mean.npy and scaler_scale.npy: six-feature input normalization parameters for that Transformer.
- vibration_hybrid_regressor.joblib: calibrated HistGradientBoosting regressor consuming the Transformer output and past-vibration lag/rolling features.
- The matching schema and inference code live in backend/ml/vibration_features.py and backend/ml/vibration_predictor.py.

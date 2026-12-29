# backend/routes/prediction_routes.py
import logging
from flask import Blueprint, jsonify, current_app
from backend.core.auth import require_auth

prediction_bp = Blueprint("prediction_routes", __name__)


# Helper function to handle common prediction errors
def handle_prediction_errors(e, endpoint_name):
    logging.error(f"Error in {endpoint_name}: {e}")
    if isinstance(e, (ConnectionError, RuntimeError)):
        return jsonify({"error": f"Service error: {e}"}), 503
    elif isinstance(e, (ValueError, KeyError)):
        return jsonify({"error": f"Invalid data for prediction: {e}"}), 400
    else:
        return jsonify(
            {"error": "An internal server error occurred during prediction"}
        ), 500


@prediction_bp.route("/predict_vibration", methods=["GET"])
@require_auth
def predict_vibration():
    try:
        vibration_predictor = current_app.config.get("VIBRATION_PREDICTOR")
        if vibration_predictor is not None:
            results = vibration_predictor.predict_all()
        else:
            from backend.core import config
            from backend.ml.vibration_predictor import VibrationPredictor

            predictor = VibrationPredictor(
                db_config=current_app.config["DB_CONFIG"],
                model_path=config.VIBRATION_TRANSFORMER_MODEL_PATH,
                scaler_mean_path=config.VIBRATION_SCALER_MEAN_PATH,
                scaler_scale_path=config.VIBRATION_SCALER_SCALE_PATH,
                window_size=config.VIBRATION_WINDOW_SIZE,
                hybrid_model_path=config.VIBRATION_HYBRID_MODEL_PATH,
            )
            try:
                latest = predictor.predict_latest()
                results = [latest] if latest is not None else []
            finally:
                predictor.close()
        return (
            jsonify(results)
            if results
            else (jsonify({"message": "No predictions available"}), 404)
        )
    except Exception as e:
        return handle_prediction_errors(e, "/predict_vibration")


@prediction_bp.route("/predict_dart", methods=["GET"])
@require_auth
def predict_dart():
    try:
        dart_predictor = current_app.config.get("DART_PREDICTOR")
        if dart_predictor is None:
            from backend.ml.onnx_predictor import ONNXPredictor, DART_MODEL_FEATURES
            dart_predictor = ONNXPredictor(
                "artifacts/dart_model.onnx", current_app.config["DB_CONFIG"]
            )
            if dart_predictor.expected_features != len(DART_MODEL_FEATURES):
                # The bundled artifact lacks an authenticated feature-order contract.
                # Never truncate/reorder sensor inputs to force a prediction.
                dart_predictor.db.close()
                return jsonify({
                    "code": "MODEL_CONTRACT_MISMATCH",
                    "message": "DART prediction unavailable: model input contract does not match configured features.",
                    "expected_features": dart_predictor.expected_features,
                    "configured_features": len(DART_MODEL_FEATURES),
                }), 503
        try:
            predicted_values = dart_predictor.predict_all_values()
        finally:
            if getattr(dart_predictor, "db", None) is not None:
                dart_predictor.db.close()
        if predicted_values is None or len(predicted_values) == 0:
            return jsonify({"message": "No predictions available"}), 404
        predictions_list = [
            {"Entry": idx + 1, "Predicted Value": float(value)}
            for idx, value in enumerate(predicted_values)
        ]
        return jsonify({"Dart Predictions": predictions_list})
    except Exception as e:
        return handle_prediction_errors(e, "/predict_dart")


@prediction_bp.route("/predict_status", methods=["GET"])
@require_auth
def predict_status():
    try:
        status_predictor = current_app.config.get("STATUS_PREDICTOR")
        if status_predictor is None:
            from backend.ml.status_predictor import CompressorStatusPredictor
            status_predictor = CompressorStatusPredictor(
                current_app.config["DB_CONFIG"],
                "artifacts/compressor_status_prediction_model.onnx",
            )
        prediction = status_predictor.predict()
        if prediction is None:
            return jsonify({"error": "Prediction failed or no data available"}), 404
        return jsonify({"Predicted Status": prediction})
    except Exception as e:
        return handle_prediction_errors(e, "/predict_status")

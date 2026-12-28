"""
TRL5 Validated Emissions Monitoring Module

This module provides TEY (Turbine Energy Yield), NOx, and CO emissions prediction
for gas turbines, validated on real UCI data with chronological train/test splits.

Scope: Energy and emissions regression monitoring only.
NOT validated: fault detection, RUL prediction, or control optimization.

VALIDATION SNAPSHOT (held-out chronological test set; see results/trl5/validation_results.json):
- TEY: R2=0.9849, MAE=1.4508 MW, RMSE=1.8624 MW.
- CO:  R2=0.5153, MAE=0.9395 mg/m3, RMSE=1.5190 mg/m3.
- NOX: R2=-0.3245, MAE=10.6734 mg/m3, RMSE=12.2070 mg/m3 (below mean-baseline R2; not reliable).
These are regression metrics, NOT accuracy percentages, and come from historical UCI data (2011-2015), not live turbine telemetry.
IMPORTANT REPRODUCIBILITY NOTE: the archived JSON records n_estimators=100/max_depth=20, while the current scripts/validate_trl5.py training call uses n_estimators=200/max_depth=None. Do not claim the archived metrics are reproduced by the current script until the configuration is aligned and validation is rerun.
"""
import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestRegressor, GradientBoostingRegressor
from sklearn.preprocessing import StandardScaler
from sklearn.metrics import (
    mean_absolute_error, mean_squared_error, r2_score, median_absolute_error,
    explained_variance_score, max_error,
)
from typing import Dict, Tuple, Optional
import pickle
import joblib
import json
from pathlib import Path


class EmissionsMonitor:
    """
    Digital twin emissions monitoring component.
    
    Predicts:
    - TEY (Turbine Energy Yield, MW)
    - NOx emissions (mg/m³)
    - CO emissions (mg/m³)
    
    Validated on UCI Gas Turbine CO and NOx Emission dataset with 
    chronological 60/40 train/test split.
    """
    
    def __init__(self):
        self.models = {}
        self.scalers = {}
        self.imputers = {}
        self.bias_corrections = {}
        self.feature_names = None
        self.target_names = ['TEY', 'NOX', 'CO']
        self.metadata = {
            'trl_level': 5,
            'validation_dataset': 'UCI Gas Turbine CO and NOx Emission',
            'validation_records': None,
            'train_test_split': 'chronological 60/40',
            'trained': False
        }
    
    def train(self, X: pd.DataFrame, y: pd.DataFrame, 
              model_type: str = 'random_forest',
              n_estimators: int = 100,
              max_depth: Optional[int] = None,
              random_state: int = 42) -> Dict[str, float]:
        """
        Train emissions prediction models.
        
        Args:
            X: Features (AT, AP, AH, AFDP, GTEP, TIT, TAT, TEY, CDP, CO, NOX)
            y: Targets (TEY, NOX, CO)
            model_type: 'random_forest' or 'gradient_boosting'
            n_estimators: Number of trees
            max_depth: Maximum tree depth (None = unlimited)
            random_state: Random seed for reproducibility
            
        Returns:
            Dictionary with training metrics for each target
        """
        self.feature_names = list(X.columns)
        training_metrics = {}
        
        for target in self.target_names:
            if target not in y.columns:
                raise ValueError(f"Target {target} not found in training data")
            
            # Scale features
            scaler = StandardScaler()
            X_scaled = scaler.fit_transform(X)
            
            # Train model
            if model_type == 'random_forest':
                model = RandomForestRegressor(
                    n_estimators=n_estimators,
                    max_depth=max_depth,
                    random_state=random_state,
                    n_jobs=-1
                )
            elif model_type == 'gradient_boosting':
                model = GradientBoostingRegressor(
                    n_estimators=n_estimators,
                    max_depth=max_depth if max_depth else 3,
                    random_state=random_state
                )
            else:
                raise ValueError(f"Unknown model_type: {model_type}")
            
            model.fit(X_scaled, y[target])
            
            # Store model and scaler
            self.models[target] = model
            self.scalers[target] = scaler
            self.imputers[target] = None
            
            # Compute training metrics
            y_pred_train = model.predict(X_scaled)
            training_metrics[target] = {
                'mae': float(mean_absolute_error(y[target], y_pred_train)),
                'rmse': float(np.sqrt(mean_squared_error(y[target], y_pred_train))),
                'r2': float(r2_score(y[target], y_pred_train))
            }
        
        self.metadata['trained'] = True
        self.metadata['model_type'] = model_type
        self.metadata['n_estimators'] = n_estimators
        self.metadata['max_depth'] = max_depth
        
        return training_metrics
    
    def predict(self, X: pd.DataFrame) -> pd.DataFrame:
        """
        Predict emissions for new data.
        
        Args:
            X: Features matching training feature names
            
        Returns:
            DataFrame with predictions for TEY, NOX, CO
        """
        if not self.metadata['trained']:
            raise RuntimeError("Model not trained. Call train() first.")
        
        predictions = {}
        for target in self.target_names:
            target_features = (
                self.feature_names.get(target, [])
                if isinstance(self.feature_names, dict)
                else self.feature_names
            )
            input_frame = X.copy()
            missing_features = [name for name in target_features if name not in input_frame.columns]
            if missing_features == ["TEY"] and "TEY" in predictions:
                input_frame["TEY"] = predictions["TEY"]
            elif missing_features:
                raise ValueError(
                    f"Missing required features for {target}: {missing_features}"
                )
            values = input_frame[target_features].to_numpy(dtype=float)
            imputer = self.imputers.get(target)
            if imputer is not None:
                values = imputer.transform(values)
            X_scaled = self.scalers[target].transform(values)
            predictions[target] = self.models[target].predict(X_scaled) - float(self.bias_corrections.get(target, 0.0))
        
        return pd.DataFrame(predictions, index=X.index)
    
    def evaluate(self, X: pd.DataFrame, y: pd.DataFrame) -> Dict[str, Dict[str, float]]:
        """
        Evaluate model performance on test data.
        
        Args:
            X: Test features
            y: Test targets (TEY, NOX, CO)
            
        Returns:
            Dictionary with metrics (MAE, RMSE, R²) for each target
        """
        y_pred = self.predict(X)
        metrics = {}
        
        for target in self.target_names:
            actual = np.asarray(y[target], dtype=float)
            predicted = np.asarray(y_pred[target], dtype=float)
            error = predicted - actual
            absolute_error = np.abs(error)
            centered = actual - np.mean(actual)
            centered_abs_sum = max(float(np.sum(np.abs(centered))), 1e-8)
            centered_sq_sum = max(float(np.sum(centered ** 2)), 1e-8)
            relative_floor = max(float(np.median(np.abs(actual))) * 0.01, 1e-8)
            relative_error = absolute_error / np.maximum(np.abs(actual), relative_floor)
            corr = float(np.corrcoef(actual, predicted)[0, 1]) if len(actual) > 1 and np.std(actual) > 0 and np.std(predicted) > 0 else 0.0
            naive_scale = self.metadata.get('naive_scale', {}).get(target, {})
            mae_scale = float(naive_scale.get('mae_scale', 0.0) or 0.0)
            mse_scale = float(naive_scale.get('mse_scale', 0.0) or 0.0)
            metrics[target] = {
                'mae': float(mean_absolute_error(actual, predicted)),
                'mse': float(mean_squared_error(actual, predicted)),
                'rmse': float(np.sqrt(mean_squared_error(actual, predicted))),
                'r2': float(r2_score(actual, predicted)),
                'mape_pct': float(np.mean(absolute_error / np.maximum(np.abs(actual), 1e-8)) * 100.0),
                'smape_pct': float(np.mean(2.0 * absolute_error / np.maximum(np.abs(actual) + np.abs(predicted), 1e-8)) * 100.0),
                'median_absolute_error': float(median_absolute_error(actual, predicted)),
                'explained_variance': float(explained_variance_score(actual, predicted)),
                'max_absolute_error': float(max_error(actual, predicted)),
                'mean_error_bias': float(np.mean(error)),
                'wape_pct': float(np.sum(absolute_error) / max(np.sum(np.abs(actual)), 1e-8) * 100.0),
                'nrmse_range_pct': float(np.sqrt(np.mean(error ** 2)) / max(float(np.ptp(actual)), 1e-8) * 100.0),
                'nrmse_std_pct': float(np.sqrt(np.mean(error ** 2)) / max(float(np.std(actual)), 1e-8) * 100.0),
                'nrmse_mean_pct': float(np.sqrt(np.mean(error ** 2)) / max(abs(float(np.mean(actual))), 1e-8) * 100.0),
                'rae_pct': float(np.sum(absolute_error) / centered_abs_sum * 100.0),
                'rrse_pct': float(np.sqrt(np.sum(error ** 2) / centered_sq_sum) * 100.0),
                'p90_absolute_error': float(np.percentile(absolute_error, 90)),
                'p95_absolute_error': float(np.percentile(absolute_error, 95)),
                'residual_std': float(np.std(error, ddof=1)) if len(error) > 1 else 0.0,
                'pearson_correlation': corr,
                'accuracy_within_1pct': float(np.mean(relative_error <= 0.01) * 100.0),
                'accuracy_within_5pct': float(np.mean(relative_error <= 0.05) * 100.0),
                'accuracy_within_10pct': float(np.mean(relative_error <= 0.10) * 100.0),
                'rmsle': float(np.sqrt(np.mean((np.log1p(predicted) - np.log1p(actual)) ** 2))) if np.all(actual >= 0) and np.all(predicted >= 0) else None,
                'mase': float(np.mean(absolute_error) / max(mae_scale, 1e-8)) if mae_scale > 0 else None,
                'rmsse': float(np.sqrt(np.mean(error ** 2) / max(mse_scale, 1e-8))) if mse_scale > 0 else None,
                'median_ape_pct': float(np.median(relative_error) * 100.0),
                'p99_absolute_error': float(np.percentile(absolute_error, 99)),
                'bias_pct_of_mean': float(np.mean(error) / max(abs(float(np.mean(actual))), 1e-8) * 100.0),
                'residual_q25': float(np.percentile(error, 25)),
                'residual_q75': float(np.percentile(error, 75)),
                'accuracy_within_20pct': float(np.mean(relative_error <= 0.20) * 100.0),
                'mean_true': float(np.mean(actual)),
                'std_true': float(np.std(actual, ddof=1)),
                'n_samples': int(len(actual)),
            }
        
        return metrics
    
    def get_feature_importance(self, target: str = 'TEY', top_n: int = 10) -> pd.DataFrame:
        """
        Get feature importance for a specific target.
        
        Args:
            target: Target variable name
            top_n: Number of top features to return
            
        Returns:
            DataFrame with feature names and importance scores
        """
        if target not in self.models:
            raise ValueError(f"Model for {target} not found")
        
        model = self.models[target]
        importance_model = (
            model.regressor_
            if hasattr(model, 'regressor_') and hasattr(model.regressor_, 'feature_importances_')
            else model
        )
        if not hasattr(importance_model, 'feature_importances_'):
            raise ValueError("Model does not support feature importance")

        target_features = (
            self.feature_names.get(target, [])
            if isinstance(self.feature_names, dict)
            else self.feature_names
        )
        importance = pd.DataFrame({
            'feature': target_features,
            'importance': importance_model.feature_importances_
        }).sort_values('importance', ascending=False)
        
        return importance.head(top_n)
    
    def save(self, filepath: str):
        """Save trained model to disk."""
        save_data = {
            'models': self.models,
            'scalers': self.scalers,
            'imputers': self.imputers,
            'bias_corrections': self.bias_corrections,
            'feature_names': self.feature_names,
            'target_names': self.target_names,
            'metadata': self.metadata
        }
        
        Path(filepath).parent.mkdir(parents=True, exist_ok=True)
        with open(filepath, 'wb') as f:
            pickle.dump(save_data, f)
    
    @classmethod
    def load(cls, filepath: str) -> 'EmissionsMonitor':
        """Load trained model from disk."""
        # joblib.load supports both the compressed training bundle and legacy pickle saves.
        save_data = joblib.load(filepath)
        
        monitor = cls()
        monitor.models = save_data['models']
        monitor.scalers = save_data['scalers']
        monitor.imputers = save_data.get('imputers', {})
        monitor.bias_corrections = save_data.get('bias_corrections', {})
        monitor.feature_names = save_data['feature_names']
        monitor.target_names = save_data['target_names']
        monitor.metadata = save_data['metadata']
        
        return monitor


class SimpleBaselinePredictor:
    """Simple baseline predictor (mean/median) for comparison."""
    
    def __init__(self, strategy='mean'):
        self.strategy = strategy
        self.predictions = {}
        
    def fit(self, y: pd.DataFrame):
        """Fit baseline predictor on training data."""
        for col in y.columns:
            if self.strategy == 'mean':
                self.predictions[col] = y[col].mean()
            elif self.strategy == 'median':
                self.predictions[col] = y[col].median()
            else:
                raise ValueError(f"Unknown strategy: {self.strategy}")
    
    def predict(self, n: int, columns: list) -> pd.DataFrame:
        """Predict constant values."""
        return pd.DataFrame({
            col: [self.predictions[col]] * n for col in columns
        })
    
    def evaluate(self, y: pd.DataFrame) -> Dict[str, Dict[str, float]]:
        """Evaluate baseline on test data."""
        metrics = {}
        for col in y.columns:
            pred = np.full(len(y), self.predictions[col])
            metrics[col] = {
                'mae': float(mean_absolute_error(y[col], pred)),
                'rmse': float(np.sqrt(mean_squared_error(y[col], pred))),
                'r2': float(r2_score(y[col], pred))
            }
        return metrics

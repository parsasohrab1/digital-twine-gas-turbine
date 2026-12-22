"""
Unit tests for TRL5 validated emissions monitoring module.

Tests cover:
- Training and prediction pipeline
- Model persistence (save/load)
- Error handling
- Baseline comparisons
- Feature importance
"""
import pytest
import numpy as np
import pandas as pd
import tempfile
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).parent.parent))

from backend.ml.emissions_monitor import EmissionsMonitor, SimpleBaselinePredictor


@pytest.fixture
def synthetic_data():
    """Generate synthetic gas turbine data for testing."""
    np.random.seed(42)
    n = 1000
    
    # Features
    data = {
        'AT': np.random.uniform(0, 40, n),      # Ambient temp
        'AP': np.random.uniform(990, 1030, n),  # Ambient pressure
        'AH': np.random.uniform(20, 100, n),    # Humidity
        'AFDP': np.random.uniform(0, 10, n),    # Filter pressure
        'GTEP': np.random.uniform(15, 25, n),   # Exhaust pressure
        'TIT': np.random.uniform(1000, 1200, n), # Inlet temp
        'TAT': np.random.uniform(500, 600, n),   # After temp
        'CDP': np.random.uniform(8, 12, n),      # Discharge pressure
    }
    
    df = pd.DataFrame(data)
    
    # Synthetic targets (linear relationships + noise)
    df['TEY'] = (
        130 + 0.5 * df['TIT'] - 2 * df['AT'] + 
        np.random.normal(0, 5, n)
    )
    df['NOX'] = (
        50 + 0.03 * df['TIT'] + 0.2 * df['TAT'] + 
        np.random.normal(0, 10, n)
    )
    df['CO'] = (
        2 + 0.001 * df['TIT'] + np.random.exponential(1, n)
    )
    
    return df


@pytest.fixture
def train_test_data(synthetic_data):
    """Split synthetic data into train/test."""
    split = int(len(synthetic_data) * 0.7)
    train_df = synthetic_data.iloc[:split].copy()
    test_df = synthetic_data.iloc[split:].copy()
    
    targets = ['TEY', 'NOX', 'CO']
    feature_cols = [c for c in synthetic_data.columns if c not in targets]
    
    X_train = train_df[feature_cols]
    y_train = train_df[targets]
    X_test = test_df[feature_cols]
    y_test = test_df[targets]
    
    return X_train, y_train, X_test, y_test


class TestEmissionsMonitor:
    """Test suite for EmissionsMonitor."""
    
    def test_initialization(self):
        """Test that monitor initializes with correct defaults."""
        monitor = EmissionsMonitor()
        assert monitor.metadata['trl_level'] == 5
        assert monitor.metadata['trained'] == False
        assert monitor.target_names == ['TEY', 'NOX', 'CO']
        assert len(monitor.models) == 0
    
    def test_train_random_forest(self, train_test_data):
        """Test training with random forest."""
        X_train, y_train, _, _ = train_test_data
        
        monitor = EmissionsMonitor()
        metrics = monitor.train(X_train, y_train, model_type='random_forest')
        
        assert monitor.metadata['trained'] == True
        assert monitor.metadata['model_type'] == 'random_forest'
        assert len(monitor.models) == 3
        assert len(monitor.scalers) == 3
        
        # Check metrics structure
        for target in ['TEY', 'NOX', 'CO']:
            assert target in metrics
            assert 'mae' in metrics[target]
            assert 'rmse' in metrics[target]
            assert 'r2' in metrics[target]
            assert metrics[target]['r2'] > 0.5  # Should fit synthetic data well
    
    def test_train_gradient_boosting(self, train_test_data):
        """Test training with gradient boosting."""
        X_train, y_train, _, _ = train_test_data
        
        monitor = EmissionsMonitor()
        metrics = monitor.train(
            X_train, y_train, 
            model_type='gradient_boosting',
            n_estimators=50
        )
        
        assert monitor.metadata['trained'] == True
        assert monitor.metadata['model_type'] == 'gradient_boosting'
        assert len(monitor.models) == 3
    
    def test_predict_before_training_raises_error(self, train_test_data):
        """Test that prediction fails before training."""
        X_train, _, _, _ = train_test_data
        
        monitor = EmissionsMonitor()
        with pytest.raises(RuntimeError, match="not trained"):
            monitor.predict(X_train)
    
    def test_predict_returns_correct_shape(self, train_test_data):
        """Test that predictions have correct shape and columns."""
        X_train, y_train, X_test, _ = train_test_data
        
        monitor = EmissionsMonitor()
        monitor.train(X_train, y_train)
        predictions = monitor.predict(X_test)
        
        assert isinstance(predictions, pd.DataFrame)
        assert predictions.shape == (len(X_test), 3)
        assert list(predictions.columns) == ['TEY', 'NOX', 'CO']
        assert not predictions.isnull().any().any()
    
    def test_evaluate(self, train_test_data):
        """Test evaluation on test set."""
        X_train, y_train, X_test, y_test = train_test_data
        
        monitor = EmissionsMonitor()
        monitor.train(X_train, y_train)
        metrics = monitor.evaluate(X_test, y_test)
        
        for target in ['TEY', 'NOX', 'CO']:
            assert target in metrics
            assert metrics[target]['mae'] > 0
            assert metrics[target]['rmse'] >= metrics[target]['mae']
            assert -1 <= metrics[target]['r2'] <= 1
            assert metrics[target]['mean_true'] > 0
            assert metrics[target]['std_true'] > 0
    
    def test_feature_importance(self, train_test_data):
        """Test feature importance extraction."""
        X_train, y_train, _, _ = train_test_data
        
        monitor = EmissionsMonitor()
        monitor.train(X_train, y_train)
        
        importance = monitor.get_feature_importance('TEY', top_n=5)
        
        assert isinstance(importance, pd.DataFrame)
        assert len(importance) == 5
        assert 'feature' in importance.columns
        assert 'importance' in importance.columns
        assert (importance['importance'] >= 0).all()
        assert (importance['importance'] <= 1).all()
    
    def test_save_and_load(self, train_test_data, tmp_path):
        """Test model persistence."""
        X_train, y_train, X_test, _ = train_test_data
        
        # Train and save
        monitor1 = EmissionsMonitor()
        monitor1.train(X_train, y_train)
        predictions1 = monitor1.predict(X_test)
        
        model_path = tmp_path / "test_monitor.pkl"
        monitor1.save(str(model_path))
        assert model_path.exists()
        
        # Load and verify
        monitor2 = EmissionsMonitor.load(str(model_path))
        predictions2 = monitor2.predict(X_test)
        
        assert monitor2.metadata['trained'] == True
        assert monitor2.feature_names == monitor1.feature_names
        pd.testing.assert_frame_equal(predictions1, predictions2)
    
    def test_invalid_model_type_raises_error(self, train_test_data):
        """Test that invalid model type raises error."""
        X_train, y_train, _, _ = train_test_data
        
        monitor = EmissionsMonitor()
        with pytest.raises(ValueError, match="Unknown model_type"):
            monitor.train(X_train, y_train, model_type='invalid')
    
    def test_missing_target_raises_error(self, train_test_data):
        """Test that missing target raises error."""
        X_train, y_train, _, _ = train_test_data
        y_incomplete = y_train[['TEY', 'NOX']].copy()  # Missing CO
        
        monitor = EmissionsMonitor()
        with pytest.raises(ValueError, match="Target CO not found"):
            monitor.train(X_train, y_incomplete)
    
    def test_reproducibility_with_random_state(self, train_test_data):
        """Test that same random_state gives same results."""
        X_train, y_train, X_test, _ = train_test_data
        
        # Train two models with same seed
        monitor1 = EmissionsMonitor()
        monitor1.train(X_train, y_train, random_state=42)
        pred1 = monitor1.predict(X_test)
        
        monitor2 = EmissionsMonitor()
        monitor2.train(X_train, y_train, random_state=42)
        pred2 = monitor2.predict(X_test)
        
        pd.testing.assert_frame_equal(pred1, pred2)
    
    def test_model_generalizes_to_test_data(self, train_test_data):
        """Test that model performance is reasonable on test set."""
        X_train, y_train, X_test, y_test = train_test_data
        
        monitor = EmissionsMonitor()
        train_metrics = monitor.train(X_train, y_train)
        test_metrics = monitor.evaluate(X_test, y_test)
        
        # Test performance should not degrade drastically
        # Note: Some targets may be hard to predict, so we allow R² > -0.5
        for target in ['TEY', 'NOX', 'CO']:
            # R² on test should not be catastrophically bad
            assert test_metrics[target]['r2'] > -0.5
            r2_drop = train_metrics[target]['r2'] - test_metrics[target]['r2']
            assert r2_drop < 1.0  # No catastrophic overfitting


class TestSimpleBaselinePredictor:
    """Test suite for baseline predictor."""
    
    def test_mean_baseline(self, train_test_data):
        """Test mean baseline predictor."""
        _, y_train, _, y_test = train_test_data
        
        baseline = SimpleBaselinePredictor(strategy='mean')
        baseline.fit(y_train)
        
        for col in y_train.columns:
            assert baseline.predictions[col] == pytest.approx(y_train[col].mean())
        
        metrics = baseline.evaluate(y_test)
        assert len(metrics) == 3
        for target in metrics:
            assert metrics[target]['mae'] > 0
            assert metrics[target]['r2'] <= 0  # Baseline should have poor R²
    
    def test_median_baseline(self, train_test_data):
        """Test median baseline predictor."""
        _, y_train, _, y_test = train_test_data
        
        baseline = SimpleBaselinePredictor(strategy='median')
        baseline.fit(y_train)
        
        for col in y_train.columns:
            assert baseline.predictions[col] == pytest.approx(y_train[col].median())
    
    def test_invalid_strategy_raises_error(self, train_test_data):
        """Test that invalid strategy raises error."""
        _, y_train, _, _ = train_test_data
        
        baseline = SimpleBaselinePredictor(strategy='invalid')
        with pytest.raises(ValueError, match="Unknown strategy"):
            baseline.fit(y_train)


class TestDataQuality:
    """Test data quality checks for emissions monitoring."""
    
    def test_no_nan_in_predictions(self, train_test_data):
        """Test that predictions never contain NaN."""
        X_train, y_train, X_test, _ = train_test_data
        
        monitor = EmissionsMonitor()
        monitor.train(X_train, y_train)
        predictions = monitor.predict(X_test)
        
        assert not predictions.isnull().any().any()
    
    def test_predictions_in_reasonable_range(self, train_test_data):
        """Test that predictions are in physically reasonable ranges."""
        X_train, y_train, X_test, _ = train_test_data
        
        monitor = EmissionsMonitor()
        monitor.train(X_train, y_train)
        predictions = monitor.predict(X_test)
        
        # TEY should be positive and reasonable (MW)
        # Synthetic data may have wider range, so use generous bounds
        assert (predictions['TEY'] > 0).all()
        assert (predictions['TEY'] < 2000).all()
        
        # NOX should be positive (mg/m³)
        assert (predictions['NOX'] > 0).all()
        
        # CO should be positive (mg/m³)
        assert (predictions['CO'] > 0).all()


class TestIntegrationWorkflow:
    """Integration tests for complete workflow."""
    
    def test_end_to_end_workflow(self, train_test_data):
        """Test complete train-evaluate-save-load workflow."""
        X_train, y_train, X_test, y_test = train_test_data
        
        # Train
        monitor = EmissionsMonitor()
        train_metrics = monitor.train(X_train, y_train)
        assert monitor.metadata['trained'] == True
        
        # Evaluate (some targets may be difficult, accept R² > -0.5)
        test_metrics = monitor.evaluate(X_test, y_test)
        assert all(m['r2'] > -0.5 for m in test_metrics.values())
        
        # Save
        with tempfile.TemporaryDirectory() as tmpdir:
            save_path = Path(tmpdir) / "model.pkl"
            monitor.save(str(save_path))
            
            # Load and re-evaluate
            loaded_monitor = EmissionsMonitor.load(str(save_path))
            loaded_metrics = loaded_monitor.evaluate(X_test, y_test)
            
            # Metrics should match exactly
            for target in ['TEY', 'NOX', 'CO']:
                assert loaded_metrics[target]['mae'] == pytest.approx(
                    test_metrics[target]['mae'], rel=1e-6
                )
    
    def test_model_beats_baseline(self, train_test_data):
        """Test that trained model outperforms baseline on at least one metric."""
        X_train, y_train, X_test, y_test = train_test_data
        
        # Baseline
        baseline = SimpleBaselinePredictor(strategy='mean')
        baseline.fit(y_train)
        baseline_metrics = baseline.evaluate(y_test)
        
        # Model
        monitor = EmissionsMonitor()
        monitor.train(X_train, y_train, n_estimators=50)
        model_metrics = monitor.evaluate(X_test, y_test)
        
        # Model should beat baseline on at least one target (MAE or R²)
        beats_on_mae = sum(
            model_metrics[t]['mae'] < baseline_metrics[t]['mae'] 
            for t in ['TEY', 'NOX', 'CO']
        )
        beats_on_r2 = sum(
            model_metrics[t]['r2'] > baseline_metrics[t]['r2'] 
            for t in ['TEY', 'NOX', 'CO']
        )
        
        # Should beat baseline on at least 2 out of 3 targets
        assert beats_on_mae >= 2 or beats_on_r2 >= 2


if __name__ == "__main__":
    pytest.main([__file__, "-v"])

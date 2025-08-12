"""
IsolationForest-based anomaly detector for real-time metrics monitoring.

This module provides a wrapper around scikit-learn's IsolationForest to detect
anomalies in streaming metrics data using a rolling window approach.
"""

import numpy as np
import joblib
import os
from typing import Tuple, List
from sklearn.ensemble import IsolationForest
from sklearn.preprocessing import StandardScaler
import logging

logger = logging.getLogger(__name__)


class IsoForestDetector:
    """
    IsolationForest-based anomaly detector with rolling window support.
    
    Attributes:
        contamination (float): Expected proportion of anomalies in dataset
        window_size (int): Size of rolling window for detection
        random_state (int): Random seed for reproducibility
        model (IsolationForest): Trained isolation forest model
        scaler (StandardScaler): Feature scaler for normalization
        is_fitted (bool): Whether model has been trained
    """
    
    def __init__(self, contamination: float = 0.02, window_size: int = 20, random_state: int = 42):
        """
        Initialize the IsolationForest detector.
        
        Args:
            contamination: Expected proportion of anomalies (0.02 = 2%)
            window_size: Rolling window size for anomaly detection
            random_state: Random seed for reproducible results
        """
        self.contamination = contamination
        self.window_size = window_size
        self.random_state = random_state
        
        # Initialize model and scaler
        self.model = IsolationForest(
            contamination=contamination,
            random_state=random_state,
            n_estimators=100,
            max_samples='auto',
            bootstrap=False
        )
        self.scaler = StandardScaler()
        self.is_fitted = False
        
        # Create models directory if it doesn't exist
        os.makedirs('./models', exist_ok=True)
        
        logger.info(f"IsoForestDetector initialized with contamination={contamination}, window_size={window_size}")
    
    def fit(self, X: np.ndarray) -> None:
        """
        Fit the IsolationForest model on training data.
        
        Args:
            X: Training data shaped (n_samples, n_features)
               For single metric, n_features=1
        """
        if X.ndim == 1:
            X = X.reshape(-1, 1)
        
        logger.info(f"Fitting model on {X.shape[0]} samples with {X.shape[1]} features")
        
        # Scale features and fit model
        X_scaled = self.scaler.fit_transform(X)
        self.model.fit(X_scaled)
        self.is_fitted = True
        
        logger.info("Model fitted successfully")
    
    def is_anomaly(self, window: List[float]) -> Tuple[bool, float]:
        """
        Detect if the current window contains an anomaly.
        
        Args:
            window: List of metric values in rolling window
            
        Returns:
            Tuple of (is_anomaly: bool, anomaly_score: float)
            anomaly_score ranges from 0-1, where 1 is most anomalous
        """
        if len(window) != self.window_size:
            logger.warning(f"Window size {len(window)} != expected {self.window_size}")
        
        # If not fitted, fit on current window (bootstrap approach)
        if not self.is_fitted:
            self._bootstrap_fit(window)
        
        # Prepare data for prediction
        X = np.array(window).reshape(-1, 1)
        X_scaled = self.scaler.transform(X)
        
        # Get anomaly prediction and decision scores
        predictions = self.model.predict(X_scaled)
        decision_scores = self.model.decision_function(X_scaled)
        
        # Focus on the most recent value (last in window)
        is_anomaly_bool = predictions[-1] == -1
        raw_score = decision_scores[-1]
        
        # Convert decision function output to anomaly score (0-1 scale)
        # Lower decision_function values indicate anomalies
        anomaly_score = self._normalize_score(raw_score, decision_scores)
        
        logger.debug(f"Anomaly detection: is_anomaly={is_anomaly_bool}, score={anomaly_score:.3f}")
        
        return is_anomaly_bool, round(anomaly_score, 3)
    
    def _bootstrap_fit(self, window: List[float]) -> None:
        """
        Bootstrap model fitting using current window and synthetic normal data.
        
        Args:
            window: Current metric window for bootstrapping
        """
        logger.info("Bootstrapping model with current window")
        
        # Create synthetic normal data around window statistics
        window_array = np.array(window)
        mean_val = np.mean(window_array)
        std_val = np.std(window_array) if len(window) > 1 else mean_val * 0.1
        
        # Generate synthetic training data (normal distribution)
        synthetic_data = np.random.normal(mean_val, std_val, 200)
        
        # Add current window data
        training_data = np.concatenate([synthetic_data, window_array])
        
        # Fit model
        self.fit(training_data)
    
    def _normalize_score(self, raw_score: float, all_scores: np.ndarray) -> float:
        """
        Normalize raw decision function score to 0-1 anomaly score.
        
        Args:
            raw_score: Raw decision function score for target sample
            all_scores: All decision function scores in window
            
        Returns:
            Normalized anomaly score (0=normal, 1=most anomalous)
        """
        # Use percentile-based normalization
        min_score = np.min(all_scores)
        max_score = np.max(all_scores)
        
        if max_score == min_score:
            return 0.0
        
        # Invert because lower decision_function = more anomalous
        normalized = 1.0 - (raw_score - min_score) / (max_score - min_score)
        
        # Ensure score is in [0, 1] range
        return max(0.0, min(1.0, normalized))
    
    def save_model(self, filepath: str = './models/isoforest.joblib') -> None:
        """
        Save trained model and scaler to disk.
        
        Args:
            filepath: Path to save model file
        """
        if not self.is_fitted:
            raise ValueError("Cannot save unfitted model")
        
        model_data = {
            'model': self.model,
            'scaler': self.scaler,
            'contamination': self.contamination,
            'window_size': self.window_size,
            'random_state': self.random_state
        }
        
        joblib.dump(model_data, filepath)
        logger.info(f"Model saved to {filepath}")
    
    def load_model(self, filepath: str = './models/isoforest.joblib') -> None:
        """
        Load trained model and scaler from disk.
        
        Args:
            filepath: Path to model file
        """
        if not os.path.exists(filepath):
            logger.warning(f"Model file {filepath} not found")
            return
        
        model_data = joblib.load(filepath)
        
        self.model = model_data['model']
        self.scaler = model_data['scaler']
        self.contamination = model_data['contamination']
        self.window_size = model_data['window_size']
        self.random_state = model_data['random_state']
        self.is_fitted = True
        
        logger.info(f"Model loaded from {filepath}")


# Helper function for easy model creation
def create_detector(contamination: float = 0.02, window_size: int = 20) -> IsoForestDetector:
    """
    Create and return a configured IsoForestDetector instance.
    
    Args:
        contamination: Expected proportion of anomalies
        window_size: Rolling window size
        
    Returns:
        Configured IsoForestDetector instance
    """
    return IsoForestDetector(contamination=contamination, window_size=window_size)
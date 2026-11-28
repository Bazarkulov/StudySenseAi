"""Load trusted local artifacts only."""
import joblib
import sklearn
from src.feature_engineering import FEATURES
import numpy as np

def load_model(path):
    artifact = joblib.load(path)
    if artifact.get('sklearn_version') != sklearn.__version__:
        raise ValueError('Model version mismatch. Run python -m src.train_model with your installed version.')
    return artifact

def predict_concentration(artifact, features):
    return np.clip(artifact['model'].predict(features[FEATURES]),1,10)

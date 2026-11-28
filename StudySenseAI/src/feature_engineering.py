"""Identical feature construction at training and inference."""
import pandas as pd

NUMERIC = ['duration_minutes','noise_level','crowding_level','hour','day_of_week']
CATEGORICAL = ['time_period','location_type']
FEATURES = NUMERIC + CATEGORICAL

def add_datetime_features(df, datetime_column='session_start_datetime'):
    df = df.copy()
    dt = pd.to_datetime(df[datetime_column])
    df['hour'] = dt.dt.hour
    df['day_of_week'] = dt.dt.dayofweek
    df['is_weekend'] = (df.day_of_week >= 5).astype(int)
    df['time_period'] = pd.cut(df.hour, [-1,5,11,17,23], labels=['Night','Morning','Afternoon','Evening']).astype(str)
    return df

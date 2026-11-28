"""Hierarchical forecasts from past sessions only; no target used."""
import pandas as pd
import numpy as np
from src.feature_engineering import add_datetime_features

CONDITIONS = ['noise_level','crowding_level']
# Small groups shrink toward their broader group; weight = n/(n+k).
LEVELS = [(['location_type'], 20), (['location_type','time_period','is_weekend'], 20),
          (['location_id'], 12), (['location_id','time_period','is_weekend'], 8)]

def build_profiles(sessions):
    d = add_datetime_features(sessions)
    if d.empty:
        return {'global':[3.,3.], 'groups':[{} for _ in LEVELS]}
    groups = []
    for cols, _ in LEVELS:
        summary = d.groupby(cols, observed=True)[CONDITIONS].agg(['mean','count'])
        groups.append({(key if isinstance(key,tuple) else (key,)): (float(row[('noise_level','mean')]),float(row[('crowding_level','mean')]),int(row[('noise_level','count')])) for key,row in summary.iterrows()})
    return {'global':d[CONDITIONS].mean().tolist(), 'groups':groups}

def forecast_conditions(df, profiles, use_location=True, actual_profiles=None):
    d = add_datetime_features(df)
    result = []
    for row in d.to_dict('records'):
        est = np.array(profiles['global'], dtype=float)
        for i,(cols,k) in enumerate(LEVELS):
            if i>=2 and not use_location: continue
            key = tuple(row[c] for c in cols)
            rec = profiles['groups'][i].get(key)
            if rec:
                n = rec[2]; est = (n*np.array(rec[:2])+k*est)/(n+k)
        # Live mode: only actual observations can affect venue-specific estimates.
        if actual_profiles is not None:
            for i,(cols,k) in enumerate(LEVELS):
                key = tuple(row[c] for c in cols)
                rec = actual_profiles['groups'][i].get(key)
                if rec:
                    n = rec[2]; est = (n*np.array(rec[:2])+k*est)/(n+k)
        result.append(np.clip(est,1,5))
    if len(d):
        d[CONDITIONS] = np.array(result)
    else:
        for col in CONDITIONS: d[col] = pd.Series(dtype=float)
    return d

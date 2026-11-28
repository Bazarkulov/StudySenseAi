"""Validated data loading; synthetic and actual observations remain separate."""
from pathlib import Path
import pandas as pd
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = ROOT / 'data' / 'raw'
TYPES = ['Library', 'Study cafe', 'Cafe']
SESSION_COLS = ['session_id','location_id','session_start_datetime','duration_minutes','noise_level','crowding_level','concentration_score','notes']

def load_locations(path=DATA_DIR/'locations.csv'):
    df = pd.read_csv(path, dtype={'location_id':str}, keep_default_na=False)
    if df.location_id.duplicated().any() or df.location_id.eq('').any():
        raise ValueError('Location IDs must be unique and nonempty.')
    if not df.location_type.isin(TYPES).all():
        raise ValueError('Unknown location type.')
    for col, limit in [('latitude',90),('longitude',180)]:
        df[col] = pd.to_numeric(df[col], errors='raise')
        if not (np.isfinite(df[col]) & df[col].abs().le(limit)).all():
            raise ValueError(f'Invalid {col}.')
    return df

def load_campuses(path=DATA_DIR/'campuses.csv'):
    return pd.read_csv(path)

def load_mapping(path=DATA_DIR/'kakao_location_ids.csv'):
    df = pd.read_csv(path, dtype=str, keep_default_na=False)
    df = df[df.provider_place_id.ne('') & df.provider.str.lower().eq('kakao')]
    if df.provider_place_id.duplicated().any() or df.location_id.duplicated().any():
        raise ValueError('Duplicate Kakao mapping. Resolve manually.')
    return dict(zip(df.provider_place_id, df.location_id))

def validate_sessions(df, locations=None):
    df = df.copy()
    if not set(SESSION_COLS).issubset(df.columns):
        raise ValueError('Missing session columns.')
    if df.session_id.isna().any() or df.session_id.duplicated().any() or df.session_id.astype(str).str.strip().eq('').any():
        raise ValueError('Invalid or duplicate session IDs.')
    if df.location_id.isna().any() or df.location_id.astype(str).str.strip().eq('').any():
        raise ValueError('Missing location ID.')
    df['session_start_datetime'] = pd.to_datetime(df.session_start_datetime, errors='raise')
    if df.session_start_datetime.isna().any() or df.session_start_datetime.dt.tz is not None:
        raise ValueError('Use non-missing Korea local timestamps, without offset.')
    for col, lo, hi in [('duration_minutes',15,720),('noise_level',1,5),('crowding_level',1,5),('concentration_score',1,10)]:
        df[col] = pd.to_numeric(df[col], errors='raise')
        if not (df[col].between(lo,hi) & np.isfinite(df[col])).all():
            raise ValueError(f'Invalid {col}.')
        if col != 'concentration_score' and not (df[col] % 1 == 0).all():
            raise ValueError(f'{col} must be integral.')
    if locations is not None:
        df = df.merge(locations[['location_id','location_type']], on='location_id', how='left', validate='many_to_one')
    if 'location_type' not in df or not df.location_type.isin(TYPES).all():
        raise ValueError('Unknown location or category in study sessions.')
    return df.sort_values('session_start_datetime', kind='stable').reset_index(drop=True)

def load_sessions(path=DATA_DIR/'study_sessions.csv', locations=None):
    return validate_sessions(pd.read_csv(path), load_locations() if locations is None else locations)

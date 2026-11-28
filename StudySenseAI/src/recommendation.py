"""Rank feasible venues using a trained model, not just distance."""
import numpy as np
import pandas as pd
from src.profiles import build_profiles, forecast_conditions
from src.predict import predict_concentration

WEIGHTS=(.60,.25,.15)

def haversine(lat,lon,lat2,lon2):
    a,b=np.radians(lat),np.radians(np.asarray(lat2,dtype=float))
    dlat=b-a; dlon=np.radians(np.asarray(lon2,dtype=float)-lon)
    h=np.sin(dlat/2)**2+np.cos(a)*np.cos(b)*np.sin(dlon/2)**2
    return 6371.0088*2*np.arcsin(np.sqrt(np.clip(h,0,1)))

def rank_locations(candidates,artifact,lat,lon,radius_km,types,preferred_noise,preferred_crowding,duration,start,history,mode='demo'):
    if radius_km<=0: raise ValueError('Radius must be positive.')
    if len(candidates)==0: return pd.DataFrame()
    d=pd.DataFrame(candidates).copy(); d['distance_km']=haversine(lat,lon,d.latitude,d.longitude)
    d=d[d.location_type.isin(types)&d.distance_km.le(radius_km)].copy()
    if d.empty:return d
    d['duration_minutes']=duration; d['session_start_datetime']=pd.Timestamp(start)
    # Do not use future feedback (or any synthetic place-specific counts in live mode).
    h=history.copy()
    if not h.empty:
        h=h[pd.to_datetime(h.session_start_datetime)<pd.Timestamp(start)]
    is_demo=mode=='demo'
    if not is_demo and not h.empty:
        if 'notes' not in h or not h.notes.fillna('').eq('ACTUAL SELF-REPORTED').all():
            raise ValueError('Live venue histories must contain actual recorded observations only.')
    # Recompute demo profile as of planned time; real model's type priors are fixed at its training cutoff.
    if is_demo:
        profiles=build_profiles(h)
        d=forecast_conditions(d,profiles,use_location=True)
    elif artifact['source']=='actual_feedback' and not h.empty:
        d=forecast_conditions(d,build_profiles(h),use_location=True)
    else:
        d=forecast_conditions(d,artifact['profiles'],use_location=False,actual_profiles=build_profiles(h))
    d['predicted_concentration']=predict_concentration(artifact,d)
    d['noise_match']=(1-(d.noise_level-preferred_noise).abs()/4).clip(0,1)
    d['crowding_match']=(1-(d.crowding_level-preferred_crowding).abs()/4).clip(0,1)
    d['preference_score']=(d.noise_match+d.crowding_match)/2
    d['distance_score']=(1-d.distance_km/radius_km).clip(0,1)
    d['recommendation_score']=100*(WEIGHTS[0]*(d.predicted_concentration-1)/9+WEIGHTS[1]*d.preference_score+WEIGHTS[2]*d.distance_score)
    counts=h.groupby('location_id').size() if not h.empty else pd.Series(dtype=int)
    d['historical_sessions']=d.location_id.map(counts).fillna(0).astype(int)
    d['history_kind']='simulated' if is_demo else 'actual'
    return d.sort_values(['recommendation_score','distance_km','location_id'],ascending=[False,True,True]).reset_index(drop=True)

"""Train six regression candidates plus a naive baseline, with temporal holdout."""
import argparse
import json
from pathlib import Path
import joblib
import numpy as np
import pandas as pd
import sklearn
from sklearn.base import clone
from sklearn.compose import ColumnTransformer
from sklearn.preprocessing import OneHotEncoder, StandardScaler
from sklearn.pipeline import Pipeline
from sklearn.dummy import DummyRegressor
from sklearn.linear_model import LinearRegression
from sklearn.tree import DecisionTreeRegressor
from sklearn.ensemble import RandomForestRegressor, ExtraTreesRegressor, GradientBoostingRegressor, VotingRegressor
from sklearn.metrics import mean_absolute_error, mean_squared_error
from src.data_preprocessing import ROOT, load_sessions, validate_sessions
from src.feature_engineering import FEATURES, NUMERIC, CATEGORICAL, add_datetime_features
from src.profiles import build_profiles, forecast_conditions

SEED = 42
TARGET = 'concentration_score'

def candidates():
    rf = RandomForestRegressor(n_estimators=100, min_samples_leaf=8, max_depth=14, random_state=SEED,n_jobs=2)
    et = ExtraTreesRegressor(n_estimators=100,min_samples_leaf=8,max_depth=14,random_state=SEED,n_jobs=2)
    gb = GradientBoostingRegressor(n_estimators=100,max_depth=3,learning_rate=.06,random_state=SEED)
    return {'Mean baseline':DummyRegressor(strategy='mean'), 'Linear Regression':LinearRegression(),
            'Decision Tree':DecisionTreeRegressor(max_depth=8,min_samples_leaf=15,random_state=SEED),
            'Random Forest':rf, 'Extra Trees':et, 'Gradient Boosting':gb,
            'Voting Regressor':VotingRegressor([('rf',clone(rf)),('et',clone(et)),('gb',clone(gb))])}

def make_pipeline(reg):
    pre = ColumnTransformer([('num',StandardScaler(),NUMERIC),('cat',OneHotEncoder(handle_unknown='ignore',sparse_output=False),CATEGORICAL)])
    return Pipeline([('preprocessing',pre),('regressor',reg)])

def temporal_split(data):
    # All sessions at a boundary timestamp go to the later split.
    data = data.sort_values('session_start_datetime').reset_index(drop=True)
    a,b = data.session_start_datetime.iloc[int(len(data)*.70)],data.session_start_datetime.iloc[int(len(data)*.85)]
    tr=data[data.session_start_datetime<a]; va=data[(data.session_start_datetime>=a)&(data.session_start_datetime<b)]; te=data[data.session_start_datetime>=b]
    if min(len(tr),len(va),len(te))<10: raise ValueError('Not enough distinct chronological observations for evaluation.')
    return tr,va,te

def metrics(y,p):
    p=np.clip(p,1,10)
    return {'mae':float(mean_absolute_error(y,p)),'rmse':float(np.sqrt(mean_squared_error(y,p)))}

def predict(model, df): return np.clip(model.predict(df[FEATURES]),1,10)

def run_training(data, output, source='synthetic'):
    if len(data)<100: raise ValueError('At least 100 sessions required for demonstration training; real validation needs substantially more independent observations.')
    tr,va,te=temporal_split(data)
    train=add_datetime_features(tr); val=add_datetime_features(va)
    val_pred=forecast_conditions(va,build_profiles(tr))
    reports=[]; models=candidates()
    for name,reg in models.items():
        model=make_pipeline(clone(reg)); model.fit(train[FEATURES],train[TARGET])
        planned=metrics(val[TARGET],predict(model,val_pred)); observed=metrics(val[TARGET],predict(model,val))
        reports.append({'model':name,'validation_mae':planned['mae'],'validation_rmse':planned['rmse'],'conditional_mae':observed['mae'],'conditional_rmse':observed['rmse']})
    reports.sort(key=lambda r:r['validation_mae'])
    # Choose by operational validation MAE, including the naive baseline as a guardrail.
    best=reports[0]['model']
    tv=pd.concat([tr,va]); tv_features=add_datetime_features(tv)
    evaluation_model=make_pipeline(clone(models[best])); evaluation_model.fit(tv_features[FEATURES],tv_features[TARGET])
    test_pred=forecast_conditions(te,build_profiles(tv)); test_cond=add_datetime_features(te)
    test=metrics(te[TARGET],predict(evaluation_model,test_pred))
    type_only=metrics(te[TARGET],predict(evaluation_model,forecast_conditions(te,build_profiles(tv),use_location=False)))
    conditional=metrics(te[TARGET],predict(evaluation_model,test_cond))
    naive=metrics(te[TARGET],np.full(len(te),tv[TARGET].mean()))
    # Once held-out evaluation is finished, refit deployment model on all sessions.
    all_features=add_datetime_features(data); deployment=make_pipeline(clone(models[best])); deployment.fit(all_features[FEATURES],all_features[TARGET])
    report={'data_source':source,'selected_model':best,'n_sessions':len(data),'split':{'train':len(tr),'validation':len(va),'test':len(te)},'validation':reports,'test_operational':test,'test_conditional':conditional,'test_type_only':type_only,'test_mean_baseline':naive,'features':FEATURES,'selection':'Lowest validation MAE with estimated conditions; never use holdout for selection. Deployment refitted on all data after evaluation.', 'sklearn_version':sklearn.__version__}
    output=Path(output); output.parent.mkdir(parents=True,exist_ok=True)
    artifact={'model':deployment,'profiles':build_profiles(data),'report':report,'source':source,'sklearn_version':sklearn.__version__,'duration_range':[float(data.duration_minutes.min()),float(data.duration_minutes.max())]}
    joblib.dump(artifact,output,compress=3)
    output.with_suffix('.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
    pd.DataFrame(reports).to_csv(output.with_name(output.stem+'_comparison.csv'),index=False)
    print(json.dumps(report,indent=2))
    return report

def main():
    parser=argparse.ArgumentParser(); parser.add_argument('--real',action='store_true',help='Train on actual feedback only (never combined with synthetic data).'); parser.add_argument('--output',type=Path)
    args=parser.parse_args()
    if args.real:
        from src.database import load_feedback
        from src.data_preprocessing import load_mapping
        data=validate_sessions(load_feedback(mapping=load_mapping()));
        if not data.notes.eq('ACTUAL SELF-REPORTED').all(): raise ValueError('Actual training accepts only recorded actual feedback.')
        source='actual_feedback'; default=ROOT/'models'/'concentration_real.joblib'
    else:
        data=load_sessions(); source='synthetic'; default=ROOT/'models'/'concentration_demo.joblib'
        if not data.notes.fillna('').str.contains('SYNTHETIC',case=False).all(): raise ValueError('Demo training accepts only explicitly labeled synthetic sessions.')
    run_training(data,args.output or default,source)

if __name__=='__main__': main()

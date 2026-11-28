import unittest
from unittest.mock import patch
from datetime import datetime,timedelta
from tempfile import TemporaryDirectory
from pathlib import Path
import pandas as pd
import numpy as np
from src.data_preprocessing import ROOT,TYPES,load_locations,load_campuses,load_sessions,load_mapping,validate_sessions
from src.feature_engineering import add_datetime_features
from src.profiles import build_profiles,forecast_conditions
from src.train_model import temporal_split
from src.predict import load_model
from src.recommendation import rank_locations,haversine
from src.database import save_feedback,load_feedback
from src.location_service import discover_places

class PipelineTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.locs=load_locations(); cls.camp=load_campuses().iloc[0]; cls.data=load_sessions(); cls.art=load_model(ROOT/'models'/'concentration_demo.joblib'); cls.start=datetime(2026,11,28,15)
    def rank(self, history=None, mode='demo', types=TYPES,radius=3, noise=1,crowd=1):
        return rank_locations(self.locs.to_dict('records'),self.art,self.camp.latitude,self.camp.longitude,radius,types,noise,crowd,120,self.start,self.data if history is None else history,mode)
    def test_data(self):
        self.assertEqual(len(self.data),12000); self.assertEqual(len(self.locs),37);self.assertEqual(self.data.location_id.nunique(),32);self.assertTrue(self.data.notes.str.contains('SYNTHETIC').all())
    def test_validate_bad(self):
        bad=self.data.iloc[:10].copy();bad.loc[0,'noise_level']=6
        with self.assertRaises(ValueError):validate_sessions(bad)
    def test_time_split(self):
        t,v,h=temporal_split(self.data)
        self.assertEqual([len(t),len(v),len(h)],[8400,1800,1800]);self.assertLess(t.session_start_datetime.max(),v.session_start_datetime.min());self.assertLess(v.session_start_datetime.max(),h.session_start_datetime.min())
    def test_features(self):
        d=add_datetime_features(pd.DataFrame({'session_start_datetime':['2026-11-28 09:00','2026-11-30 21:00']}));self.assertEqual(d.time_period.tolist(),['Morning','Evening']);self.assertEqual(d.is_weekend.tolist(),[1,0])
    def test_rank(self):
        r=self.rank();self.assertGreater(len(r),0);self.assertTrue(r.distance_km.le(3).all());self.assertTrue(r.recommendation_score.between(0,100).all());self.assertTrue(r.predicted_concentration.between(1,10).all());self.assertTrue(r.recommendation_score.is_monotonic_decreasing);self.assertGreater(r.predicted_concentration.nunique(),1)
    def test_filter(self):
        r=self.rank(types=['Library'],radius=.5);self.assertTrue(r.location_type.eq('Library').all());self.assertTrue(r.distance_km.le(.5).all());self.assertEqual(haversine(37,126,37,126),0)
    def test_preferences_do_not_replace_conditions(self):
        a=self.rank().set_index('location_id');b=self.rank(noise=5,crowd=5).set_index('location_id');np.testing.assert_allclose(a.predicted_concentration.sort_index(),b.predicted_concentration.sort_index());self.assertTrue((a.recommendation_score.sort_index()!=b.recommendation_score.sort_index()).any())
    def test_cold_start_live(self):
        r=self.rank(history=self.data.iloc[:0],mode='live');self.assertTrue(r.historical_sessions.eq(0).all());self.assertTrue(r.history_kind.eq('actual').all());self.assertTrue(r.predicted_concentration.notna().all());self.assertTrue(r.groupby('location_type').predicted_concentration.nunique().le(1).all())
    def test_no_synthetic_live_history(self):
        with self.assertRaises(ValueError): self.rank(self.data,'live')
        # The app passes separate SQLite feedback, not the demo CSV.
        with TemporaryDirectory() as tmp:
            h=load_feedback(Path(tmp)/'feedback.sqlite3'); self.assertEqual(len(h),0);self.assertTrue(self.rank(h,'live').historical_sessions.eq(0).all())
    def test_database_and_reconcile(self):
        now=self.start
        with TemporaryDirectory() as tmp:
            path=Path(tmp)/'test.sqlite3';sid=save_feedback('KAKAO_42','Cafe','42',now-timedelta(hours=2),60,2,3,8,now,path)
            h=load_feedback(path,mapping={'42':'LOC003'});self.assertEqual(h.iloc[0].location_id,'LOC003');self.assertEqual(h.iloc[0].session_id,sid);self.assertEqual(h.iloc[0].concentration_score,8)
            self.assertTrue(validate_sessions(h).notes.eq('ACTUAL SELF-REPORTED').all())
            with self.assertRaises(ValueError):save_feedback('LOC003','Cafe','42',now,60,2,3,8,now,path)
    def test_kakao_mock(self):
        def doc(i,name,cat,group):return {'id':i,'place_name':name,'category_name':cat,'category_group_code':group,'road_address_name':'address','x':'126.653','y':'37.449','place_url':f'https://place.map.kakao.com/{i}'}
        response={'documents':[doc('42','스터디카페','스터디카페','CE7'),doc('43','카페','카페','CE7'),doc('44','식당','식당','FD6')],'meta':{'is_end':True}}
        with patch('src.location_service._request',return_value=response) as mock:
            r=discover_places(37.449,126.653,3,['Study cafe','Cafe'],'fake-key',{'42':'LOC009'})
        self.assertEqual(len(r),2);self.assertEqual({x['location_id'] for x in r},{'LOC009','KAKAO_43'});self.assertEqual(mock.call_args.args[2]['radius'],3000);self.assertEqual(mock.call_args.args[2]['category_group_code'],'CE7')
    def test_unknown_type_fallback(self):
        d=self.locs.iloc[:1].copy();d['location_id']='new';d['session_start_datetime']=self.start;d['duration_minutes']=60
        r=forecast_conditions(d,build_profiles(self.data));self.assertTrue(r.noise_level.between(1,5).all())

if __name__=='__main__':unittest.main()

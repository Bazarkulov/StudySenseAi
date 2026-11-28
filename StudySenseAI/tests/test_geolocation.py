import unittest
from unittest.mock import patch
import pandas as pd
from src.geolocation import validate_coordinates, parse_browser_location, map_points
from src.location_service import discover_places
from src.recommendation import haversine


class CurrentLocationTests(unittest.TestCase):
    def test_coordinates(self):
        self.assertEqual(validate_coordinates('37.45', '126.65'), (37.45, 126.65))
        for lat, lon in [(91, 126), (37, 181), (float('nan'), 0), (0, float('inf')), ('', 0), (True, 0), (None, 0)]:
            with self.subTest(lat=lat, lon=lon), self.assertRaises(ValueError):
                validate_coordinates(lat, lon)

    def test_browser_payload(self):
        self.assertEqual(parse_browser_location({'status':'ok','latitude':37.45,'longitude':126.65,'accuracy':25}), (37.45,126.65,25))
        for payload in [None, {'status':'pending'}, {'status':'error','latitude':37.45,'longitude':126.65}]:
            self.assertIsNone(parse_browser_location(payload))
        with self.assertRaises(ValueError):
            parse_browser_location({'status':'ok','latitude':37.45,'longitude':200})
        self.assertEqual(parse_browser_location({'status':'ok','latitude':0,'longitude':0,'accuracy':-1}), (0,0,None))

    def test_map_origin(self):
        origin=(37.45,126.65)
        ranked=pd.DataFrame([{'latitude':37.46,'longitude':126.66}])
        points=map_points(ranked,origin)
        self.assertEqual(len(points),2)
        self.assertEqual(points.iloc[-1].marker_color,'#2563EB')
        self.assertEqual(tuple(points.iloc[-1][['latitude','longitude']]),origin)
        self.assertEqual(len(map_points(pd.DataFrame(),origin)),1)
        self.assertNotIn('marker_color',ranked.columns)

    def test_live_search_uses_browser_coordinates(self):
        lat,lon,_=parse_browser_location({'status':'ok','latitude':37.45,'longitude':126.65,'accuracy':10})
        with patch('src.location_service._request',return_value={'documents':[],'meta':{'is_end':True}}) as request:
            discover_places(lat,lon,2,['Library'],'mock',{})
        params=request.call_args.args[2]
        self.assertEqual((params['y'],params['x'],params['radius']),(lat,lon,2000))
        self.assertAlmostEqual(float(haversine(lat,lon,lat,lon)),0)
        self.assertGreater(float(haversine(lat,lon,lat+.01,lon)),1)


if __name__=='__main__':
    unittest.main()

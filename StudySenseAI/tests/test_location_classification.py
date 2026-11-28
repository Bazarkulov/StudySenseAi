import unittest
from unittest.mock import patch
from src.location_service import classify_place, discover_places


class LocationClassificationTests(unittest.TestCase):
    def test_classification(self):
        cases = [
            ('E-Mart', '가정,생활 > 대형마트', 'MT1', None),
            ('이마트 도서관점', '가정,생활 > 대형마트', 'MT1', None),
            ('E-Mart Library', '교육,학문 > 학습시설 > 도서관', 'MT1', None),
            ('이마트', '도서관', '', None),
            ('도서관 앞 편의점', '가정,생활 > 편의점', 'CS2', None),
            ('도서관 앞 식당', '음식점 > 한식', 'FD6', None),
            ('도서관 근처 서점', '가정,생활 > 서점', '', None),
            ('Library parking lot', '주차장', 'PK6', None),
            ('도서관 무인반납함', '교육,학문 > 도서관', '', None),
            ('Unknown Library', '', '', None),
            ('맑은책내음', '교육,학문 > 학습시설 > 도서관 > 작은도서관', '', 'Library'),
            ('정석학술정보관', '교육,학문 > 학습시설 > 도서관 > 대학도서관', 'SC4', 'Library'),
            ('플랜에이 스터디카페', '교육,학문 > 학습시설 > 독서실', '', 'Study cafe'),
            ('골든스터디카페', '음식점 > 카페', 'CE7', 'Study cafe'),
            ('스타벅스 이마트점', '음식점 > 카페 > 커피전문점 > 스타벅스', 'CE7', 'Cafe'),
            ('고양이카페', '음식점 > 카페', 'CE7', None),
            ('카페', '음식점 > 카페', 'CE7', 'Cafe'),
            ('Library', 'library', 'CT1', 'Library'),
        ]
        for name, cat, group, expected in cases:
            with self.subTest(name=name, category=cat, group=group):
                self.assertEqual(classify_place({'location_name': name, 'category': cat, 'category_group': group}), expected)

    def test_discovery_rejects_supermarkets(self):
        def doc(i, name, cat, group):
            return {'id': i, 'place_name': name, 'category_name': cat,
                    'category_group_code': group, 'x': '126.65', 'y': '37.45'}
        payload = {'documents': [
            doc('1', '이마트 도서관점', '가정,생활 > 대형마트', 'MT1'),
            doc('2', '도서관', '교육,학문 > 학습시설 > 도서관', ''),
            doc('3', '스타벅스', '음식점 > 카페 > 커피전문점', 'CE7'),
            doc('4', '플랜에이', '교육,학문 > 학습시설 > 독서실', ''),
            doc('5', 'Unknown Library', '', ''),
            {'place_name':'invalid record'},
        ], 'meta': {'is_end': True}}
        with patch('src.location_service._request', return_value=payload):
            library = discover_places(37.45,126.65,3,['Library'],'mock',{})
            all_types = discover_places(37.45,126.65,3,['Library','Cafe','Study cafe'],'mock',{})
        self.assertEqual([p['provider_place_id'] for p in library], ['2'])
        self.assertEqual({p['provider_place_id'] for p in all_types}, {'2','3','4'})

if __name__ == '__main__':
    unittest.main()

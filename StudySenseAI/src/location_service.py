"""Kakao search centered on a user-selected location; no API data cached to disk."""
import os
import logging
import re
import unicodedata
from pathlib import Path
import tomllib
import requests

URL='https://dapi.kakao.com/v2/local/search/keyword.json'
KEYWORDS={'Library':'도서관','Study cafe':'스터디카페','Cafe':'카페'}
# Study rooms are often listed under 독서실 rather than 스터디카페.
SEARCH_TERMS={'Library':('도서관',), 'Study cafe':('스터디카페','독서실'), 'Cafe':('카페',)}

def _usable_key(value):
    if not isinstance(value, str):
        return None
    value = value.strip()
    if not value or value.lower() in {"your_actual_rest_api_key", "your_kakao_rest_api_key", "ta_cle_api", "your_api_key"} or "replace-with" in value.lower():
        return None
    return value


def get_kakao_rest_api_key():
    # Prefer a non-placeholder environment variable.
    key = _usable_key(os.getenv('KAKAO_REST_API_KEY'))
    if key:
        return key

    # Resolve secrets relative to the project, not the working directory.
    secrets_path = Path(__file__).resolve().parents[1] / '.streamlit' / 'secrets.toml'
    if secrets_path.is_file():
        try:
            with secrets_path.open('rb') as f:
                key = _usable_key(tomllib.load(f).get('KAKAO_REST_API_KEY'))
            if key:
                return key
        except (OSError, tomllib.TOMLDecodeError, UnicodeError):
            # Do not log file contents or secrets.
            logging.getLogger(__name__).warning('Unable to read project secrets.toml; check TOML syntax and file permissions.')

    # Support Streamlit-managed or global secrets (e.g. cloud deployment).
    try:
        import streamlit as st
        return _usable_key(st.secrets.get('KAKAO_REST_API_KEY'))
    except Exception:
        return None


def _request(url,key,params):
    if not key: raise ValueError('Kakao REST API key is not configured.')
    try:
        r=requests.get(url,headers={'Authorization':f'KakaoAK {key}'},params=params,timeout=8)
        r.raise_for_status()
        return r.json()
    except requests.HTTPError as e:
        raise RuntimeError(f'Kakao HTTP {e.response.status_code}: verify key, API permissions and quota.') from None
    except requests.RequestException:
        raise RuntimeError('Kakao network request failed.') from None

def _place(d):
    return dict(provider_place_id=str(d['id']),location_name=d['place_name'],address=d.get('road_address_name') or d.get('address_name',''),latitude=float(d['y']),longitude=float(d['x']),website=d.get('place_url',''),category=d.get('category_name',''),category_group=d.get('category_group_code',''),opening_hours='')

def search_reference(query,key):
    # Prefer explicit user selection rather than silently picking an ambiguous match.
    result=_request(URL,key,{'query':query.strip(),'size':10})
    return [_place(d) for d in result.get('documents',[])]

# Kakao's broad group code can be empty for legitimate libraries/study rooms.
# Require a compatible structured category; a name alone is never enough.
LIBRARY_LEAVES = {
    '도서관', '공공도서관', '시립도서관', '구립도서관', '국립도서관',
    '대학도서관', '대학교도서관', '학교도서관', '작은도서관', '어린이도서관',
    '전문도서관', '사립도서관', '전자도서관', '학술정보관', '도서정보관',
    'library', 'publiclibrary', 'universitylibrary', 'academiclibrary',
}
STUDY_LEAVES = {'스터디카페', '독서실', '열람실', '스터디룸', 'studycafe', 'studyroom', 'readingroom'}
CAFE_LEAVES = {'카페', '커피전문점', '커피숍', '카페,디저트', '커피', 'cafe', 'café', 'coffee', 'coffeeshop'}
UNRELATED_GROUPS = {'MT1','CS2','PS3','PK6','OL7','SW8','BK9','AG2','AT4','AD5','FD6','HP8','PM9'}
UNRELATED_PATH = {'대형마트','마트','슈퍼마켓','편의점','할인점','백화점','쇼핑센터','쇼핑몰',
                  '서점','문구,사무용품','주차장','은행','약국','병원','부동산','음식점','유흥주점',
                  'supermarket','conveniencestore','departmentstore','bookstore','shoppingmall'}
NON_STUDY_CAFES = ('키즈카페','애견카페','고양이카페','동물카페','보드게임카페','만화카페','pc방','피시방','키즈','무인판매점')
NON_VENUE = ('정류장','주차장','사무실','관리사무소','반납함','무인반납','공사현장','busstop','parkinglot','returnbox')


def _normalized(value):
    value = unicodedata.normalize('NFKC', str(value or '')).casefold()
    return re.sub(r'[\s\-–—_]+', '', value)


def classify_place(place):
    """Conservative venue classification using Kakao metadata, not query text.

    Unknown or contradictory records are rejected rather than guessed.
    """
    name = _normalized(place.get('location_name'))
    group = str(place.get('category_group') or '').strip().upper()
    path = [_normalized(part) for part in str(place.get('category') or '').split('>') if part.strip()]
    leaf = path[-1] if path else ''
    if not name or group in UNRELATED_GROUPS:
        return None
    # Retail brand itself is not a study venue; a separate café inside the
    # store (e.g. Starbucks E-Mart branch) is not excluded by this prefix rule.
    if name.startswith(('이마트', 'emart', '홈플러스', '롯데마트', 'costco', '코스트코')):
        return None
    if any(token in name or any(token in part for part in path) for token in NON_VENUE + NON_STUDY_CAFES):
        return None
    # 음식점 is a normal ancestor of cafés, so reject it only for non-cafés.
    if any(part in UNRELATED_PATH - {'음식점'} for part in path):
        return None
    if leaf in STUDY_LEAVES and group in ('', 'CE7', 'AC5', 'CT1', 'SC4'):
        return 'Study cafe'
    if leaf in LIBRARY_LEAVES and group in ('', 'CT1', 'PO3', 'SC4') and '음식점' not in path:
        return 'Library'
    # Some study cafés are categorized as ordinary cafés. Only infer this
    # subtype when the café category itself is independently supported.
    cafe_category = leaf in CAFE_LEAVES or any(part in CAFE_LEAVES for part in path)
    if group == 'CE7' and (cafe_category or not path):
        if any(marker in name for marker in ('스터디카페','studycafe','독서실')):
            return 'Study cafe'
        return 'Cafe'
    if group == '' and cafe_category:
        if any(marker in name for marker in ('스터디카페','studycafe','독서실')):
            return 'Study cafe'
        return 'Cafe'
    return None


def discover_places(lat,lon,radius_km,types,key,mapping):
    found={}
    selected=set(types)
    for typ in types:
        for term in SEARCH_TERMS[typ]:
            for page in range(1,4): # Kakao exposes at most 45 results per keyword.
                params={'query':term,'x':lon,'y':lat,'radius':min(20000,round(radius_km*1000)),'sort':'distance','size':15,'page':page}
                if typ=='Cafe': params['category_group_code']='CE7'
                payload=_request(URL,key,params)
                for document in payload.get('documents',[]):
                    try:
                        p=_place(document)
                    except (KeyError, TypeError, ValueError):
                        continue
                    inferred=classify_place(p)
                    # A keyword match is not evidence of a venue type.
                    # Only verified types chosen by the user reach the model.
                    if inferred not in selected: continue
                    pid=p['provider_place_id']; p['location_type']=inferred
                    p['location_id']=mapping.get(pid,'KAKAO_'+pid)
                    found[pid]=p
                if payload.get('meta',{}).get('is_end',True): break
    return list(found.values())

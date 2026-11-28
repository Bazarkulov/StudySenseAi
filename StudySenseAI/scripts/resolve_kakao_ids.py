#!/usr/bin/env python3
"""Resolve StudySense location IDs through the official Kakao Local API.
Only save manually confirmed place IDs and URLs, not other API response data.
"""
import argparse
import csv
import getpass
import json
import os
import re
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request, urlopen
from urllib.error import HTTPError, URLError


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    base = Path(__file__).resolve().parents[1] / "data" / "raw"
    parser.add_argument('locations', nargs='?', default=str(base / 'locations.csv'))
    parser.add_argument('--output', default=str(base / 'kakao_location_ids.csv'))
    args = parser.parse_args()
    src, dst = Path(args.locations), Path(args.output)
    if src.resolve() == dst.resolve():
        parser.error('Output must be separate from input.')
    with src.open(encoding='utf-8-sig', newline='') as f:
        locations = list(csv.DictReader(f))
    key = os.environ.get('KAKAO_REST_API_KEY') or getpass.getpass('Kakao REST API key: ')
    if not key.strip():
        parser.error('Kakao REST API key is required.')
    fields = ['location_id', 'provider', 'provider_place_id', 'kakao_place_url']
    confirmed = {}
    if dst.exists():
        with dst.open(encoding='utf-8-sig', newline='') as f:
            confirmed = {r['location_id']: r for r in csv.DictReader(f)}
    for row in locations:
        loc_id = row['location_id']
        if confirmed.get(loc_id, {}).get('provider_place_id'):
            continue
        name = row['location_name']
        names = re.findall(r'\(([^()]*)\)', name)
        korean = next((n for n in reversed(names) if re.search('[\uac00-\ud7a3]', n)), name)
        query = '인천 ' + korean
        print(f'\n{loc_id} | {name} | {row["address"]}')
        while True:
            params = {'query': query, 'x': row['longitude'], 'y': row['latitude'], 'radius': 2000, 'size': 15, 'sort': 'distance'}
            req = Request('https://dapi.kakao.com/v2/local/search/keyword.json?' + urlencode(params), headers={'Authorization': 'KakaoAK ' + key})
            try:
                with urlopen(req, timeout=20) as response:
                    docs = json.load(response)['documents']
            except HTTPError as exc:
                raise SystemExit(f'Kakao HTTP {exc.code}. Check REST key, API access and quota.') from None
            except URLError as exc:
                raise SystemExit(f'Network error: {exc.reason}') from None
            if not docs and query == '인천 ' + korean:
                query = korean
                continue
            print(f'Query: {query}')
            for i, d in enumerate(docs, 1):
                print(f'{i:2}. {d["place_name"]} | {d.get("road_address_name") or d.get("address_name")} | {d.get("distance", "?")} m | {d["place_url"]}')
            if not docs:
                print('No results.')
            choice = input('Confirm exact match by number, Enter to skip, r to retry query: ').strip()
            if choice == 'r':
                query = input('New search query: ').strip() or query
                continue
            if not choice:
                confirmed[loc_id] = dict(zip(fields, [loc_id, '', '', '']))
                break
            if choice.isdigit() and 1 <= int(choice) <= len(docs):
                d = docs[int(choice) - 1]
                if any(r.get('provider_place_id') == d['id'] for k, r in confirmed.items() if k != loc_id):
                    print('That ID is already assigned to another location. Verify the match.')
                    continue
                confirmed[loc_id] = dict(zip(fields, [loc_id, 'Kakao', d['id'], d['place_url']]))
                break
            print('Invalid selection.')
        with dst.open('w', encoding='utf-8-sig', newline='') as f:
            writer = csv.DictWriter(f, fieldnames=fields)
            writer.writeheader()
            writer.writerows(confirmed.get(r['location_id'], dict(zip(fields, [r['location_id'], '', '', '']))) for r in locations)
    print(f'Confirmed {sum(bool(confirmed.get(r["location_id"], {}).get("provider_place_id")) for r in locations)}/{len(locations)} locations: {dst}')


if __name__ == '__main__':
    main()

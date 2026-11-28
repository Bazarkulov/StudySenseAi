#!/usr/bin/env python3
"""Generate explicitly synthetic StudySense study sessions, not real observations."""
import argparse
import csv
import math
import random
from datetime import datetime, timedelta
from pathlib import Path
from collections import Counter

FIELDS = ['session_id','location_id','session_start_datetime','duration_minutes','noise_level','crowding_level','concentration_score','notes']
# Conservative weekly simulation schedules (minutes after midnight); actual holidays, access, and exceptional hours are not modeled.
# (weekdays, opening minute, closing minute); closing after midnight is >1440.
ALL = tuple(range(7)); WEEK = tuple(range(5)); WEEKEND = (5,6); TUESUN = tuple(range(1,7))
def daily(a,b): return [(ALL,a,b)]
def split(a,b,c,d): return [(WEEK,a,b),(WEEKEND,c,d)]
def public(a=540,b=1320,weekend_end=1080,closed=0):
    return [(tuple(i for i in WEEK if i!=closed),a,b),(tuple(i for i in WEEKEND if i!=closed),a,weekend_end)]
SCHEDULE = {
    'LOC001':[(tuple(range(4)),540,1260),((4,),570,1260),((5,),540,1020)],
    'LOC002':daily(480,1320), 'LOC003':split(480,1260,540,1260), 'LOC004':split(450,1320,480,1320),
    'LOC005':daily(540,1350), 'LOC006':daily(570,1320), 'LOC007':daily(600,1380),
    'LOC008':daily(0,1440), 'LOC009':daily(0,1440),
    'LOC014':daily(540,1320), 'LOC015':[(tuple(i for i in ALL if i!=3),360,1560),((3,),360,840)],
    'LOC016':daily(0,1440), 'LOC017':daily(540,1320), 'LOC018':daily(0,1440),
    'LOC019':daily(600,1320), 'LOC020':daily(570,1290), 'LOC021':daily(660,1290),
    'LOC022':[(WEEK,450,1080)], 'LOC023':split(420,1320,450,1320), 'LOC024':daily(0,1440),
    'LOC025':public(540,1080,1080,2), 'LOC026':[(WEEK,600,1080)], 'LOC027':public(540,1080,1080),
    'LOC028':public(540,1320,1080), 'LOC029':[(WEEK,540,1080)], 'LOC030':[(tuple(range(1,5)),600,1320),((5,),600,1080)],
    'LOC031':[(tuple(range(1,5)),600,1320),((5,),600,1080)], 'LOC032':public(360,1320,1320,3), 'LOC033':public(540,1080,1080),
    'LOC034':public(540,1260,1080), 'LOC035':[(tuple(range(1,5)),540,1320),((5,),540,1080)], 'LOC036':public(540,1080,1080),
    'LOC037':[(WEEK,510,1260)]
}
# Keep old cold-start venues plus a few new ones without simulated histories.
COLD = {'LOC012','LOC013','LOC014','LOC036','LOC037'}

def clamp(x,lo,hi): return max(lo,min(hi,x))

def generate(locations, n, seed):
    rng = random.Random(seed)
    active=[r for r in locations if r['location_id'] not in COLD]
    if n < len(active): raise ValueError('Use at least one session per active location')
    types={'Library':(1.65,2.35,8.0,120),'Study cafe':(1.85,2.45,7.8,135),'Cafe':(3.15,2.75,7.1,75)}
    weights=[rng.uniform(.5,1.5) for _ in active]
    effects={r['location_id']: (rng.gauss(0,.3),rng.gauss(0,.35),rng.gauss(0,.40)) for r in active}
    start=datetime(2026,1,1); end=datetime(2026,11,28); days=(end-start).days
    # No simulation on major national holiday dates; this is not an authoritative closure calendar.
    holidays={'2026-01-01','2026-02-16','2026-02-17','2026-02-18','2026-03-01','2026-03-02','2026-05-05','2026-05-24','2026-05-25','2026-06-06','2026-08-15','2026-08-17','2026-09-24','2026-09-25','2026-09-26','2026-10-03','2026-10-05','2026-10-09'}
    choices=active+rng.choices(active,weights=weights,k=n-len(active)); rows=[]
    for loc in choices:
        lid=loc['location_id']; typ=loc['location_type']; noise0,crowd0,base,dur0=types[typ]; ne,ce,se=effects[lid]
        schedule=SCHEDULE.get(lid,daily(480,1320) if typ=='Study cafe' else daily(540,1200))
        while True:
            day=start+timedelta(days=rng.randrange(days)); dow=day.weekday()
            if day.date().isoformat() in holidays: continue
            slots=[(a,b) for wd,a,b in schedule if dow in wd];
            if not slots: continue
            a,b=rng.choice(slots)
            # Prefer times typically used for studying; retain some late/early sessions for study cafes.
            if typ=='Study cafe' and a==0: a=360 if rng.random()<.94 else 0
            duration=int(clamp(round(rng.gauss(dur0,40)/15)*15,30,240))
            if b-a<duration: continue
            last=(b-duration)//15; first=math.ceil(a/15)
            if last<first: continue
            minute=rng.randint(first,last)*15; dt=day+timedelta(minutes=minute)
            if dt+timedelta(minutes=duration)>=end: continue
            if dt.date().isoformat() in holidays or (dt+timedelta(minutes=duration)).date().isoformat() in holidays: continue
            break
        hour=dt.hour+dt.minute/60; weekend=dt.weekday()>=5
        peak=1 if 12<=hour<15 or 17<=hour<20 else 0
        exam=1 if dt.month in (4,6,10,11) else 0
        crowd=round(clamp(crowd0+ce+.55*peak+.35*exam+(0.3 if weekend and typ=='Cafe' else -.25 if weekend else 0)+rng.gauss(0,.85),1,5))
        noise=round(clamp(noise0+ne+.38*(crowd-2.5)+.22*peak+rng.gauss(0,.75),1,5))
        fatigue=.005*max(0,duration-120)+.004*max(0,60-duration)
        score=base+se-.64*(noise-2)-.33*(crowd-2)-fatigue+(.25 if 9<=hour<12 else -.30 if hour>=21 or hour<7 else 0)+rng.gauss(0,1.17)
        score=round(clamp(score,1,10))
        rows.append(dict(location_id=lid,session_start_datetime=dt.strftime('%Y-%m-%d %H:%M:%S'),duration_minutes=duration,noise_level=noise,crowding_level=crowd,concentration_score=score,notes='SYNTHETIC DEMO ONLY - simulated, not a real student observation; '+('weekly time window modeled' if loc['opening_hours'] else 'simulated hours, actual venue hours unknown')))
    rows.sort(key=lambda r:(r['session_start_datetime'],r['location_id']))
    for i,r in enumerate(rows,1): r['session_id']=f'SES{i:06d}'
    return rows

def main():
    p=argparse.ArgumentParser(description=__doc__); base=Path(__file__).resolve().parents[1]/"data"/"raw"
    p.add_argument('--locations',type=Path,default=base/'locations.csv'); p.add_argument('--output',type=Path,default=base/'study_sessions.csv'); p.add_argument('--sessions',type=int,default=12000); p.add_argument('--seed',type=int,default=42); args=p.parse_args()
    with args.locations.open(encoding='utf-8-sig',newline='') as f: locs=list(csv.DictReader(f))
    rows=generate(locs,args.sessions,args.seed)
    with args.output.open('w',encoding='utf-8',newline='') as f:
        w=csv.DictWriter(f,fieldnames=FIELDS); w.writeheader(); w.writerows(rows)
    print(f'{len(rows)} synthetic sessions; {len(set(r["location_id"] for r in rows))} locations with sessions; output: {args.output}')
if __name__=='__main__': main()

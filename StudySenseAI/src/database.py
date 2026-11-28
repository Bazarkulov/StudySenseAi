"""SQLite feedback database, separate from the synthetic CSV. No personal identifiers."""
import sqlite3
from contextlib import closing
from datetime import datetime,timedelta
from pathlib import Path
from uuid import uuid4
import pandas as pd
from src.data_preprocessing import ROOT, TYPES, SESSION_COLS

DB=ROOT/'data'/'processed'/'feedback.sqlite3'
COLS=SESSION_COLS+['location_type','provider_place_id']

def connect(path=DB):
    path=Path(path); path.parent.mkdir(parents=True,exist_ok=True)
    conn=sqlite3.connect(path)
    conn.execute('''CREATE TABLE IF NOT EXISTS feedback (
      session_id TEXT PRIMARY KEY, location_id TEXT NOT NULL, session_start_datetime TEXT NOT NULL,
      duration_minutes INTEGER NOT NULL CHECK(duration_minutes BETWEEN 15 AND 720),
      noise_level INTEGER NOT NULL CHECK(noise_level BETWEEN 1 AND 5),
      crowding_level INTEGER NOT NULL CHECK(crowding_level BETWEEN 1 AND 5),
      concentration_score INTEGER NOT NULL CHECK(concentration_score BETWEEN 1 AND 10),
      notes TEXT NOT NULL, location_type TEXT NOT NULL, provider_place_id TEXT NOT NULL DEFAULT '')''')
    return conn

def save_feedback(location_id,location_type,provider_place_id,start,duration,noise,crowding,concentration,now,path=DB,session_id=None):
    if location_type not in TYPES or not location_id: raise ValueError('Invalid venue.')
    if not 15<=duration<=720 or not 1<=noise<=5 or not 1<=crowding<=5 or not 1<=concentration<=10: raise ValueError('Invalid feedback values.')
    if start+timedelta(minutes=duration)>now: raise ValueError('Only completed sessions can be recorded.')
    session_id=session_id or 'REAL_'+uuid4().hex
    with closing(connect(path)) as conn, conn:
        conn.execute('INSERT INTO feedback VALUES (?,?,?,?,?,?,?,?,?,?)',(session_id,location_id,start.isoformat(sep=' '),int(duration),int(noise),int(crowding),int(concentration),'ACTUAL SELF-REPORTED',location_type,str(provider_place_id or '')))
    return session_id

def load_feedback(path=DB,mapping=None):
    if not Path(path).exists(): return pd.DataFrame(columns=COLS)
    with closing(connect(path)) as conn: df=pd.read_sql_query('SELECT * FROM feedback',conn)
    if mapping:
        # Reconcile older observations after a human confirms a Kakao ID mapping.
        ids=df.provider_place_id.map(mapping)
        df['location_id']=ids.fillna(df.location_id)
    return df

"""StudySense AI: forecast concentration, rank venues, collect actual feedback."""
from datetime import datetime, timedelta, time
from zoneinfo import ZoneInfo
import pandas as pd
import streamlit as st
from src.data_preprocessing import ROOT, TYPES, load_locations, load_campuses, load_sessions, load_mapping
from src.location_service import get_kakao_rest_api_key, search_reference, discover_places
from src.predict import load_model
from src.recommendation import rank_locations
from src.database import load_feedback, save_feedback
from src.geolocation import browser_location, parse_browser_location, validate_coordinates, map_points

st.set_page_config(page_title='StudySense AI', page_icon='📚', layout='wide')
NOW=datetime.now(ZoneInfo('Asia/Seoul')).replace(tzinfo=None)
NEXT_START=(NOW+timedelta(hours=1)).replace(minute=0,second=0,microsecond=0)
DEFAULT_ACTUAL=NOW-timedelta(hours=2)
DEMO=ROOT/'models'/'concentration_demo.joblib'
REAL=ROOT/'models'/'concentration_real.joblib'

@st.cache_data
def catalog(data_signature):
    return load_locations(),load_campuses(),load_sessions()

@st.cache_resource
def cached_model(path, modified):
    return load_model(path)

st.title('StudySense AI')
st.caption('Study location recommendations based on predicted concentration, preferences and distance.')
try:
    data_signature=tuple((ROOT/"data"/"raw"/name).stat().st_mtime_ns for name in ("locations.csv","campuses.csv","study_sessions.csv"))
    locations,campuses,synthetic=catalog(data_signature)
    mapping=load_mapping()
    demo_model=cached_model(DEMO,DEMO.stat().st_mtime_ns)
    feedback=load_feedback(mapping=mapping)
except Exception as exc:
    st.error(f'Project initialization failed: {exc}')
    st.code('python -m src.train_model')
    st.stop()

with st.sidebar:
    st.header('Search settings')
    mode=st.radio('Location source',['Offline demo catalogue','Live Kakao search'],help='Demo uses simulated venue histories. Live searches use actual feedback only for venue histories.')
    live=mode=='Live Kakao search'
    api_key=get_kakao_rest_api_key()
    origin_type=st.radio('Reference location',['Campus','Custom landmark','Current location'] if live else ['Campus','Current location'])
    origin=None
    if origin_type=='Campus':
        campus=st.selectbox('Campus',campuses.campus_id.tolist(),format_func=lambda c: campuses.set_index('campus_id').loc[c,'campus_name'])
        row=campuses.set_index('campus_id').loc[campus]
        origin=(row.latitude,row.longitude,row.campus_name)
    elif origin_type=='Current location':
        st.caption('Your location is used as the search center. In live mode the coordinates are sent to Kakao when you search; the app does not save them in the study-session database.')
        method=st.radio('Location input',['Detect from browser','Enter coordinates'],key='current_location_method')
        if method=='Detect from browser':
            payload=browser_location()
            if isinstance(payload,dict) and payload.get('status')=='pending':
                st.info('Waiting for your browser to return a location...')
            elif isinstance(payload,dict) and payload.get('status')=='error':
                st.warning(payload.get('message','Unable to retrieve your location.'))
            else:
                try:
                    position=parse_browser_location(payload)
                    if position is not None:
                        lat,lon,accuracy=position
                        origin=(lat,lon,'Current location')
                        st.success('Current location detected.')
                        st.caption(f'{lat:.5f}, {lon:.5f}' + (f' · estimated accuracy ±{accuracy:,.0f} m' if accuracy is not None else ''))
                        if accuracy is not None and accuracy>500:
                            st.warning('Location accuracy is low. Refresh or enter more precise coordinates.')
                except ValueError as exc:
                    st.warning(str(exc))
        else:
            latitude=st.text_input('Latitude',placeholder='e.g. 37.45',key='manual_latitude')
            longitude=st.text_input('Longitude',placeholder='e.g. 126.65',key='manual_longitude')
            if latitude.strip() and longitude.strip():
                try:
                    lat,lon=validate_coordinates(latitude,longitude)
                    origin=(lat,lon,'Current location (manual)')
                except ValueError as exc:
                    st.warning(str(exc))
        if not live:
            st.caption('Offline search only covers the 37 locations in the local catalogue.')
    else:
        landmark=st.text_input('Campus, station or landmark (Korean name recommended)')
        if st.button('Find reference location',disabled=not bool(landmark.strip())):
            try:
                st.session_state.reference_results=search_reference(landmark,api_key)
                st.session_state.reference_query=landmark
                if not st.session_state.reference_results: st.warning('No matching landmark.')
            except Exception as exc:
                st.session_state.reference_results=[]; st.error(str(exc))
        references=st.session_state.get('reference_results',[]) if st.session_state.get('reference_query')==landmark else []
        if references:
            idx=st.selectbox('Choose exact reference',range(len(references)),format_func=lambda i: references[i]['location_name']+' — '+references[i]['address'])
            r=references[idx];origin=(r['latitude'],r['longitude'],r['location_name'])
    types=st.multiselect('Location type',TYPES,default=TYPES)
    radius=st.slider('Maximum straight-line distance (km)',.5,20.,3.,.5)
    noise=st.slider('Preferred noise (1 quiet – 5 loud)',1,5,1)
    crowd=st.slider('Preferred crowding (1 empty – 5 crowded)',1,5,1)
    duration=st.slider('Planned duration (minutes)',30,240,120,15)
    day=st.date_input('Planned date (Korea time)',value=NEXT_START.date(),min_value=NOW.date())
    hour=st.time_input('Planned start (Korea time)',value=NEXT_START.time(),step=900)
    start=datetime.combine(day,hour)
    search=st.button('Find study locations',type='primary',disabled=origin is None or not types)

artifact=demo_model
if live and REAL.exists():
    try: artifact=cached_model(REAL,REAL.stat().st_mtime_ns)
    except Exception as exc: st.warning(f'Actual-data model unavailable; using demo model: {exc}')
if artifact['source']=='synthetic':
    st.warning('Experimental demonstration: concentration model trained on synthetic sessions, not real student observations. Scores are not validated predictions of real behavior.')
if not live:
    st.info('Offline catalogue: publicly listed venues with approximate coordinates; simulated historical sessions are used only for this demonstration.')
elif not api_key:
    st.info('Configure the Kakao REST API key in .streamlit/secrets.toml or KAKAO_REST_API_KEY. Offline mode works without a key.')

if search:
    st.session_state.pop('recommendations',None)
    if start<NOW.replace(second=0,microsecond=0):
        st.error('Choose a planned start time in the future.')
    else:
        try:
            with st.spinner('Finding locations and predicting concentration...'):
                lat,lon,label=origin
                if live:
                    if not api_key: raise ValueError('Missing Kakao REST API key.')
                    candidates=discover_places(lat,lon,radius,types,api_key,mapping)
                    history=feedback
                else:
                    candidates=locations.to_dict('records'); history=synthetic
                ranked=rank_locations(candidates,artifact,lat,lon,radius,types,noise,crowd,duration,start,history,mode='live' if live else 'demo')
                st.session_state.recommendations={'data':ranked,'mode':mode,'origin':label,'origin_coords':(float(lat),float(lon)),'start':start,'duration':duration,'model':artifact['report']['selected_model'],'source':artifact['source'],'radius':radius,'noise':noise,'crowd':crowd,'types':types}
        except Exception as exc:
            st.error(f'Search failed: {exc}')

results_tab,feedback_tab,model_tab=st.tabs(['Recommendations','Record completed session','Model evaluation'])
with results_tab:
    state=st.session_state.get('recommendations')
    if state is None:
        st.write('Choose your study preferences and run a search.')
    elif state['mode']!=mode:
        st.info('Run a new search for the selected location source.')
    else:
        ranked=state['data']
        st.caption(f"Last search: {state['origin']} · {state['start']:%Y-%m-%d %H:%M} KST · {state['duration']} min · {state['radius']} km · noise {state['noise']}/5 · crowding {state['crowd']}/5 · model: {state['model']} ({state['source']})")
        if (state['start'],state['duration'],state['radius'],state['noise'],state['crowd'],state['types'],state['origin'],state.get('origin_coords')) != (start,duration,radius,noise,crowd,types,origin[2] if origin else None,tuple(float(v) for v in origin[:2]) if origin else None):
            st.info('Preferences changed. Results below belong to the previous search.')
        if live:
            st.caption('Location search powered by Kakao Local API')
        if state.get('origin_coords') is not None:
            points=map_points(ranked,state['origin_coords'])
            st.map(points,latitude='latitude',longitude='longitude',color='marker_color',size='marker_size')
            st.caption('Blue: search origin · Red: recommended study locations')
        elif not ranked.empty:
            st.map(ranked[['latitude','longitude']],latitude='latitude',longitude='longitude')
        if ranked.empty:
            st.info('No matching locations within this radius.')
        else:
            st.subheader(f'{len(ranked)} matching locations')
            st.caption('Estimated noise and crowding are forecasts, not live measurements. Verify opening hours, access restrictions and travel route independently. Kakao search results are limited by API pagination.')
            for i,r in ranked.iterrows():
                with st.container(border=True):
                    st.subheader(f"{i+1}. {r.location_name}")
                    st.caption(f'{r.location_type} · {r.address}')
                    a,b,c=st.columns(3)
                    a.metric('Concentration estimate',f'{r.predicted_concentration:.1f}/10')
                    b.metric('Recommendation score',f'{r.recommendation_score:.1f}/100')
                    c.metric('Distance (straight line)',f'{r.distance_km:.2f} km')
                    st.write(f'Estimated noise {r.noise_level:.1f}/5 · crowding {r.crowding_level:.1f}/5')
                    st.write(f'Noise compatibility {r.noise_match:.0%} · crowding compatibility {r.crowding_match:.0%}')
                    st.write(f'{r.history_kind.capitalize()} historical sessions: {r.historical_sessions}')
                    if not r.historical_sessions: st.caption('Cold start: no venue history. Type/time estimates used.')
                    if r.get('opening_hours'): st.caption('Published hours (not verified): '+r.opening_hours)
                    if r.get('website'): st.link_button('Open location page',r.website)
            display=ranked[['location_name','location_type','distance_km','predicted_concentration','recommendation_score','noise_level','crowding_level','historical_sessions','history_kind']].copy()
            if not live:
                st.download_button('Download demo rankings CSV',display.to_csv(index=False).encode('utf-8-sig'),'demo_rankings.csv','text/csv')

with feedback_tab:
    st.subheader('Record a real study session')
    st.write('Only submit a session that you actually completed. The observation is stored in a separate local SQLite database and is never added to the synthetic dataset.')
    state=st.session_state.get('recommendations')
    # Catalogue is available even without performing a search; live-only venues may be selected after search.
    options={r['location_id']:r for r in locations.to_dict('records')}
    reverse={v:k for k,v in mapping.items()}
    for id_,r in options.items(): r['provider_place_id']=reverse.get(id_,'')
    if state and state['mode']=='Live Kakao search' and not state['data'].empty:
        for r in state['data'].to_dict('records'): options[r['location_id']]=r
    id_=st.selectbox('Actual study location',list(options),format_func=lambda k: options[k]['location_name'])
    with st.form('completed_session',clear_on_submit=True):
        actual_type=st.selectbox('Actual location type',TYPES,index=TYPES.index(options[id_]['location_type']),key='actual_type_'+id_,help='Confirm the type you actually visited.')
        actual_date=st.date_input('Session date (KST)',value=DEFAULT_ACTUAL.date(),max_value=NOW.date())
        actual_time=st.time_input('Actual start (KST)',value=DEFAULT_ACTUAL.time().replace(second=0,microsecond=0),step=900)
        actual_duration=st.number_input('Actual duration (minutes)',15,720,60,15)
        actual_noise=st.slider('Observed noise',1,5,2)
        actual_crowd=st.slider('Observed crowding',1,5,2)
        concentration=st.slider('Your concentration after studying',1,10,7)
        confirmed=st.checkbox('I actually completed this study session; these ratings are my own observations.')
        submitted=st.form_submit_button('Save completed session')
    if submitted:
        if not confirmed: st.error('Only real completed observations may be saved.')
        else:
            try:
                save_feedback(id_,actual_type,options[id_].get('provider_place_id',''),datetime.combine(actual_date,actual_time),actual_duration,actual_noise,actual_crowd,concentration,NOW)
                st.success('Actual observation saved. Run a new recommendation search to use updated actual history.')
            except Exception as exc: st.error(str(exc))
    actual=load_feedback(mapping=mapping)
    st.metric('Actual recorded observations',len(actual))
    if len(actual): st.download_button('Export actual observations CSV',actual.to_csv(index=False).encode('utf-8-sig'),'actual_feedback.csv','text/csv')

with model_tab:
    report=artifact['report']
    st.subheader(f"Selected model: {report['selected_model']}")
    st.caption(f"Training source: {report['data_source']} · {report['n_sessions']} sessions. Selection by validation MAE with estimated conditions.")
    a,b,c=st.columns(3)
    a.metric('Test MAE (planned conditions)',f"{report['test_operational']['mae']:.3f}")
    b.metric('Test RMSE (planned conditions)',f"{report['test_operational']['rmse']:.3f}")
    c.metric('Naive test MAE',f"{report['test_mean_baseline']['mae']:.3f}")
    st.caption('Chronological 70/15/15 split; deployment retrained on all available training-source rows after evaluation. Holdout metrics are from the earlier evaluation model, not the final refit.')
    comp=pd.DataFrame(report['validation']).set_index('model')
    st.bar_chart(comp[['validation_mae']])
    st.dataframe(comp.round(4),use_container_width=True)
    st.write('Conditional metrics assume observed noise/crowding; operational metrics estimate them from past sessions. The type-only test simulates no venue history, not an independent evaluation on new physical venues.')
    st.write(f"Type-only test MAE: {report.get('test_type_only',{}).get('mae',float('nan')):.3f}")
    st.write('Ranking: 60% normalized concentration + 25% preference compatibility + 15% distance. Weights are unvalidated design choices.')

"""Opt-in browser geolocation and validation of search origins."""
from pathlib import Path
import math
from collections.abc import Mapping


def validate_coordinates(latitude, longitude):
    if isinstance(latitude, bool) or isinstance(longitude, bool):
        raise ValueError('Latitude and longitude must be numbers.')
    try:
        lat, lon = float(latitude), float(longitude)
    except (TypeError, ValueError, OverflowError) as exc:
        raise ValueError('Enter valid numeric latitude and longitude.') from exc
    if not (math.isfinite(lat) and math.isfinite(lon) and -90 <= lat <= 90 and -180 <= lon <= 180):
        raise ValueError('Latitude must be between -90 and 90; longitude between -180 and 180.')
    return lat, lon


def parse_browser_location(payload):
    """Return coordinates and accuracy only for a valid successful result."""
    if not isinstance(payload, Mapping) or payload.get('status') != 'ok':
        return None
    lat, lon = validate_coordinates(payload.get('latitude'), payload.get('longitude'))
    accuracy = payload.get('accuracy')
    try:
        accuracy = float(accuracy)
        if not math.isfinite(accuracy) or accuracy < 0:
            accuracy = None
    except (TypeError, ValueError, OverflowError):
        accuracy = None
    return lat, lon, accuracy


def browser_location(key='current_location'):
    """Local, bidirectional Streamlit component; no extra package or CDN."""
    from streamlit.components.v1 import declare_component
    component = declare_component('studysense_browser_location', path=str(Path(__file__).with_name('geolocation_frontend')))
    return component(key=key, default=None)


def map_points(ranked, origin):
    """Map search origin and candidates, even when zero candidates match."""
    import pandas as pd
    lat, lon = validate_coordinates(origin[0], origin[1])
    reference = pd.DataFrame([{'latitude': lat, 'longitude': lon, 'marker_color': '#2563EB', 'marker_size': 20}])
    if ranked.empty:
        return reference
    venues = ranked[['latitude', 'longitude']].copy()
    venues['marker_color'] = '#E05243'
    venues['marker_size'] = 15
    # Draw the search origin last, above any overlapping venue markers.
    return pd.concat([venues, reference], ignore_index=True)

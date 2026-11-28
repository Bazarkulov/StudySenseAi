'use strict';
// Streamlit Components v1 message protocol; no external scripts or services.
const button = document.getElementById('locate');
const status = document.getElementById('status');
const parentOrigin = window.location.origin;
let locating = false;
function send(type, data = {}) {
  window.parent.postMessage({isStreamlitMessage: true, type, ...data}, parentOrigin);
}
function resize() {
  send('streamlit:setFrameHeight', {height: Math.ceil(document.body.getBoundingClientRect().height + 4)});
}
function finish(value, message) {
  locating = false;
  button.disabled = false;
  button.textContent = 'Refresh my location';
  status.textContent = message;
  send('streamlit:setComponentValue', {value, dataType: 'json'});
  resize();
}
function failure(code, message) {
  finish({status: 'error', code, message, request_id: Date.now()}, message);
}
button.addEventListener('click', () => {
  if (locating) return;
  if (!window.isSecureContext) {
    failure('insecure', 'Location access requires localhost or HTTPS.');
    return;
  }
  if (!navigator.geolocation) {
    failure('unsupported', 'Geolocation is not available in this browser.');
    return;
  }
  locating = true;
  button.disabled = true;
  status.textContent = 'Getting your location...';
  // Invalidate the previous coordinates during a new request, so a search
  // cannot accidentally use an outdated position while waiting for permission.
  send('streamlit:setComponentValue', {value: {status: 'pending', request_id: Date.now()}, dataType: 'json'});
  resize();
  try {
    navigator.geolocation.getCurrentPosition(position => {
      const {latitude, longitude, accuracy} = position.coords;
      finish({status: 'ok', latitude, longitude, accuracy, timestamp: position.timestamp, request_id: Date.now()}, 'Location detected.');
    }, error => {
      const messages = {1: 'Location permission denied. Allow access in browser settings or enter coordinates.', 2: 'Location unavailable. Try again or enter coordinates.', 3: 'Location request timed out. Try again or enter coordinates.'};
      failure(String(error.code), messages[error.code] || 'Unable to retrieve location.');
    }, {enableHighAccuracy: true, timeout: 15000, maximumAge: 0});
  } catch (_) {
    failure('blocked', 'Location is blocked by browser or device settings.');
  }
});
window.addEventListener('message', event => {
  if (event.source !== window.parent || event.origin !== parentOrigin || event.data?.type !== 'streamlit:render') return;
  const theme = event.data.theme || {};
  if (theme.textColor) document.body.style.color = theme.textColor;
  if (theme.font) document.body.style.fontFamily = theme.font;
  button.disabled = Boolean(event.data.disabled) || locating;
  resize();
});
window.addEventListener('resize', resize);
send('streamlit:componentReady', {apiVersion: 1});
resize();

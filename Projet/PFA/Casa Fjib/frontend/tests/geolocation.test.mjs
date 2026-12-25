import test from 'node:test';
import assert from 'node:assert/strict';
import {
  COARSE_ACCURACY_M,
  LOCATION_ATTEMPTS,
  formatAccuracy,
  locationSuccessMessage,
  locationSupportIssue,
  requestPosition,
} from '../src/geolocation.js';

test('formatAccuracy renders metres and kilometres', () => {
  assert.equal(formatAccuracy(150), '±150 m');
  assert.equal(formatAccuracy(2500), '±2,5 km');
  assert.equal(formatAccuracy(5000), '±5 km');
  assert.equal(formatAccuracy(50000), '±50 km');
  assert.equal(formatAccuracy(null), null);
  assert.equal(formatAccuracy(NaN), null);
  assert.equal(formatAccuracy(0), null);
});

test('precise fix gets a confirmation message', () => {
  const msg = locationSuccessMessage(30);
  assert.match(msg, /Position trouvée/);
  assert.match(msg, /±30 m/);
  assert.doesNotMatch(msg, /approximative/);
});

test('coarse fix explains the approximation and laptop steps', () => {
  const msg = locationSuccessMessage(COARSE_ACCURACY_M + 3000);
  assert.match(msg, /Position approximative/);
  assert.match(msg, /±5 km/);
  assert.match(msg, /réseau \(IP\)/);
  assert.match(msg, /Windows\/macOS/);
  assert.match(msg, /Wi-Fi activé/);
});

test('locationSupportIssue reports insecure contexts first', () => {
  assert.equal(locationSupportIssue({ isSecureContext: false, hasGeolocation: false }), 'insecure');
  assert.equal(locationSupportIssue({ isSecureContext: false, hasGeolocation: true }), 'insecure');
});

test('locationSupportIssue handles missing geolocation and secure browsers', () => {
  assert.equal(locationSupportIssue({ isSecureContext: true, hasGeolocation: false }), 'unsupported');
  assert.equal(locationSupportIssue({ isSecureContext: true, hasGeolocation: true }), null);
  assert.equal(locationSupportIssue(), null);
});

test('missing accuracy still confirms the position', () => {
  assert.equal(locationSuccessMessage(undefined), '📍 Position trouvée. Point de départ mis à jour.');
});

test('LOCATION_ATTEMPTS tries precise first, then coarse', () => {
  assert.equal(LOCATION_ATTEMPTS.length, 2);
  assert.equal(LOCATION_ATTEMPTS[0].enableHighAccuracy, true);
  assert.equal(LOCATION_ATTEMPTS[1].enableHighAccuracy, false);
  // Windows lfsvc Wi-Fi positioning can take ~60s on High accuracy; do not give up
  // early or serve a stale cached coarse fix.
  assert.ok(LOCATION_ATTEMPTS[0].timeout >= 65000);
  assert.equal(LOCATION_ATTEMPTS[0].maximumAge, 0);
});

test('requestPosition resolves on first success with accuracy', async () => {
  const calls = [];
  const geo = {
    getCurrentPosition(ok, _err, opts) {
      calls.push(opts);
      ok({ coords: { latitude: 33.59221234, longitude: -7.61845678, accuracy: 42.4 } });
    },
  };
  const res = await requestPosition(geo);
  assert.deepEqual(res, {
    point: { lat: 33.592212, lon: -7.618457 },
    status: 'granted',
    accuracy: 42,
  });
  assert.equal(calls.length, 1);
});

test('requestPosition retries coarse after a TIMEOUT', async () => {
  const calls = [];
  const geo = {
    getCurrentPosition(ok, err, opts) {
      calls.push(opts.enableHighAccuracy);
      if (opts.enableHighAccuracy) {
        err({ code: 3, message: 'Timeout expired' });
        return;
      }
      ok({ coords: { latitude: 33.59, longitude: -7.62, accuracy: 5000 } });
    },
  };
  const res = await requestPosition(geo);
  assert.equal(res.status, 'granted');
  assert.equal(res.accuracy, 5000);
  assert.deepEqual(calls, [true, false]);
});

test('requestPosition retries after POSITION_UNAVAILABLE', async () => {
  let first = true;
  const geo = {
    getCurrentPosition(ok, err) {
      if (first) {
        first = false;
        err({ code: 2, message: 'Position unavailable' });
        return;
      }
      ok({ coords: { latitude: 33.59, longitude: -7.62, accuracy: 300 } });
    },
  };
  const res = await requestPosition(geo);
  assert.equal(res.status, 'granted');
  assert.equal(res.accuracy, 300);
});

test('requestPosition does not retry when permission is denied', async () => {
  let calls = 0;
  const geo = {
    getCurrentPosition(_ok, err) {
      calls += 1;
      err({ code: 1, message: 'User denied Geolocation' });
    },
  };
  const res = await requestPosition(geo);
  assert.deepEqual(res, { point: null, status: 'denied', accuracy: null });
  assert.equal(calls, 1);
});

test('requestPosition retries when a callback never fires, then gives up', async () => {
  let calls = 0;
  const geo = { getCurrentPosition() { calls += 1; } };
  const fast = [
    { enableHighAccuracy: true, timeout: 10 },
    { enableHighAccuracy: false, timeout: 10 },
  ];
  const res = await requestPosition(geo, { attempts: fast, watchdogGraceMs: 10 });
  assert.deepEqual(res, { point: null, status: 'unavailable', accuracy: null });
  assert.equal(calls, 2);
});

test('requestPosition retries coarse when the precise callback returns invalid coordinates', async () => {
  let first = true;
  const geo = {
    getCurrentPosition(ok) {
      if (first) {
        first = false;
        ok({ coords: { latitude: NaN, longitude: -7.6, accuracy: 10 } });
        return;
      }
      ok({ coords: { latitude: 33.59, longitude: -7.62, accuracy: 5000 } });
    },
  };
  const res = await requestPosition(geo);
  assert.equal(res.status, 'granted');
  assert.equal(res.accuracy, 5000);
  assert.deepEqual(res.point, { lat: 33.59, lon: -7.62 });
});

test('requestPosition survives a synchronous getCurrentPosition throw', async () => {
  const geo = {
    getCurrentPosition() {
      throw new Error('insecure context');
    },
  };
  const fast = [
    { enableHighAccuracy: true, timeout: 10 },
    { enableHighAccuracy: false, timeout: 10 },
  ];
  const res = await requestPosition(geo, { attempts: fast, watchdogGraceMs: 10 });
  assert.deepEqual(res, { point: null, status: 'unavailable', accuracy: null });
});

test('requestPosition without geolocation is unavailable', async () => {
  const res = await requestPosition(null);
  assert.deepEqual(res, { point: null, status: 'unavailable', accuracy: null });
});

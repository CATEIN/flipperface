// The face's phone side.
//
// Settings: the page (settings/page.html, packed into settings_page.js by
// tools/build_settings_page.py) is opened as a self-contained data: URL with the saved settings, the
// watch's animations, fonts and icons for its preview (flipper_data.js, from tools/build_assets.py)
// and the watch's platform. Its choices come back through "pebblejs://close#" and are sent to the
// watch, which keeps them.
//   ANIM_MASK  bit i set: animation i is in the rotation
//   ANIM_PIN   -1: rotate (Flipper's weighted pick, a new one every hour); >= 0: always this one
//   PAPER      background colour as a Pebble GColor argb byte (colour watches)
//   AWAKE      seconds to animate after the face opens or a flick; 255: always; 0: only on a flick
//   BUBBLES    1: show the dolphin's speech bubbles, 0: hide them
//   BEDTIME    hour the dolphin goes to bed (0-23), -1: never; WAKE_HOUR: the hour it gets up
//   MUSIC      1: the DJ dolphin while the phone plays music
//   SHOW_TEMP  1: the temperature next to the date
//
// Live data, through the Pebble app's plugin sources (Pebble.subscribeToSource):
//   TEMP           weather/location temperature, digits only ("72"; the watch adds the °), "" if none
//   MUSIC_PLAYING  music/track playing (built in on Android only), 1 or 0

var PAGE = require('./settings_page');
var DATA = require('./flipper_data');

var STORAGE_KEY = 'settings';
var COUNT = DATA.anims.length;
var ROTATION_COUNT = COUNT - 1;  // the last one (Bad Battery) only shows when the battery is low
var ALL = Math.pow(2, ROTATION_COUNT) - 1;
var PAPERS = [248, 249, 244, 252, 254, 255, 237, 219];
var AWAKES = [0, 10, 30, 60, 255];
var DEFAULTS = {mask: ALL, pin: -1, paper: 244, awake: 30, bubbles: true,
                bedtime: 23, wake: 7, music: true, temp: true};

function log(message) {
  console.log('[FlipperFace] ' + message);
}

function hour(value, fallback, allowOff) {
  var n = Math.round(Number(value));
  if (allowOff && n === -1) return -1;
  return n >= 0 && n < 24 ? n : fallback;
}

function flag(value, fallback) {
  return value === undefined ? fallback : !!value;
}

function clean(s) {
  s = s || {};
  var mask = Math.round(Number(s.mask));
  var pin = Math.round(Number(s.pin));
  return {
    mask: isNaN(mask) ? ALL : (mask & ALL) || ALL,
    pin: pin >= 0 && pin < COUNT ? pin : -1,
    paper: PAPERS.indexOf(Number(s.paper)) >= 0 ? Number(s.paper) : DEFAULTS.paper,
    awake: AWAKES.indexOf(Number(s.awake)) >= 0 ? Number(s.awake) : DEFAULTS.awake,
    bubbles: flag(s.bubbles, DEFAULTS.bubbles),
    bedtime: hour(s.bedtime, DEFAULTS.bedtime, true),
    wake: hour(s.wake, DEFAULTS.wake, false),
    music: flag(s.music, DEFAULTS.music),
    temp: flag(s.temp, DEFAULTS.temp)
  };
}

function loadSettings() {
  try {
    return clean(JSON.parse(localStorage.getItem(STORAGE_KEY)) || DEFAULTS);
  } catch (err) {
    return clean(DEFAULTS);
  }
}

function platform() {
  var info = Pebble.getActiveWatchInfo && Pebble.getActiveWatchInfo();
  return (info && info.platform) || 'emery';
}

function page(settings) {
  var html = PAGE
    .replace('__SETTINGS__', function() { return JSON.stringify(settings); })
    .replace('__DEFAULTS__', function() { return JSON.stringify(DEFAULTS); })
    .replace('__DATA__', function() { return JSON.stringify(DATA); })
    .replace('__PLATFORM__', function() { return JSON.stringify(platform()); });
  return 'data:text/html;charset=utf-8,' + encodeURIComponent(html);
}

// ---------------------------------------------------------------- messages to the watch
// One in flight at a time: the watch takes the next only after acknowledging the last.
var outbox = [];
var busy = false;

function queue(message) {
  outbox.push(message);
  pump();
}

function pump() {
  if (busy || !outbox.length) return;
  busy = true;
  var message = outbox[0];
  var tries = 0;
  function done() {
    outbox.shift();
    busy = false;
    pump();
  }
  (function attempt() {
    tries++;
    Pebble.sendAppMessage(message, done, function() {
      if (tries < 3) setTimeout(attempt, 400 * tries);
      else { log('dropped ' + JSON.stringify(message)); done(); }
    });
  })();
}

function sendSettings(settings) {
  queue({
    ANIM_MASK: settings.mask,
    ANIM_PIN: settings.pin,
    PAPER: settings.paper,
    AWAKE: settings.awake,
    BUBBLES: settings.bubbles ? 1 : 0,
    BEDTIME: settings.bedtime,
    WAKE_HOUR: settings.wake,
    MUSIC: settings.music ? 1 : 0,
    SHOW_TEMP: settings.temp ? 1 : 0
  });
}

// ---------------------------------------------------------------- live data (plugin sources)
var lastTemp = null;
var lastPlaying = null;

/** "72°F", "-3 °C", "21°" -> "72", "-3", "21"; anything else -> "". */
function tempDigits(text) {
  var m = /(-?\d+)/.exec(text || '');
  return m ? m[1] : '';
}

function sendTemp(temp) {
  if (temp === lastTemp) return;
  lastTemp = temp;
  queue({TEMP: temp});
}

function sendPlaying(playing) {
  if (playing === lastPlaying) return;
  lastPlaying = playing;
  queue({MUSIC_PLAYING: playing ? 1 : 0});
}

function shape(properties, name, kind) {
  var property = properties && properties[name];
  return property && property[kind];
}

function subscribe() {
  if (typeof Pebble.subscribeToSource !== 'function') {
    log('this Pebble app has no plugin sources: no weather or music');
    return;
  }
  Pebble.subscribeToSource({
    category: 'weather',
    item: 'location',
    properties: ['temperature'],
    onData: function(envelope) {
      var place = envelope.instances && envelope.instances[0];
      var text = shape(place && place.properties, 'temperature', 'shortText');
      sendTemp(tempDigits(text && text.text));
    },
    onError: function(err) { log('weather: ' + (err && err.code)); }
  });
  Pebble.subscribeToSource({
    category: 'music',
    item: 'track',
    properties: ['playing'],
    onData: function(envelope) {
      var track = envelope.instances && envelope.instances[0];
      var properties = track && track.properties;
      var bool = shape(properties, 'playing', 'boolean');
      var text = shape(properties, 'playing', 'shortText');
      var playing = bool ? !!bool.value : !!(text && text.text === 'Playing');
      sendPlaying(playing);
    },
    // Not available on iPhone: the face just never sees music.
    onError: function(err) { log('music: ' + (err && err.code)); }
  });
}

Pebble.addEventListener('ready', function() {
  subscribe();
});

Pebble.addEventListener('showConfiguration', function() {
  Pebble.openURL(page(loadSettings()));
});

Pebble.addEventListener('webviewclosed', function(e) {
  if (!e.response) return;  // closed without saving
  var chosen;
  try {
    chosen = JSON.parse(decodeURIComponent(e.response));
  } catch (err) {
    log('bad settings response: ' + e.response);
    return;
  }
  var settings = clean(chosen);
  localStorage.setItem(STORAGE_KEY, JSON.stringify(settings));
  sendSettings(settings);
});

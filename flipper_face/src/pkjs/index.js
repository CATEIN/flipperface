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
//   SLEEP_MODE what puts the dolphin to bed: 0 nothing, 1 the schedule or Health seeing you asleep,
//              2 the schedule only, 3 Health only
//   BED_MIN, WAKE_MIN                  the schedule, minutes after midnight
//   WEEKEND, BED_MIN_WEEKEND, WAKE_MIN_WEEKEND   1: Fri/Sat nights (Sat/Sun mornings) use these
//   MUSIC      1: the DJ dolphin while the phone plays music, with the song and artist
//   SHOW_TEMP  1: the temperature next to the date
//
// Live data, through the Pebble app's plugin sources (Pebble.subscribeToSource):
//   TEMP           weather/location temperature, digits only ("72"; the watch adds the °), "" if none
//   MUSIC_PLAYING  music/track playing (built in on Android only), 1 or 0
//   MUSIC_TITLE, MUSIC_ARTIST  its title and artist, in the ASCII Flipper's fonts have

var PAGE = require('./settings_page');
var DATA = require('./flipper_data');

var STORAGE_KEY = 'settings';
var COUNT = DATA.anims.length;
var ROTATION_COUNT = COUNT - 1;  // the last one (Bad Battery) only shows when the battery is low
var ALL = Math.pow(2, ROTATION_COUNT) - 1;
var PAPERS = [248, 249, 244, 252, 254, 255, 237, 219];
var AWAKES = [0, 10, 30, 60, 255];
var SLEEP_MODES = [0, 1, 2, 3];
var DEFAULTS = {mask: ALL, pin: -1, paper: 244, awake: 30, bubbles: true,
                sleep: 1, bed: 23 * 60, wake: 7 * 60, weekend: false, bedWe: 24 * 60 + 30, wakeWe: 9 * 60,
                music: true, temp: true};

function log(message) {
  console.log('[FlipperFace] ' + message);
}

/** Minutes after midnight, 0-1439 (24:30 counts as 00:30). */
function minutes(value, fallback) {
  var n = Math.round(Number(value));
  return isNaN(n) || value === null || value === undefined ? fallback : ((n % 1440) + 1440) % 1440;
}

/** 1.1 kept whole hours (bedtime -1: off): carry them over. */
function migrate(s) {
  if (s.sleep !== undefined || s.bedtime === undefined) return s;
  var bedtime = Number(s.bedtime);
  s.sleep = bedtime < 0 ? 0 : 1;
  if (bedtime >= 0) s.bed = bedtime * 60;
  if (s.wake !== undefined) s.wake = Number(s.wake) * 60;
  return s;
}

function flag(value, fallback) {
  return value === undefined ? fallback : !!value;
}

function clean(s) {
  s = migrate(s || {});
  var mask = Math.round(Number(s.mask));
  var pin = Math.round(Number(s.pin));
  return {
    mask: isNaN(mask) ? ALL : (mask & ALL) || ALL,
    pin: pin >= 0 && pin < COUNT ? pin : -1,
    paper: PAPERS.indexOf(Number(s.paper)) >= 0 ? Number(s.paper) : DEFAULTS.paper,
    awake: AWAKES.indexOf(Number(s.awake)) >= 0 ? Number(s.awake) : DEFAULTS.awake,
    bubbles: flag(s.bubbles, DEFAULTS.bubbles),
    sleep: SLEEP_MODES.indexOf(Number(s.sleep)) >= 0 ? Number(s.sleep) : DEFAULTS.sleep,
    bed: minutes(s.bed, DEFAULTS.bed),
    wake: minutes(s.wake, DEFAULTS.wake),
    weekend: flag(s.weekend, DEFAULTS.weekend),
    bedWe: minutes(s.bedWe, DEFAULTS.bedWe % 1440),
    wakeWe: minutes(s.wakeWe, DEFAULTS.wakeWe),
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
    SLEEP_MODE: settings.sleep,
    BED_MIN: settings.bed,
    WAKE_MIN: settings.wake,
    WEEKEND: settings.weekend ? 1 : 0,
    BED_MIN_WEEKEND: settings.bedWe,
    WAKE_MIN_WEEKEND: settings.wakeWe,
    MUSIC: settings.music ? 1 : 0,
    SHOW_TEMP: settings.temp ? 1 : 0
  });
}

// ---------------------------------------------------------------- live data (plugin sources)
var lastTemp = null;
var lastPlaying = null;
var lastTrack = null;

/** Flipper's fonts are ASCII: drop accents ("Beyoncé" -> "Beyonce"), turn the rest into "?". */
function ascii(text, max) {
  text = String(text || '');
  if (text === '?') return '';  // the source's stand-in for "unknown"
  if (text.normalize) text = text.normalize('NFD').replace(/[\u0300-\u036f]/g, '');
  text = text.replace(/[\u2018\u2019]/g, "'").replace(/[\u201c\u201d]/g, '"')
             .replace(/[\u2013\u2014]/g, '-').replace(/\u2026/g, '...')
             .replace(/[\ud800-\udfff️]/g, '')  // emoji and the like: just drop them
             .replace(/[^\x20-\x7e]/g, '?').replace(/\s+/g, ' ').trim();
  return text.length > max ? text.slice(0, max) : text;
}

function sendTrack(title, artist) {
  var key = title + '\n' + artist;
  if (key === lastTrack) return;
  lastTrack = key;
  queue({MUSIC_TITLE: title, MUSIC_ARTIST: artist});
}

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
    properties: ['playing', 'title', 'artist'],
    onData: function(envelope) {
      var track = envelope.instances && envelope.instances[0];
      var properties = track && track.properties;
      var bool = shape(properties, 'playing', 'boolean');
      var text = shape(properties, 'playing', 'shortText');
      var playing = bool ? !!bool.value : !!(text && text.text === 'Playing');
      var title = shape(properties, 'title', 'longText') || shape(properties, 'title', 'shortText');
      var artist = shape(properties, 'artist', 'longText') || shape(properties, 'artist', 'shortText');
      // the words first, so the watch has them when the DJ comes on
      sendTrack(ascii(title && title.text, 46), ascii(artist && artist.text, 46));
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

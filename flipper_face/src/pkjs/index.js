// Settings for the Pebble phone app. The page (settings/page.html, packed into settings_page.js by
// tools/build_settings_page.py) is opened as a self-contained data: URL with the saved settings, the
// watch's animations, fonts and icons for its preview (flipper_data.js, from tools/build_assets.py)
// and the watch's platform. Its choices come back through "pebblejs://close#" and are sent to the
// watch, which keeps them.
//   ANIM_MASK  bit i set: animation i is in the rotation
//   ANIM_PIN   -1: rotate (Flipper's weighted pick, a new one every hour); >= 0: always this one
//   PAPER      background colour as a Pebble GColor argb byte (colour watches)
//   AWAKE      seconds to animate after the face opens or a flick; 255: always; 0: only on a flick
//   BUBBLES    1: show the dolphin's speech bubbles, 0: hide them

var PAGE = require('./settings_page');
var DATA = require('./flipper_data');

var STORAGE_KEY = 'settings';
var COUNT = DATA.anims.length;
var ROTATION_COUNT = COUNT - 1;  // the last one (Bad Battery) only shows when the battery is low
var ALL = Math.pow(2, ROTATION_COUNT) - 1;
var PAPERS = [248, 249, 244, 252, 254, 255, 237, 219];
var AWAKES = [0, 10, 30, 60, 255];
var DEFAULTS = {mask: ALL, pin: -1, paper: 244, awake: 30, bubbles: true};

function clean(s) {
  s = s || {};
  var mask = Math.round(Number(s.mask));
  var pin = Math.round(Number(s.pin));
  return {
    mask: isNaN(mask) ? ALL : (mask & ALL) || ALL,
    pin: pin >= 0 && pin < COUNT ? pin : -1,
    paper: PAPERS.indexOf(Number(s.paper)) >= 0 ? Number(s.paper) : DEFAULTS.paper,
    awake: AWAKES.indexOf(Number(s.awake)) >= 0 ? Number(s.awake) : DEFAULTS.awake,
    bubbles: s.bubbles === undefined ? DEFAULTS.bubbles : !!s.bubbles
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

function send(settings) {
  Pebble.sendAppMessage({
    ANIM_MASK: settings.mask,
    ANIM_PIN: settings.pin,
    PAPER: settings.paper,
    AWAKE: settings.awake,
    BUBBLES: settings.bubbles ? 1 : 0
  }, null, function() {
    console.log('Could not send settings to the watch');
  });
}

Pebble.addEventListener('showConfiguration', function() {
  Pebble.openURL(page(loadSettings()));
});

Pebble.addEventListener('webviewclosed', function(e) {
  if (!e.response) return;  // closed without saving
  var chosen;
  try {
    chosen = JSON.parse(decodeURIComponent(e.response));
  } catch (err) {
    console.log('Bad settings response: ' + e.response);
    return;
  }
  var settings = clean(chosen);
  localStorage.setItem(STORAGE_KEY, JSON.stringify(settings));
  send(settings);
});

// Writes build/settings_<platform>.html: the settings page filled in as index.js does, for a browser.
// Usage: node tools/settings_test_page.js <platform>
var fs = require('fs'), path = require('path');
var root = path.join(__dirname, '..');
var PAGE = require(path.join(root, 'flipper_face/src/pkjs/settings_page.js'));
var DATA = require(path.join(root, 'flipper_face/src/pkjs/flipper_data.js'));
var p = process.argv[2] || 'emery';
var DEFAULTS = {mask: Math.pow(2, DATA.anims.length - 1) - 1, pin: -1, paper: 244, awake: 30, bubbles: true, bedtime: 23, wake: 7, music: true, temp: true};
var html = PAGE.replace('__SETTINGS__', function() { return JSON.stringify(DEFAULTS); })
  .replace('__DEFAULTS__', function() { return JSON.stringify(DEFAULTS); })
  .replace('__DATA__', function() { return JSON.stringify(DATA); })
  .replace('__PLATFORM__', function() { return JSON.stringify(p); });
fs.writeFileSync(path.join(root, 'build', 'settings_' + p + '.html'), html);

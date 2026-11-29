// Writes build/settings_<platform>.html: the settings page filled in as index.js does, for a browser.
// Usage: node tools/settings_test_page.js <platform> [day|music|night]   (the preview scene to open on)
var fs = require('fs'), path = require('path');
var root = path.join(__dirname, '..');
var PAGE = require(path.join(root, 'flipper_face/src/pkjs/settings_page.js'));
var DATA = require(path.join(root, 'flipper_face/src/pkjs/flipper_data.js'));
var p = process.argv[2] || 'emery';
var DEFAULTS = {mask: Math.pow(2, DATA.anims.length - 1) - 1, pin: -1, paper: 244, awake: 30, bubbles: true, sleep: 1, bed: 1380, wake: 420, weekend: true, bedWe: 30, wakeWe: 540, music: true, temp: true};
var html = PAGE.replace('__SETTINGS__', function() { return JSON.stringify(DEFAULTS); })
  .replace('__DEFAULTS__', function() { return JSON.stringify(DEFAULTS); })
  .replace('__DATA__', function() { return JSON.stringify(DATA); })
  .replace('__PLATFORM__', function() { return JSON.stringify(p); });
var scene = process.argv[3];
if (scene) {
  html = html.replace('</body>', '<script>document.querySelector("[data-s=' + scene + ']").click();</script></body>');
}
fs.writeFileSync(path.join(root, 'build', 'settings_' + p + (scene ? '_' + scene : '') + '.html'), html);

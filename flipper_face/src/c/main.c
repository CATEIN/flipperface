// Flipper Face: the Flipper Zero desktop (status bar + dolphin animations) as a Pebble watchface.
// Art, fonts and the animation/bubble logic come from github.com/flipperdevices/flipperzero-firmware
// (see tools/build_assets.py). Everything is drawn in Flipper pixels, each one an S x S block.
#include <pebble.h>
#include "gen_assets.h"

// ------------------------------------------------------------------ layout per watch
#if defined(PBL_PLATFORM_EMERY)        // Time 2: 200 x 228
#define DESK_W 100                     // Flipper pixels of the 128-wide scene that are shown
#define DESK_S 2
#define TIME_S 3
#define DATE_S 2
#elif defined(PBL_PLATFORM_GABBRO)     // Round 2: 260 x 260
#define DESK_W 112
#define DESK_S 2
#define TIME_S 2
#define DATE_S 2
#else                                  // Pebble 2 Duo: 144 x 168
#define DESK_W 128
#define DESK_S 1
#define TIME_S 2
#define DATE_S 2
#endif
#define DESK_H 64

#if DESK_W == 128
#define SB_INK I_SB_INK_128
#define SB_FILL I_SB_FILL_128
#elif DESK_W == 112
#define SB_INK I_SB_INK_112
#define SB_FILL I_SB_FILL_112
#else
#define SB_INK I_SB_INK_100
#define SB_FILL I_SB_FILL_100
#endif

#define AWAKE_ALWAYS 255  // settings.awake: keep animating
#define ACTIVE_SHIFT 2     // as Flipper: ticks between the "button press" and the active frames

// ------------------------------------------------------------------ framebuffer canvas
enum { INK = 1, PAPER = 0 };       // Flipper ColorBlack / ColorWhite
enum { MODE_SOLID, MODE_INK, MODE_PAPER };  // bitmap: both colours / set bits black / set bits white

typedef struct { uint8_t *data; int16_t min_x, max_x; } Row;
static Row *s_rows;
static int s_fb_w, s_fb_h;
static bool s_fb_8bit;
static uint8_t s_ink_argb, s_paper_argb;

// Current mapping from Flipper pixels to screen pixels, and the clip (in Flipper pixels).
static int s_scale = 1, s_ox, s_oy;
static int s_clip_x0, s_clip_y0, s_clip_x1, s_clip_y1;

static void canvas_set(int ox, int oy, int scale, int w, int h) {
  s_ox = ox;
  s_oy = oy;
  s_scale = scale;
  s_clip_x0 = 0;
  s_clip_y0 = 0;
  s_clip_x1 = w;
  s_clip_y1 = h;
}

static void fill_screen_rect(int x0, int y0, int w, int h, int color) {
  int y1 = y0 + h, x1 = x0 + w;
  if (y0 < 0) y0 = 0;
  if (y1 > s_fb_h) y1 = s_fb_h;
  for (int y = y0; y < y1; y++) {
    const Row *r = &s_rows[y];
    int a = x0 < r->min_x ? r->min_x : x0;
    int b = x1 - 1 > r->max_x ? r->max_x : x1 - 1;
    if (a > b) continue;
    if (s_fb_8bit) {
      memset(r->data + a, color ? s_ink_argb : s_paper_argb, b - a + 1);
    } else {
      for (int x = a; x <= b; x++) {
        if (color) r->data[x >> 3] &= ~(1 << (x & 7));
        else r->data[x >> 3] |= 1 << (x & 7);
      }
    }
  }
}

static void dot(int x, int y, int color) {
  if (x < s_clip_x0 || y < s_clip_y0 || x >= s_clip_x1 || y >= s_clip_y1) return;
  fill_screen_rect(s_ox + x * s_scale, s_oy + y * s_scale, s_scale, s_scale, color);
}

static void box(int x, int y, int w, int h, int color) {
  if (x < s_clip_x0) { w -= s_clip_x0 - x; x = s_clip_x0; }
  if (y < s_clip_y0) { h -= s_clip_y0 - y; y = s_clip_y0; }
  if (x + w > s_clip_x1) w = s_clip_x1 - x;
  if (y + h > s_clip_y1) h = s_clip_y1 - y;
  if (w <= 0 || h <= 0) return;
  fill_screen_rect(s_ox + x * s_scale, s_oy + y * s_scale, w * s_scale, h * s_scale, color);
}

static void line(int x0, int y0, int x1, int y1, int color) {
  int dx = abs(x1 - x0), sx = x0 < x1 ? 1 : -1;
  int dy = -abs(y1 - y0), sy = y0 < y1 ? 1 : -1;
  int err = dx + dy;
  for (;;) {
    dot(x0, y0, color);
    if (x0 == x1 && y0 == y1) break;
    int e2 = 2 * err;
    if (e2 >= dy) { err += dy; x0 += sx; }
    if (e2 <= dx) { err += dx; y0 += sy; }
  }
}

// u8g2_DrawRFrame with r = 1: a rectangle without its corner pixels.
static void rframe(int x, int y, int w, int h) {
  box(x + 1, y, w - 2, 1, INK);
  box(x + 1, y + h - 1, w - 2, 1, INK);
  box(x, y + 1, 1, h - 2, INK);
  box(x + w - 1, y + 1, 1, h - 2, INK);
}

// XBM-style bits (LSB first), `stride` bytes a row, drawn at (x, y) starting from column sx.
static void bits(int x, int y, int w, int h, int stride, int sx, const uint8_t *data, int mode) {
  for (int row = 0; row < h; row++) {
    const uint8_t *p = data + row * stride;
    int run_start = -1, run_color = 0;
    for (int col = 0; col <= w; col++) {
      int c = -1;  // -1: leave the pixel as it is
      if (col < w) {
        int bx = sx + col;
        int set = p[bx >> 3] >> (bx & 7) & 1;
        if (mode == MODE_SOLID) c = set ? INK : PAPER;
        else if (set) c = mode == MODE_INK ? INK : PAPER;
      }
      if (c != run_color || run_start < 0 || c < 0) {
        if (run_start >= 0 && run_color >= 0) box(x + run_start, y + row, col - run_start, 1, run_color);
        run_start = c >= 0 ? col : -1;
        run_color = c;
      }
    }
  }
}

static void icon(int x, int y, const FIcon *ic, int mode) {
  bits(x, y, ic->w, ic->h, (ic->w + 7) / 8, 0, ic->bits, mode);
}

// ------------------------------------------------------------------ text (u8g2 fonts)
static const FGlyph *glyph(const FFont *f, char c) {
  if (c < 32 || c > 126) return NULL;
  const FGlyph *g = &f->glyphs[c - 32];
  return g->dx || g->w ? g : NULL;
}

// Flipper's fonts are ASCII only: DEG ('\x7f') draws a 3x3 degree ring at cap height.
#define DEG '\x7f'
#define DEG_DX 4

// u8g2_GetStrWidth: the advances, with the last glyph counted by its ink instead.
static int str_width(const FFont *f, const char *s) {
  int w = 0;
  const FGlyph *last = NULL;
  bool last_deg = false;
  for (; *s && *s != '\n'; s++) {
    if (*s == DEG) {
      w += DEG_DX;
      last = NULL;
      last_deg = true;
      continue;
    }
    const FGlyph *g = glyph(f, *s);
    if (!g) continue;
    w += g->dx;
    last = g;
    last_deg = false;
  }
  if (last && last->w) w += last->w + last->xo - last->dx;
  if (last_deg) w -= DEG_DX - 3;
  return w;
}

// Transparent text with its baseline at y (u8g2 font mode 1).
static void dot(int x, int y, int color);

static void draw_str(const FFont *f, int x, int y, const char *s, int color) {
  for (; *s && *s != '\n'; s++) {
    if (*s == DEG) {
      int top = y - f->ascent;
      dot(x + 1, top, color);
      dot(x, top + 1, color);
      dot(x + 2, top + 1, color);
      dot(x + 1, top + 2, color);
      x += DEG_DX;
      continue;
    }
    const FGlyph *g = glyph(f, *s);
    if (!g) continue;
    if (g->w) {
      bits(x + g->xo, y - (g->h + g->yo), g->w, g->h, (g->w + 7) / 8, 0, f->bits + g->off,
           color == INK ? MODE_INK : MODE_PAPER);
    }
    x += g->dx;
  }
}

static int font_height(const FFont *f) {
  // canvas_current_font_height(): haxrcorp gets one extra row.
  return f->height + (f == &FONT_SECONDARY ? 1 : 0);
}

// ------------------------------------------------------------------ animation data
typedef struct {
  uint8_t w, h, n_frames, passive, active, active_cycles, frame_rate, active_cooldown;
  uint16_t duration;
  uint8_t order_len, ink_x0, ink_x1, ink_cx, n_bubbles, pad;
} __attribute__((packed)) AnimHeader;

typedef struct {
  uint8_t slot;
  int8_t x, y;
  uint8_t align_h, align_v, start, end;
  const char *text;  // NUL terminated copy
  int8_t next;       // next bubble of the same slot, -1 at the end
} Bubble;

enum { AL_LEFT = 0, AL_RIGHT = 1, AL_CENTER = 2 };  // horizontal
enum { AL_TOP = 0, AL_BOTTOM = 1 };                 // vertical (AL_CENTER shared)

#define FRAME_STRIDE 16
#define FRAME_BYTES (FRAME_STRIDE * DESK_H)

static ResHandle s_res;
static AnimHeader s_hdr;
static uint8_t s_order[255];
static uint32_t *s_offsets;
static uint32_t s_data_start;
static Bubble *s_bubbles;
static char *s_bubble_text;
static uint8_t s_frame0[FRAME_BYTES], s_frame[FRAME_BYTES];
static int s_frame_loaded = -1;
static int s_anim = -1;
static int s_crop_x;
static time_t s_anim_started;

// Flipper's BubbleAnimationViewModel
static uint8_t s_current_frame, s_active_cycle, s_active_shift;
static int s_bubble = -1;
static uint32_t s_active_ended_at;  // ms
static bool s_has_active_ended;
static int s_active_bubbles, s_passive_bubbles;

static AppTimer *s_timer;
static time_t s_awake_until;

static uint32_t now_ms(void) {
  time_t s;
  uint16_t ms;
  time_ms(&s, &ms);
  return (uint32_t)s * 1000 + ms;
}

static void unlzss(const uint8_t *in, size_t in_len, uint8_t *out, size_t out_len) {
  size_t i = 0, o = 0;
  while (o < out_len && i < in_len) {
    uint8_t flags = in[i++];
    for (int bit = 0; bit < 8 && o < out_len && i < in_len; bit++) {
      if (flags >> bit & 1) {
        out[o++] = in[i++];
      } else {
        int off = (in[i] | (in[i + 1] & 7) << 8) + 1;
        int len = (in[i + 1] >> 3) + 3;
        i += 2;
        while (len-- && o < out_len) {
          out[o] = o >= (size_t)off ? out[o - off] : 0;
          o++;
        }
      }
    }
  }
}

static void decode_frame(int idx, uint8_t *out) {
  size_t size = (s_hdr.w + 7) / 8 * s_hdr.h;
  uint32_t a = s_offsets[idx], b = s_offsets[idx + 1];
  uint8_t *blob = malloc(b - a);
  if (!blob) return;
  resource_load_byte_range(s_res, s_data_start + a, blob, b - a);
  unlzss(blob, b - a, out, size);
  free(blob);
  if (idx) {
    for (size_t i = 0; i < size; i++) out[i] ^= s_frame0[i];
  }
}

static void unload_anim(void) {
  free(s_offsets);
  free(s_bubbles);
  free(s_bubble_text);
  s_offsets = NULL;
  s_bubbles = NULL;
  s_bubble_text = NULL;
}

static int pick_bubble(bool active);

static void load_anim(int which) {
  unload_anim();
  s_anim = which;
  s_res = resource_get_handle(ANIM_RES[which]);
  size_t pos = 0;
  resource_load_byte_range(s_res, pos, (uint8_t *)&s_hdr, sizeof(s_hdr));
  pos += sizeof(s_hdr);
  resource_load_byte_range(s_res, pos, s_order, s_hdr.order_len);
  pos += s_hdr.order_len;
  s_offsets = malloc(4 * (s_hdr.n_frames + 1));
  resource_load_byte_range(s_res, pos, (uint8_t *)s_offsets, 4 * (s_hdr.n_frames + 1));
  pos += 4 * (s_hdr.n_frames + 1);

  // Bubbles: an 8-byte record then the text. Find their total size first.
  size_t bubbles_start = pos, text_total = 0;
  for (int i = 0; i < s_hdr.n_bubbles; i++) {
    uint8_t rec[8];
    resource_load_byte_range(s_res, pos, rec, 8);
    pos += 8 + rec[7];
    text_total += rec[7] + 1;
  }
  s_data_start = pos;
  s_bubbles = calloc(s_hdr.n_bubbles ? s_hdr.n_bubbles : 1, sizeof(Bubble));
  s_bubble_text = malloc(text_total + 1);
  char *t = s_bubble_text;
  pos = bubbles_start;
  s_active_bubbles = s_passive_bubbles = 0;
  for (int i = 0; i < s_hdr.n_bubbles; i++) {
    uint8_t rec[8];
    resource_load_byte_range(s_res, pos, rec, 8);
    resource_load_byte_range(s_res, pos + 8, (uint8_t *)t, rec[7]);
    t[rec[7]] = 0;
    Bubble *b = &s_bubbles[i];
    *b = (Bubble){rec[0], (int8_t)rec[1], (int8_t)rec[2], rec[3], rec[4], rec[5], rec[6], t, -1};
    t += rec[7] + 1;
    pos += 8 + rec[7];
    bool head = true;
    for (int j = i - 1; j >= 0; j--) {
      if (s_bubbles[j].slot == b->slot) {
        if (s_bubbles[j].next < 0) s_bubbles[j].next = i;
        head = false;
        break;
      }
    }
    // only the first bubble of a slot starts a sequence
    if (head) {
      if (b->start < s_hdr.passive) s_passive_bubbles++;
      else s_active_bubbles++;
    }
  }

  // Show DESK_W of the 128 columns, centred on the ink.
  int crop = s_hdr.ink_cx - DESK_W / 2;
  if (crop > s_hdr.w - DESK_W) crop = s_hdr.w - DESK_W;
  if (crop < 0) crop = 0;
  s_crop_x = crop;

  decode_frame(0, s_frame0);
  s_frame_loaded = -1;
  s_current_frame = 0;
  s_active_cycle = 0;
  s_active_shift = 0;
  s_has_active_ended = false;
  s_bubble = pick_bubble(false);
  s_anim_started = time(NULL);
}

static bool is_head(int i) {
  for (int j = 0; j < i; j++) {
    if (s_bubbles[j].slot == s_bubbles[i].slot) return false;
  }
  return true;
}

// bubble_animation_pick_bubble()
static int pick_bubble(bool active) {
  int count = active ? s_active_bubbles : s_passive_bubbles;
  if (!count) return -1;
  int index = (rand() & 0xFF);
  if (!index) index = 3;
  index %= count;
  int found = -1;
  for (int i = 0; i < s_hdr.n_bubbles; i++) {
    if (!is_head(i)) continue;
    if ((s_bubbles[i].start < s_hdr.passive) ^ active) {
      if (!index) found = i;
      --index;
    }
  }
  return found;
}

static int frame_index(void) {
  int i = s_current_frame < s_hdr.passive
              ? s_current_frame
              : (s_current_frame - s_hdr.passive) % s_hdr.active + s_hdr.passive;
  return s_order[i];
}

// bubble_animation_next_frame()
static void next_frame(void) {
  if (s_current_frame < s_hdr.passive) {
    s_current_frame = (s_current_frame + 1) % s_hdr.passive;
  } else {
    ++s_current_frame;
    s_active_cycle += !((s_current_frame - s_hdr.passive) % s_hdr.active);
    if (s_active_cycle >= s_hdr.active_cycles) {
      s_active_cycle = 0;
      s_current_frame = 0;
      s_bubble = pick_bubble(false);
      s_active_ended_at = now_ms();
      s_has_active_ended = true;
    }
    if (s_bubble >= 0 && s_current_frame > s_bubbles[s_bubble].end) {
      s_bubble = s_bubbles[s_bubble].next;
    }
  }
}

static void activate_right_now(void) {
  if (s_hdr.active > 0) {
    s_current_frame = s_hdr.passive;
    s_bubble = pick_bubble(true);
  }
}

// bubble_animation_activate(view, false): what a button press does on the Flipper.
static void activate(void) {
  if (s_hdr.active == 0) return;
  if (s_has_active_ended && s_active_ended_at + s_hdr.active_cooldown * 1000 > now_ms()) return;
  if (s_active_shift) return;
  if (s_current_frame >= s_hdr.passive) return;
  s_active_shift = ACTIVE_SHIFT;
}

// ------------------------------------------------------------------ settings
// Sent by the phone (src/pkjs/index.js) and kept on the watch.
#define SETTINGS_KEY 1
#define DEFAULT_MASK ((1u << ANIM_BAD_BATTERY) - 1)
typedef struct {
  uint32_t mask;  // bit i: animation i is in the rotation
  int8_t pin;     // >= 0: always show this animation
  uint8_t paper;  // background GColor (argb), colour watches
  uint8_t awake;  // seconds to animate after opening / a flick; AWAKE_ALWAYS: always
  uint8_t hide_bubbles;  // 1: no speech bubbles (0, the old padding byte, shows them)
  // Added in 1.1; older saved settings are shorter and keep these defaults.
  uint8_t bedtime;    // 1.1's whole-hour bedtime (BEDTIME_OFF: never); only read to fill in 1.2's
  uint8_t wake_hour;  // 1.1's wake-up hour, likewise
  uint8_t music;      // 1: the DJ dolphin while the phone plays music
  uint8_t show_temp;  // 1: the temperature from the phone's weather plugin
  // Added in 1.2.
  uint8_t sleep_mode;     // SLEEP_*: what puts the dolphin to bed
  uint8_t weekend;        // 1: Friday and Saturday nights use bed_min[1] / wake_min[1]
  uint16_t bed_min[2];    // bedtime, minutes after midnight: [0] other nights, [1] weekend nights
  uint16_t wake_min[2];   // wake-up time, likewise ([1]: Saturday and Sunday mornings)
} Settings;
#define BEDTIME_OFF 255
enum { SLEEP_OFF, SLEEP_BOTH, SLEEP_SCHEDULE, SLEEP_HEALTH };
static Settings s_settings = {DEFAULT_MASK, -1, GColorOrangeARGB8, 30, 0, 23, 7, 1, 1,
                              SLEEP_BOTH, 0, {23 * 60, 23 * 60}, {7 * 60, 7 * 60}};

// 1.1 kept whole hours: carry them over the first time 1.2 starts.
static void migrate_settings(int bytes_read) {
  if (bytes_read <= 0 || (size_t)bytes_read > offsetof(Settings, sleep_mode)) return;
  s_settings.sleep_mode = s_settings.bedtime == BEDTIME_OFF ? SLEEP_OFF : SLEEP_BOTH;
  if (s_settings.bedtime < 24) s_settings.bed_min[0] = s_settings.bed_min[1] = s_settings.bedtime * 60;
  if (s_settings.wake_hour < 24) s_settings.wake_min[0] = s_settings.wake_min[1] = s_settings.wake_hour * 60;
}

// The temperature from the phone ("72"; drawn as 72°), kept so the face has it on launch.
#define WEATHER_KEY 2
#define WEATHER_MAX_AGE (3 * 60 * 60)
typedef struct {
  char temp[8];
  uint32_t at;
} Weather;
static Weather s_weather;

// ------------------------------------------------------------------ watch state
static Window *s_window;
static Layer *s_layer;
static struct tm s_now;
static BatteryChargeState s_batt;
static bool s_connected;
static bool s_music_playing;  // from the phone's music source (Android)
static char s_title[48], s_artist[48];  // what's playing (ASCII, cleaned up by the phone)
static int s_context = -1;    // animation forced by what's going on (-1: the normal rotation)

static void schedule(void);

static void timer_cb(void *ctx) {
  s_timer = NULL;
  bool activate_now = false;
  if (s_active_shift > 0) activate_now = (--s_active_shift == 0);
  if (activate_now) activate_right_now();
  else next_frame();
  layer_mark_dirty(s_layer);
  schedule();
}

// Keep the frame timer running while awake, or until an active run finishes.
static void schedule(void) {
  bool busy = s_settings.awake == AWAKE_ALWAYS || s_context == ANIM_DJ || time(NULL) < s_awake_until ||
              s_active_shift ||
              s_current_frame >= s_hdr.passive;
  bool can_move = s_hdr.passive > 1 || s_hdr.active > 0;
  if (busy && can_move && !s_timer) {
    s_timer = app_timer_register(1000 / (s_hdr.frame_rate ? s_hdr.frame_rate : 2), timer_cb, NULL);
  }
}

static bool battery_low(void) { return !s_batt.is_charging && !s_batt.is_plugged && s_batt.charge_percent <= 10; }

static bool in_pool(int i) {
  if (s_settings.pin >= 0) return i == s_settings.pin;
  return i < ANIM_BAD_BATTERY && ANIM_WEIGHTS[i] && (s_settings.mask >> i & 1);
}

// Pick the next animation as Flipper does (by weight), from the ones the settings allow.
// `force`: also reload when the current one is no longer allowed.
static void choose_anim(bool force) {
  int want = -1;
  if (s_context >= 0) {
    return;  // a context animation is showing; update_context() decides when it ends
  } else if (force && s_anim >= 0 && in_pool(s_anim)) {
    return;
  } else {
    int total = 0, others = 0;
    for (int i = 0; i < ANIM_COUNT; i++) {
      if (!in_pool(i)) continue;
      total += ANIM_WEIGHTS[i] ? ANIM_WEIGHTS[i] : 1;
      if (i != s_anim) others++;
    }
    if (!total) {  // nothing ticked: use them all
      s_settings.mask = DEFAULT_MASK;
      s_settings.pin = -1;
      choose_anim(force);
      return;
    }
    for (int pass = 0; pass < 2 && want < 0; pass++) {
      bool skip_current = others > 0 && pass == 0;
      int sum = 0;
      for (int i = 0; i < ANIM_COUNT; i++) {
        if (in_pool(i) && !(skip_current && i == s_anim)) sum += ANIM_WEIGHTS[i] ? ANIM_WEIGHTS[i] : 1;
      }
      if (!sum) continue;
      int r = rand() % sum;
      for (int i = 0; i < ANIM_COUNT; i++) {
        if (!in_pool(i) || (skip_current && i == s_anim)) continue;
        int w = ANIM_WEIGHTS[i] ? ANIM_WEIGHTS[i] : 1;
        if (r < w) { want = i; break; }
        r -= w;
      }
    }
  }
  if (want >= 0 && want != s_anim) load_anim(want);
}

static void wake(void) {
  s_awake_until = time(NULL) + (s_settings.awake == AWAKE_ALWAYS ? 0 : s_settings.awake);
  schedule();
}

// The schedule for the night that starts on `wday` (0 Sunday), and for the morning of `wday`:
// with weekends on, Friday and Saturday nights and Saturday and Sunday mornings have their own.
static int bed_on(int wday) {
  return s_settings.bed_min[s_settings.weekend && (wday == 5 || wday == 6)];
}
static int wake_on(int wday) {
  return s_settings.wake_min[s_settings.weekend && (wday == 6 || wday == 0)];
}

// Inside last night (bedtime yesterday evening, or after midnight today, until this morning's
// wake-up) or tonight (from this evening's bedtime).
static bool scheduled_asleep(void) {
  int m = s_now.tm_hour * 60 + s_now.tm_min, d = s_now.tm_wday;
  int bed_last = bed_on((d + 6) % 7), wake_today = wake_on(d);
  if (bed_last > wake_today ? m < wake_today : (m >= bed_last && m < wake_today)) return true;
  int bed_tonight = bed_on(d);
  return bed_tonight > wake_on((d + 1) % 7) && m >= bed_tonight;
}

// In bed, as the sleep setting says: on the schedule, whenever Health says the wearer is asleep,
// or either.
static bool asleep(void) {
  int mode = s_settings.sleep_mode;
  if (mode == SLEEP_OFF) return false;
#if defined(PBL_HEALTH)
  if (mode != SLEEP_SCHEDULE &&
      (health_service_peek_current_activities() & (HealthActivitySleep | HealthActivityRestfulSleep))) {
    return true;
  }
#endif
  return mode != SLEEP_HEALTH && scheduled_asleep();
}

// What the dolphin should be doing regardless of the rotation, most important first.
static int context_anim(void) {
  if (battery_low()) return ANIM_BAD_BATTERY;
  if (s_settings.music && s_music_playing) return ANIM_DJ;
  if (asleep()) return ANIM_SLEEP;
  return -1;
}

// Switch when the context changes: into it, or out of it (out of bed: the wake-up animation).
static void update_context(void) {
  int want = context_anim();
  if (want == s_context) return;
  int was = s_context;
  s_context = want;
  if (want >= 0) {
    if (want != s_anim) load_anim(want);
  } else if (was == ANIM_SLEEP) {
    load_anim(ANIM_WAKE_UP);
  } else {
    choose_anim(false);
  }
  activate();
  wake();
  if (s_layer) layer_mark_dirty(s_layer);
}

static bool have_temp(void) {
  return s_settings.show_temp && s_weather.temp[0] &&
         (uint32_t)time(NULL) - s_weather.at < WEATHER_MAX_AGE;
}

// ------------------------------------------------------------------ drawing
// elements_bubble_str(), with x kept on screen when the scene is cropped.
static void bubble_str(int x, int y, const char *text, int ah, int av) {
  const FFont *f = &FONT_SECONDARY;
  int fh = font_height(f);
  int sw = str_width(f, text), lines = 1;
  for (const char *t = text; *t; t++) {
    if (*t == '\n') {
      lines++;
      int w = str_width(f, t + 1);
      if (w > sw) sw = w;
    }
  }
  int fw = sw + 8, fhh = fh * lines + 4;
  int lo = ah == AL_LEFT ? 4 : 0, hi = DESK_W - fw - (ah == AL_RIGHT ? 4 : 0);
  if (x > hi) x = hi;
  if (x < lo) x = lo;
  int fx = x, fy = y;

  box(fx + 1, fy + 1, fw - 2, fhh - 2, PAPER);
  rframe(fx, fy, fw, fhh);
  const char *s = text;
  int ty = y - 1 + fh;
  for (;;) {
    draw_str(f, x + 4, ty, s, INK);
    const char *nl = strchr(s, '\n');
    if (!nl) break;
    s = nl + 1;
    ty += fh;
  }

  int x1 = 0, y1 = 0, x2 = 0, y2 = 0, x3 = 0, y3 = 0;
  if (ah == AL_LEFT && av == AL_TOP) {
    x1 = fx; y1 = fy; x2 = fx - 4; y2 = fy; x3 = fx; y3 = fy + 4;
    box(x2 + 2, y2 + 1, 2, 2, PAPER);
  } else if (ah == AL_LEFT && av == AL_CENTER) {
    x1 = fx; y1 = fy + (fhh - 1) / 2 - 4; x2 = fx - 4; y2 = fy + (fhh - 1) / 2;
    x3 = fx; y3 = fy + (fhh - 1) / 2 + 4;
    box(x2 + 2, y2 - 2, 2, 5, PAPER);
    dot(x2 + 1, y2, PAPER);
  } else if (ah == AL_LEFT && av == AL_BOTTOM) {
    x1 = fx; y1 = fy + (fhh - 1) - 4; x2 = fx - 4; y2 = fy + (fhh - 1); x3 = fx; y3 = fy + (fhh - 1);
    box(x2 + 2, y2 - 2, 2, 2, PAPER);
  } else if (ah == AL_RIGHT && av == AL_TOP) {
    x1 = fx + (fw - 1); y1 = fy; x2 = fx + (fw - 1) + 4; y2 = fy; x3 = fx + (fw - 1); y3 = fy + 4;
    box(x2 - 3, y2 + 1, 2, 2, PAPER);
  } else if (ah == AL_RIGHT && av == AL_CENTER) {
    x1 = fx + (fw - 1); y1 = fy + (fhh - 1) / 2 - 4; x2 = fx + (fw - 1) + 4;
    y2 = fy + (fhh - 1) / 2; x3 = fx + (fw - 1); y3 = fy + (fhh - 1) / 2 + 4;
    box(x2 - 3, y2 - 2, 2, 5, PAPER);
    dot(x2 - 1, y2, PAPER);
  } else if (ah == AL_RIGHT && av == AL_BOTTOM) {
    x1 = fx + (fw - 1); y1 = fy + (fhh - 1) - 4; x2 = fx + (fw - 1) + 4; y2 = fy + (fhh - 1);
    x3 = fx + (fw - 1); y3 = fy + (fhh - 1);
    box(x2 - 3, y2 - 2, 2, 2, PAPER);
  } else if (ah == AL_CENTER && av == AL_TOP) {
    x1 = fx + (fw - 1) / 2 - 4; y1 = fy; x2 = fx + (fw - 1) / 2; y2 = fy - 4;
    x3 = fx + (fw - 1) / 2 + 4; y3 = fy;
    box(x2 - 2, y2 + 2, 5, 2, PAPER);
    dot(x2, y2 + 1, PAPER);
  } else if (ah == AL_CENTER && av == AL_BOTTOM) {
    x1 = fx + (fw - 1) / 2 - 4; y1 = fy + (fhh - 1); x2 = fx + (fw - 1) / 2; y2 = fy + (fhh - 1) + 4;
    x3 = fx + (fw - 1) / 2 + 4; y3 = fy + (fhh - 1);
    box(x2 - 2, y2 - 3, 5, 2, PAPER);
    dot(x2, y2 - 1, PAPER);
  }
  line(x3, y3, x1, y1, PAPER);
  line(x1, y1, x2, y2, INK);
  line(x2, y2, x3, y3, INK);
}

static void format_clock(char *buf, size_t n) {
  int hour = s_now.tm_hour;
  if (!clock_is_24h_style()) {
    if (hour > 12) hour -= 12;
    if (hour == 0) hour = 12;
  }
  snprintf(buf, n, "%02d:%02d", hour, s_now.tm_min);
}

// Work area + frame helpers from gui_redraw_status_bar().
static void status_frame(int x, int w) {
  rframe(x, 0, w, 13);
  line(x + w - 2, 1, x + w - 2, 11, INK);
  line(x + 1, 11, x + w - 2, 11, INK);
}

static void draw_status_bar(void) {
  icon(0, 0, &SB_FILL, MODE_PAPER);
  icon(0, 0, &SB_INK, MODE_INK);

  // Right: battery (power service), then the desktop clock.
  int x = DESK_W - 1, right_used = 0;
  int w = I_Battery_26x8.w;
  right_used += w + 2;
  x -= w + 2;
  box(x - 1, 1, w + 2, 10, PAPER);
  icon(x, 2, &I_Battery_26x8, MODE_SOLID);
  box(x + 2, 4, (s_batt.charge_percent + 4) / 5, 4, INK);
  if (s_batt.is_charging) {
    icon(x + 8, 1, &I_Charging_lightning_mask_9x10, MODE_PAPER);
    icon(x + 8, 1, &I_Charging_lightning_9x10, MODE_INK);
  }

  char clock[8];
  format_clock(clock, sizeof(clock));
  w = str_width(&FONT_PRIMARY, clock) - 1 + (s_now.tm_min % 10 == 1);
  right_used += w + 2;
  x -= w + 2;
  box(x - 1, 1, w + 2, 10, PAPER);
  draw_str(&FONT_PRIMARY, x, 2 + 8, clock, INK);
  status_frame(DESK_W - 3 - right_used, right_used + 3);

  // Left: SD card (storage) and Bluetooth (phone connection), as Flipper orders them.
  x = 2;
  int left_used = 0;
  const FIcon *left[2] = {&I_SDcardMounted_11x8,
                          s_connected ? &I_Bluetooth_Connected_16x8 : &I_Bluetooth_Idle_5x8};
  for (int i = 0; i < 2; i++) {
    w = left[i]->w;
    box(x - 1, 1, w + 2, 10, PAPER);
    icon(x, 2, left[i], MODE_SOLID);
    left_used += w + 2;
    x += w + 2;
  }
  status_frame(0, left_used + 3);
}

static void draw_desktop(void) {
  box(0, 0, DESK_W, DESK_H, PAPER);
  int idx = frame_index();
  if (idx != s_frame_loaded) {
    if (idx == 0) memcpy(s_frame, s_frame0, sizeof(s_frame));
    else decode_frame(idx, s_frame);
    s_frame_loaded = idx;
  }
  int y = DESK_H - s_hdr.h;
  bits(0, y, DESK_W, s_hdr.h, FRAME_STRIDE, s_crop_x, s_frame, MODE_SOLID);

  if (s_bubble >= 0 && !s_settings.hide_bubbles) {
    const Bubble *b = &s_bubbles[s_bubble];
    if (s_current_frame >= b->start && s_current_frame <= b->end) {
      bubble_str(b->x - s_crop_x, b->y, b->text, b->align_h, b->align_v);
    }
  }
  draw_status_bar();
}

// Text whose left edge is at x_px (screen pixels), top of capitals at y_px.
static void draw_left(const FFont *f, int x_px, int y_px, int scale, const char *s) {
  int w = str_width(f, s);
  canvas_set(x_px, y_px, scale, w + 2, f->height + 4);
  s_clip_x0 = -2;
  s_clip_y0 = -4;
  draw_str(f, 0, f->ascent, s, INK);
}

static void draw_centered(const FFont *f, int cx_px, int y_px, int scale, const char *s) {
  draw_left(f, cx_px - str_width(f, s) * scale / 2, y_px, scale, s);
}

// The date on the left and the temperature on the right (just the date, centred, without one).
// The month is dropped when both don't fit.
#define ROW_GAP 8
static void draw_date_row(int left, int right, int y, bool spread) {
  char date[16], temp[10];
  strftime(date, sizeof(date), "%a %d %b", &s_now);
  if (!have_temp()) {
    draw_centered(&FONT_PRIMARY, (left + right) / 2, y, DATE_S, date);
    return;
  }
  snprintf(temp, sizeof(temp), "%s%c", s_weather.temp, DEG);
  int tw = str_width(&FONT_PRIMARY, temp) * DATE_S;
  if ((str_width(&FONT_PRIMARY, date) + ROW_GAP) * DATE_S + tw > right - left) {
    strftime(date, sizeof(date), "%a %d", &s_now);
  }
  int dw = str_width(&FONT_PRIMARY, date) * DATE_S;
  if (spread) {
    draw_left(&FONT_PRIMARY, left, y, DATE_S, date);
    draw_left(&FONT_PRIMARY, right - tw, y, DATE_S, temp);
  } else {
    int x = (left + right - (dw + ROW_GAP * DATE_S + tw)) / 2;
    draw_left(&FONT_PRIMARY, x, y, DATE_S, date);
    draw_left(&FONT_PRIMARY, x + dw + ROW_GAP * DATE_S, y, DATE_S, temp);
  }
}

static bool showing_track(void) {
  return s_context == ANIM_DJ && (s_title[0] || s_artist[0]);
}

// s, shortened with "..." until it is at most max_w Flipper pixels (elements_string_fit_width()).
static void fit(const FFont *f, const char *s, int max_w, char *out, size_t n) {
  snprintf(out, n, "%s", s);
  if (str_width(f, out) <= max_w) return;
  char cut[52];
  for (size_t len = strlen(out); len > 0; len--) {
    snprintf(cut, sizeof(cut), "%.*s", (int)len - 1, s);
    size_t k = strlen(cut);
    while (k && cut[k - 1] == ' ') cut[--k] = 0;
    strncat(cut, "...", sizeof(cut) - strlen(cut) - 1);
    if (str_width(f, cut) <= max_w || len == 1) {
      snprintf(out, n, "%s", cut);
      return;
    }
  }
}

#if defined(PBL_ROUND)
static int isqrt(int v) {
  int r = 0;
  while ((r + 1) * (r + 1) <= v) r++;
  return r;
}
#endif

// The title (bold) over the artist, each centred and shortened to fit its line.
#define TRACK_ROWS_H ((FONT_PRIMARY.ascent + 2 + FONT_SECONDARY.ascent + 2) * DATE_S)
static void draw_track(int y, int w, int h, int margin) {
  const FFont *fonts[2] = {&FONT_PRIMARY, &FONT_SECONDARY};
  const char *texts[2] = {s_title, s_artist};
  char line[52];
  for (int i = 0; i < 2; i++) {
    const FFont *f = fonts[i];
    int top = y;
    int half = w / 2 - margin;
#if defined(PBL_ROUND)
    int bottom = y + (f->ascent + 3) * DATE_S;  // the line's lowest pixels, descenders included
    int r = w / 2, dy = abs(top - h / 2) > abs(bottom - h / 2) ? abs(top - h / 2) : abs(bottom - h / 2);
    half = dy < r ? isqrt(r * r - dy * dy) - margin : 0;
#endif
    if (texts[i][0]) {
      fit(f, texts[i], 2 * half / DATE_S, line, sizeof(line));
      draw_centered(f, w / 2, top, DATE_S, line);
    }
    y += (f->ascent + 2) * DATE_S;
  }
}

static void update_proc(Layer *layer, GContext *ctx) {
  GRect bounds = layer_get_bounds(layer);
  GBitmap *fb = graphics_capture_frame_buffer(ctx);
  if (!fb) return;
  GRect fbb = gbitmap_get_bounds(fb);
  s_fb_w = fbb.size.w;
  s_fb_h = fbb.size.h;
  s_fb_8bit = gbitmap_get_format(fb) != GBitmapFormat1Bit;
  static Row *rows;
  if (!rows) rows = malloc(sizeof(Row) * s_fb_h);
  if (!rows) {
    graphics_release_frame_buffer(ctx, fb);
    return;
  }
  for (int y = 0; y < s_fb_h; y++) {
    GBitmapDataRowInfo info = gbitmap_get_data_row_info(fb, y);
    rows[y] = (Row){info.data, info.min_x, info.max_x};
  }
  s_rows = rows;

  fill_screen_rect(0, 0, s_fb_w, s_fb_h, PAPER);
  int w = bounds.size.w, h = bounds.size.h;
  int desk_px_w = DESK_W * DESK_S, desk_px_h = DESK_H * DESK_S;

  char time_str[8];
  format_clock(time_str, sizeof(time_str));

#if defined(PBL_ROUND)
  int desk_y = (h - desk_px_h) / 2;
  int time_h = FONT_BIG_NUMBERS.ascent * TIME_S;
  draw_centered(&FONT_BIG_NUMBERS, w / 2, desk_y - time_h - 10, TIME_S, time_str);
  if (showing_track()) {
    draw_track(desk_y + desk_px_h + 10, w, h, 6);
  } else {
    // the circle is narrow down here: keep the pair together in the middle
    draw_date_row(36, w - 36, desk_y + desk_px_h + 10, false);
  }
#else
  int desk_y = PBL_IF_COLOR_ELSE(4, 2);
  int below = desk_y + desk_px_h;
  int time_h = FONT_BIG_NUMBERS.ascent * TIME_S;
  bool track = showing_track();
  int row_h = track ? TRACK_ROWS_H : FONT_PRIMARY.ascent * DATE_S;
  int gap = (h - below - time_h - row_h) / 3;
  int margin = (w - desk_px_w) / 2 > 6 ? (w - desk_px_w) / 2 : 6;
  draw_centered(&FONT_BIG_NUMBERS, w / 2, below + gap, TIME_S, time_str);
  if (track) draw_track(below + gap * 2 + time_h, w, h, margin);
  else draw_date_row(margin, w - margin, below + gap * 2 + time_h, true);
#endif

  canvas_set((w - desk_px_w) / 2, desk_y, DESK_S, DESK_W, DESK_H);
  draw_desktop();

  graphics_release_frame_buffer(ctx, fb);
  s_rows = NULL;
}

// ------------------------------------------------------------------ events
static void tick_handler(struct tm *t, TimeUnits changed) {
  s_now = *t;
  update_context();
  if (s_context < 0 && time(NULL) - s_anim_started >= (s_hdr.duration ? s_hdr.duration : 3600)) {
    int before = s_anim;
    choose_anim(false);
    if (s_anim != before) wake();
  }
  layer_mark_dirty(s_layer);
}

static void tap_handler(AccelAxisType axis, int32_t direction) {
  activate();
  wake();
}

static void battery_handler(BatteryChargeState state) {
  s_batt = state;
  update_context();
  layer_mark_dirty(s_layer);
}

static void connection_handler(bool connected) {
  s_connected = connected;
  if (!connected && s_music_playing) {  // no phone, no news of the music stopping
    s_music_playing = false;
    update_context();
  }
  layer_mark_dirty(s_layer);
}

static void apply_paper(void) {
#if defined(PBL_COLOR)
  s_ink_argb = GColorBlack.argb;
  s_paper_argb = s_settings.paper;
#endif
}

// Live data from the phone: the temperature and whether music is playing.
static bool live_data(DictionaryIterator *it) {
  bool any = false;
  Tuple *t;
  if ((t = dict_find(it, MESSAGE_KEY_TEMP))) {
    strncpy(s_weather.temp, t->value->cstring, sizeof(s_weather.temp) - 1);
    s_weather.temp[sizeof(s_weather.temp) - 1] = 0;
    s_weather.at = (uint32_t)time(NULL);
    persist_write_data(WEATHER_KEY, &s_weather, sizeof(s_weather));
    any = true;
  }
  bool new_track = false;
  const uint32_t keys[2] = {MESSAGE_KEY_MUSIC_TITLE, MESSAGE_KEY_MUSIC_ARTIST};
  char *fields[2] = {s_title, s_artist};
  for (int i = 0; i < 2; i++) {
    if ((t = dict_find(it, keys[i]))) {
      new_track |= strncmp(fields[i], t->value->cstring, sizeof(s_title) - 1) != 0;
      snprintf(fields[i], sizeof(s_title), "%s", t->value->cstring);
      any = true;
    }
  }
  if ((t = dict_find(it, MESSAGE_KEY_MUSIC_PLAYING))) {
    s_music_playing = t->value->int32 != 0;
    update_context();
    any = true;
  }
  if (new_track && s_context == ANIM_DJ) activate();  // a new song: the DJ's big move
  if (any) layer_mark_dirty(s_layer);
  return any;
}

static void inbox_handler(DictionaryIterator *it, void *ctx) {
  live_data(it);
  // Settings arrive whole from the settings page, but any one of them makes this a settings message.
  const uint32_t SETTING_KEYS[] = {  // MESSAGE_KEY_* are variables, so not static
      MESSAGE_KEY_ANIM_MASK, MESSAGE_KEY_ANIM_PIN, MESSAGE_KEY_PAPER, MESSAGE_KEY_AWAKE, MESSAGE_KEY_BUBBLES,
      MESSAGE_KEY_SLEEP_MODE, MESSAGE_KEY_WEEKEND, MESSAGE_KEY_BED_MIN, MESSAGE_KEY_WAKE_MIN,
      MESSAGE_KEY_BED_MIN_WEEKEND, MESSAGE_KEY_WAKE_MIN_WEEKEND, MESSAGE_KEY_MUSIC, MESSAGE_KEY_SHOW_TEMP};
  bool settings = false;
  for (size_t i = 0; i < ARRAY_LENGTH(SETTING_KEYS) && !settings; i++) {
    settings = dict_find(it, SETTING_KEYS[i]) != NULL;
  }
  if (!settings) return;
  Tuple *t;
  if ((t = dict_find(it, MESSAGE_KEY_ANIM_MASK))) s_settings.mask = (uint32_t)t->value->int32 & DEFAULT_MASK;
  if ((t = dict_find(it, MESSAGE_KEY_ANIM_PIN))) {
    int pin = t->value->int32;
    s_settings.pin = pin >= 0 && pin < ANIM_COUNT ? pin : -1;
  }
  if ((t = dict_find(it, MESSAGE_KEY_PAPER))) s_settings.paper = (uint8_t)t->value->int32;
  if ((t = dict_find(it, MESSAGE_KEY_AWAKE))) s_settings.awake = (uint8_t)t->value->int32;
  if ((t = dict_find(it, MESSAGE_KEY_BUBBLES))) s_settings.hide_bubbles = t->value->int32 ? 0 : 1;
  if ((t = dict_find(it, MESSAGE_KEY_SLEEP_MODE))) {
    int mode = t->value->int32;
    s_settings.sleep_mode = mode >= SLEEP_OFF && mode <= SLEEP_HEALTH ? mode : SLEEP_BOTH;
  }
  if ((t = dict_find(it, MESSAGE_KEY_WEEKEND))) s_settings.weekend = t->value->int32 ? 1 : 0;
  const uint32_t times[4] = {MESSAGE_KEY_BED_MIN, MESSAGE_KEY_BED_MIN_WEEKEND, MESSAGE_KEY_WAKE_MIN,
                             MESSAGE_KEY_WAKE_MIN_WEEKEND};
  uint16_t *slots[4] = {&s_settings.bed_min[0], &s_settings.bed_min[1], &s_settings.wake_min[0],
                        &s_settings.wake_min[1]};
  for (int i = 0; i < 4; i++) {
    if ((t = dict_find(it, times[i]))) *slots[i] = (uint16_t)(((t->value->int32 % 1440) + 1440) % 1440);
  }
  if ((t = dict_find(it, MESSAGE_KEY_MUSIC))) s_settings.music = t->value->int32 ? 1 : 0;
  if ((t = dict_find(it, MESSAGE_KEY_SHOW_TEMP))) s_settings.show_temp = t->value->int32 ? 1 : 0;
  persist_write_data(SETTINGS_KEY, &s_settings, sizeof(s_settings));
  apply_paper();
  update_context();
  choose_anim(true);
  activate();
  wake();
  layer_mark_dirty(s_layer);
}

static void window_load(Window *window) {
  Layer *root = window_get_root_layer(window);
  s_layer = layer_create(layer_get_bounds(root));
  layer_set_update_proc(s_layer, update_proc);
  layer_add_child(root, s_layer);
}

static void window_unload(Window *window) {
  layer_destroy(s_layer);
}

static void init(void) {
  srand(time(NULL));
  if (persist_exists(SETTINGS_KEY)) {
    migrate_settings(persist_read_data(SETTINGS_KEY, &s_settings, sizeof(s_settings)));
  }
  if (persist_exists(WEATHER_KEY)) persist_read_data(WEATHER_KEY, &s_weather, sizeof(s_weather));
  apply_paper();
  time_t now = time(NULL);
  s_now = *localtime(&now);
  s_batt = battery_state_service_peek();
  s_connected = connection_service_peek_pebble_app_connection();
  update_context();
  if (s_anim < 0) choose_anim(false);

  s_window = window_create();
  window_set_window_handlers(s_window, (WindowHandlers){.load = window_load, .unload = window_unload});
  window_stack_push(s_window, true);

  tick_timer_service_subscribe(MINUTE_UNIT, tick_handler);
  accel_tap_service_subscribe(tap_handler);
  battery_state_service_subscribe(battery_handler);
  connection_service_subscribe((ConnectionHandlers){.pebble_app_connection_handler = connection_handler});
  app_message_register_inbox_received(inbox_handler);
  app_message_open(128, 0);
  activate();
  wake();
}

static void deinit(void) {
  if (s_timer) app_timer_cancel(s_timer);
  tick_timer_service_unsubscribe();
  accel_tap_service_unsubscribe();
  battery_state_service_unsubscribe();
  connection_service_unsubscribe();
  window_destroy(s_window);
  unload_anim();
}

int main(void) {
  init();
  app_event_loop();
  deinit();
}

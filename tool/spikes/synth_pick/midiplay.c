/* A scripted MIDI player for the synth pick (#289). It is not a candidate for
 * the rig: it stands where the pickup's MIDI will arrive, so that a synth can
 * be sent notes and pitch bends on six channels in Sushi's offline frontend,
 * whose config events carry notes on channel 1 only (Sushi 1.3.0
 * json_configurator.cpp, _parse_event).
 *
 * URI urn:sushi-rig:spike:midiplay. Ports: audio in, audio out (the input,
 * unchanged), MIDI out (atom), and three controls:
 *
 *   scene         which script to play (below)
 *   only_channel  0: send every channel; 1-16: send that channel alone. This
 *                 stands in for a Sushi track connected to one MIDI channel
 *                 (midi_dispatcher.cpp, connect_kb_to_track), so that six
 *                 tracks with a synth each can be tried offline
 *   strings       how many of the six strings sound in scene 3 (1-6); the
 *                 bent string always sounds
 *
 * Sushi passes notes, pitch bend, aftertouch and CC 1 from an LV2 plugin's
 * MIDI out to the next plugin on its track, keeping the channel
 * (processor.cpp, output_midi_event_as_internal); every other CC is dropped
 * there, so no RPN (bend range, MPE set-up) is sent: nothing past this plugin
 * would see it.
 *
 * Scenes (times in seconds from the start of the render):
 *   1 range   ch 1 A3 (57) on at 0.2; bend to full up at 1.0, full down at
 *             2.0, centre at 3.0; off at 3.5. How far a full bend goes.
 *   2 cross   ch 1 A3 on at 0.2; ch 2 (no note) bends full up at 1.0 and
 *             back to centre at 2.0; off at 3.0. Whether a bend on another
 *             channel moves this note.
 *   3 six     six strings, one per channel: ch 1 E4 (64), ch 2 B3 (59),
 *             ch 3 G3 (55), ch 4 D3 (50), ch 5 A2 (45), ch 6 E2 (40), strummed
 *             low to high 15 ms apart from 0.25; ch 3 bends up smoothly from
 *             1.0 to full at 1.5, holds, and returns to centre from 2.25 to
 *             2.75; all off at 3.5. Which channel is which string on the real
 *             pickup is #284's check, not this one's.
 *   4 strum   scene 3's chord struck every 0.5 s for 8 s, no bend: a steady
 *             six-note load for CPU.
 *   5 glide   ch 1 A3 on at 0.2; bends smoothly to full up over 1.0-1.25,
 *             holds, glides to full down over 1.75-2.25, holds, back to
 *             centre over 2.75-3.0; off at 3.75. Scene 1 with the jumps
 *             made glides, as a finger bends a string.
 */
#include <lv2/atom/atom.h>
#include <lv2/atom/util.h>
#include <lv2/core/lv2.h>
#include <lv2/midi/midi.h>
#include <lv2/urid/urid.h>
#include <math.h>
#include <stdlib.h>
#include <string.h>

#define PLAY_URI "urn:sushi-rig:spike:midiplay"
#define MAXEV 4096

enum { P_IN, P_OUT, P_MIDI, P_SCENE, P_ONLY, P_STRINGS };

typedef struct { double t; uint8_t s, a, b; } Ev;

typedef struct {
    const float *in;
    float *out;
    LV2_Atom_Sequence *midi;
    const float *scene, *only, *strings;
    LV2_URID midi_event, sequence;
    double rate;
    uint64_t frame;
    int built_scene, built_strings, n, next;
    Ev ev[MAXEV];
} Play;

static const int SIX[6] = {64, 59, 55, 50, 45, 40};   /* ch 1..6 */

static void add(Play *p, double t, uint8_t s, uint8_t a, uint8_t b) {
    if (p->n < MAXEV) p->ev[p->n++] = (Ev){t, s, a, b};
}

static void bend(Play *p, double t, int ch, int v) {   /* v 0..16383, 8192 centre */
    if (v < 0) v = 0;
    if (v > 16383) v = 16383;
    add(p, t, 0xE0 | (ch - 1), v & 0x7F, (v >> 7) & 0x7F);
}

static void ramp(Play *p, double t0, double t1, int ch, int v0, int v1) {
    for (double t = t0; t < t1; t += 0.01) bend(p, t, ch, (int)lrint(v0 + (v1 - v0) * (t - t0) / (t1 - t0)));
    bend(p, t1, ch, v1);
}

static int cmp(const void *x, const void *y) {
    const Ev *a = x, *b = y;
    return a->t < b->t ? -1 : a->t > b->t ? 1 : 0;
}

static void build(Play *p, int scene, int strings) {
    p->n = 0;
    if (strings < 1) strings = 1;
    if (strings > 6) strings = 6;
    switch (scene) {
    case 1:
        add(p, 0.2, 0x90, 57, 100);
        bend(p, 1.0, 1, 16383); bend(p, 2.0, 1, 0); bend(p, 3.0, 1, 8192);
        add(p, 3.5, 0x80, 57, 0);
        break;
    case 2:
        add(p, 0.2, 0x90, 57, 100);
        bend(p, 1.0, 2, 16383); bend(p, 2.0, 2, 8192);
        add(p, 3.0, 0x80, 57, 0);
        break;
    case 3:
        for (int s = 0; s < 6; s++) {
            int ch = 6 - s;   /* low E first */
            if (ch != 3 && ch > strings && strings < 6) continue;
            add(p, 0.25 + 0.015 * s, 0x90 | (ch - 1), SIX[ch - 1], 100);
            add(p, 3.5, 0x80 | (ch - 1), SIX[ch - 1], 0);
        }
        ramp(p, 1.0, 1.5, 3, 8192, 16383);
        ramp(p, 2.25, 2.75, 3, 16383, 8192);
        break;
    case 4:
        for (double t = 0.25; t < 8.0; t += 0.5)
            for (int s = 0; s < 6; s++) {
                int ch = 6 - s;
                add(p, t + 0.015 * s, 0x90 | (ch - 1), SIX[ch - 1], 100);
                add(p, t + 0.45, 0x80 | (ch - 1), SIX[ch - 1], 0);
            }
        break;
    case 5:
        add(p, 0.2, 0x90, 57, 100);
        ramp(p, 1.0, 1.25, 1, 8192, 16383);
        ramp(p, 1.75, 2.25, 1, 16383, 0);
        ramp(p, 2.75, 3.0, 1, 0, 8192);
        add(p, 3.75, 0x80, 57, 0);
        break;
    }
    qsort(p->ev, p->n, sizeof(Ev), cmp);
    p->next = 0;
    p->built_scene = scene;
    p->built_strings = strings;
}

static LV2_Handle instantiate(const LV2_Descriptor *d, double rate, const char *path,
                              const LV2_Feature *const *features) {
    (void)d; (void)path;
    LV2_URID_Map *map = NULL;
    for (int i = 0; features[i]; i++)
        if (!strcmp(features[i]->URI, LV2_URID__map)) map = features[i]->data;
    if (!map) return NULL;
    Play *p = calloc(1, sizeof(Play));
    p->midi_event = map->map(map->handle, LV2_MIDI__MidiEvent);
    p->sequence = map->map(map->handle, LV2_ATOM__Sequence);
    p->rate = rate;
    p->built_scene = -1;
    return p;
}

static void connect(LV2_Handle h, uint32_t port, void *data) {
    Play *p = h;
    switch (port) {
    case P_IN: p->in = data; break;
    case P_OUT: p->out = data; break;
    case P_MIDI: p->midi = data; break;
    case P_SCENE: p->scene = data; break;
    case P_ONLY: p->only = data; break;
    case P_STRINGS: p->strings = data; break;
    }
}

static void run(LV2_Handle h, uint32_t n) {
    Play *p = h;
    uint32_t capacity = p->midi->atom.size;
    p->midi->atom.type = p->sequence;
    p->midi->atom.size = sizeof(LV2_Atom_Sequence_Body);
    p->midi->body.unit = 0;
    p->midi->body.pad = 0;
    for (uint32_t i = 0; i < n; i++) p->out[i] = p->in[i];
    int scene = (int)lrintf(*p->scene), strings = (int)lrintf(*p->strings);
    if (scene != p->built_scene || strings != p->built_strings) {
        build(p, scene, strings);
        /* a scene chosen late starts from where the render is */
        while (p->next < p->n && p->ev[p->next].t * p->rate < (double)p->frame) p->next++;
    }
    int only = (int)lrintf(*p->only);
    uint64_t end = p->frame + n;
    while (p->next < p->n) {
        Ev *e = &p->ev[p->next];
        uint64_t at = (uint64_t)llround(e->t * p->rate);
        if (at >= end) break;
        p->next++;
        if (only && (e->s & 0x0F) != only - 1) continue;
        struct { LV2_Atom_Event ev; uint8_t msg[3]; } m;
        m.ev.time.frames = at > p->frame ? (int64_t)(at - p->frame) : 0;
        m.ev.body.type = p->midi_event;
        m.ev.body.size = 3;
        m.msg[0] = e->s; m.msg[1] = e->a; m.msg[2] = e->b;
        lv2_atom_sequence_append_event(p->midi, capacity, &m.ev);
    }
    p->frame = end;
}

static void cleanup(LV2_Handle h) { free(h); }

static const LV2_Descriptor descriptor = {PLAY_URI, instantiate, connect, NULL, run, NULL, cleanup, NULL};

LV2_SYMBOL_EXPORT const LV2_Descriptor *lv2_descriptor(uint32_t index) {
    return index == 0 ? &descriptor : NULL;
}

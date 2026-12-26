/* A plucked-string voice of our own, written for the synth pick (#289) to put
 * "write our own" to the same test as the synths found ready-made. It is a
 * spike: enough to measure, not a finished instrument.
 *
 * URI urn:sushi-rig:spike:ksvoice. Ports: audio in, audio out, MIDI in (atom,
 * MIDI events only), and controls:
 *
 *   bend_range   semitones a full pitch bend moves a note, up and down (0-24)
 *   decay        seconds for a string to fall 60 dB while held
 *   brightness   0-1: how much of the top end the loop keeps
 *   input        0-1: how much of the audio input is fed into every sounding
 *                string, besides the pluck's own burst (#290: the guitar's own
 *                sound exciting the strings)
 *   level        dB
 *
 * One string per MIDI channel, 16 in all: a channel plays one note at a time,
 * as a guitar string does, and a channel's pitch bend moves only its own
 * string. That is what a pickup in mono mode sends (a channel per string), so
 * one instance can bend one string of a chord. Nothing has to be sent to set it
 * up: no RPN, no MPE configuration message. Every setting is a control port,
 * so a Sushi config holds all of it.
 *
 * Built with -DKS_MIDI_ONLY it is ksvoice-midi (urn:sushi-rig:spike:ksvoice-midi,
 * ksvoice-midi.ttl): the same strings with no audio input and so no `input`
 * control, the ports renumbered from 0 (audio out, MIDI in, bend_range, decay,
 * brightness, level). That is the one a synth channel can lead with: the rig
 * file's synth is a plugin with no audio input and an output (#286, rig-file.md,
 * "Synth channels"), and the compiler refuses ksvoice itself there. ksvoice,
 * fed audio, stays for #290's one track taking audio and MIDI at once.
 *
 * How it works: Karplus-Strong (Karplus and Strong 1983): a delay line one
 * period long, read with linear interpolation so that the period can glide
 * under a bend, through a one-pole low-pass and a loss set from `decay`. A
 * note-on fills the line with a burst of noise, its level from the velocity;
 * a note-off damps the string over 80 ms.
 */
#include <lv2/atom/atom.h>
#include <lv2/atom/util.h>
#include <lv2/core/lv2.h>
#include <lv2/midi/midi.h>
#include <lv2/urid/urid.h>
#include <math.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>

#ifdef KS_MIDI_ONLY
#define KS_URI "urn:sushi-rig:spike:ksvoice-midi"
#else
#define KS_URI "urn:sushi-rig:spike:ksvoice"
#endif
#define LINE 8192           /* longest period: 48 kHz / 8192 = 5.9 Hz */
#define STRINGS 16

#ifdef KS_MIDI_ONLY
/* no audio input and no `input` control: they take numbers no host connects */
enum { P_OUT, P_MIDI, P_RANGE, P_DECAY, P_BRIGHT, P_LEVEL, P_IN = 100, P_INPUT };
#else
enum { P_IN, P_OUT, P_MIDI, P_RANGE, P_DECAY, P_BRIGHT, P_INPUT, P_LEVEL };
#endif

typedef struct {
    float line[LINE];
    int w;
    int note;               /* sounding note; -1 none, -2 released and dying */
    float pitch;            /* the note it was plucked at, kept while it dies */
    float bend;             /* -1..1 */
    float lp;               /* low-pass state */
    float damp;             /* 1 while held, falls after note-off */
} String;

typedef struct {
    const float *in;
    float *out;
    const LV2_Atom_Sequence *midi;
    const float *range, *decay, *bright, *input, *level;
    LV2_URID midi_event;
    double rate;
    uint32_t seed;
    String s[STRINGS];
} KS;

static float noise(KS *k) {
    k->seed = k->seed * 1664525u + 1013904223u;
    return (float)(int32_t)k->seed / 2147483648.0f;
}

static LV2_Handle instantiate(const LV2_Descriptor *d, double rate, const char *path,
                              const LV2_Feature *const *features) {
    (void)d; (void)path;
    LV2_URID_Map *map = NULL;
    for (int i = 0; features[i]; i++)
        if (!strcmp(features[i]->URI, LV2_URID__map)) map = features[i]->data;
    if (!map) return NULL;
    KS *k = calloc(1, sizeof(KS));
    k->midi_event = map->map(map->handle, LV2_MIDI__MidiEvent);
    k->rate = rate;
    k->seed = 12345;
    for (int c = 0; c < STRINGS; c++) k->s[c].note = -1;
    return k;
}

static void connect(LV2_Handle h, uint32_t port, void *data) {
    KS *k = h;
    switch (port) {
    case P_IN: k->in = data; break;
    case P_OUT: k->out = data; break;
    case P_MIDI: k->midi = data; break;
    case P_RANGE: k->range = data; break;
    case P_DECAY: k->decay = data; break;
    case P_BRIGHT: k->bright = data; break;
    case P_INPUT: k->input = data; break;
    case P_LEVEL: k->level = data; break;
    }
}

static void pluck(KS *k, String *s, int note, int vel) {
    double f = 440.0 * pow(2.0, (note - 69) / 12.0);
    int period = (int)(k->rate / f);
    if (period < 2) period = 2;
    if (period > LINE - 2) period = LINE - 2;
    memset(s->line, 0, sizeof s->line);
    float amp = vel / 127.0f;
    /* one period of noise behind the write head, softened once */
    float prev = 0;
    for (int i = 0; i < period; i++) {
        float v = noise(k);
        s->line[(s->w - period + i + LINE) % LINE] = amp * 0.5f * (v + prev);
        prev = v;
    }
    s->note = note;
    s->pitch = (float)note;
    s->damp = 1.0f;
    s->lp = 0;
}

static void midi(KS *k, const uint8_t *m, uint32_t size) {
    if (size < 3) return;
    int type = m[0] & 0xF0, ch = m[0] & 0x0F;
    String *s = &k->s[ch];
    if (type == 0x90 && m[2] > 0) pluck(k, s, m[1], m[2]);
    else if ((type == 0x80 || (type == 0x90 && m[2] == 0)) && s->note == m[1]) s->note = -2;  /* released */
    else if (type == 0xE0) s->bend = (((m[2] << 7) | m[1]) - 8192) / 8192.0f;
}

static void run(LV2_Handle h, uint32_t n) {
    KS *k = h;
    float range = *k->range, decay = *k->decay > 0.05f ? *k->decay : 0.05f;
    float bright = *k->bright < 0 ? 0 : *k->bright > 1 ? 1 : *k->bright;
    /* ksvoice-midi has neither: its strings sound from the pluck alone */
    float in_gain = k->input ? *k->input : 0.0f, level = powf(10.0f, *k->level / 20.0f);
    float release = expf(-1.0f / (0.08f * (float)k->rate));
    float a = 0.05f + 0.9f * bright;
    const LV2_Atom_Event *ev = lv2_atom_sequence_begin(&k->midi->body);
    for (uint32_t i = 0; i < n; i++) {
        /* each event at its own frame */
        while (!lv2_atom_sequence_is_end(&k->midi->body, k->midi->atom.size, ev) && ev->time.frames <= (int64_t)i) {
            if (ev->body.type == k->midi_event) midi(k, LV2_ATOM_BODY_CONST(&ev->body), ev->body.size);
            ev = lv2_atom_sequence_next(ev);
        }
        float x = k->in ? in_gain * k->in[i] : 0.0f, out = 0;
        for (int c = 0; c < STRINGS; c++) {
            String *s = &k->s[c];
            if (s->note == -1) continue;
            if (s->note == -2) {
                s->damp *= release;
                if (s->damp < 1e-4f) { s->note = -1; continue; }
            }
            double f = 440.0 * pow(2.0, (s->pitch + range * s->bend - 69) / 12.0);
            double period = k->rate / f;
            if (period < 2) period = 2;
            if (period > LINE - 2) period = LINE - 2;
            double rp = s->w - period;
            while (rp < 0) rp += LINE;
            int i0 = (int)rp, i1 = (i0 + 1) % LINE;
            float frac = (float)(rp - i0);
            float y = s->line[i0] * (1 - frac) + s->line[i1] * frac;
            /* loss per pass so that a held string falls 60 dB over `decay` */
            float loss = powf(10.0f, -3.0f / (float)(f * decay));
            s->lp += a * (y - s->lp);
            s->line[s->w] = s->lp * loss * s->damp + x;
            s->w = (s->w + 1) % LINE;
            out += y;
        }
        k->out[i] = level * 0.5f * out;
    }
}

static void cleanup(LV2_Handle h) { free(h); }

static const LV2_Descriptor descriptor = {KS_URI, instantiate, connect, NULL, run, NULL, cleanup, NULL};

LV2_SYMBOL_EXPORT const LV2_Descriptor *lv2_descriptor(uint32_t index) {
    return index == 0 ? &descriptor : NULL;
}

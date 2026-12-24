# Recording groups in Sushi 1.3.0 (#400): a spike

Written 2026-12-24 for #400 and ADR-0002. Nothing here is built into the
rig. The prototype is [`groups.py`](groups.py), off the shipped path; the
measurements are `tool/tests/test_groups_spike.py`, slow tests that run in
CI's rig container against CI's own Sushi 1.3.0.

## The question

Sonny's layout (#400, 24 Dec (3) to (5)): Sushi's eight outputs are the
master (out 0-1) and three stereo **recording groups** (out 2-3, 4-5, 6-7).
Any channel can be put in any group, or in none. A group's stem is the sum
of its channels; a channel in no group is heard through the master only.
Channels are named by input and amp ("input 1, through its own NAM", "input
1, dry"), never by instrument, and so are the groups (A, B, C).

To settle:

1. How to build a group in Sushi 1.3.0: (a) a group track with a return,
   which its channels send to, that outputs to the stem's bus and sends on
   to the master; or (b) the channels output straight to one engine bus, if
   Sushi adds them.
2. In what order the tracks must run, so that nothing is a buffer late.
3. That what you hear does not change.
4. What a group costs.

## In short

- **Recommended: (a), a group track**, placed after every channel (and the
  tuner) and before the master. The compiler owns the order, as it already
  owns "the master last".
- **(b) works as a sum, but not as a stem.** Sushi adds tracks that share an
  output. But a channel's level, pan and mute are its sends', so a track's
  own output is the channel *before* them: (b)'s stem would be a balance
  nobody heard, with a muted channel still in it. Keeping a second copy of
  every level on the track's own gain would fix the balance and give the
  agent two gains to keep in step for every move, pedal and undo.
- **Order.** With (a) in the proposed order, an impulse through a channel
  and a group reaches the master on the sample it went in, the same sample
  as one through a channel straight to the master, and the group's stem has
  it on that sample too. A group track before its channels, or after the
  master, is one chunk (64 samples, 1.3 ms) late, as the source says.
- **What you hear is unchanged**: the master of a grouped rig nulls against
  the same rig with no groups, and the stems plus the channels in no group
  add up to the master before its limiter.
- **Cost**: three tracks of Sushi's 32, each a return and a send.

Every finding below is marked:

- **Measured (CI)**: asserted by a test in `tool/tests/test_groups_spike.py`,
  on CI's Sushi 1.3.0. A green run of the rig-container job is the
  measurement; the numbers it prints are in that job's warnings summary,
  each line starting `#400 groups spike:`. **This branch had not been run in
  CI when this was written**, so the figures themselves are not here yet:
  what each test requires is.
- **Read from source**: Sushi's source at tag 1.3.0 (elk-audio/sushi), file
  and line; or this repository's, file and line, on master at 66e5266.
- **Untested**: neither.

## What was read in Sushi's source

| What | Where (Sushi 1.3.0) | What it says |
|---|---|---|
| Tracks sharing an output are added | `src/engine/audio_engine.cpp:1190-1198` (`_copy_audio_from_tracks`), called at 480 and 485 after every track has run (472) | The output buffer is cleared once a chunk, then every track-to-output connection is `add`ed into its engine channel. Two tracks on one bus sum; neither overwrites. |
| Tracks run in the order the config lists them | `src/engine/json_configurator.cpp:257-259`; `src/engine/audio_graph.cpp:109-120` (`add` appends), 155-162 (`render` runs them in order on one core) | A track's place in `tracks` is its place in every chunk. With `-m n`, `add` deals tracks round-robin across cores (`audio_graph.cpp:117`). |
| A send to a return that has already run is a chunk late | `src/plugins/return_plugin.cpp:59-60` (`send_audio`), 151-173 (`process_audio`), 196-205 (the swap) | A send on the return's thread before the return has run this chunk writes into the buffer the return is about to output: no delay. After it, or from another thread, it writes into the next chunk's. |
| The chunk is 64 samples | `include/sushi/constants.h:30-33`, `CMakeLists.txt:66` | `AUDIO_CHUNK_SIZE`, the CMake default 64 unless a build sets another. |
| A send passes its track's audio through unchanged | `src/plugins/send_plugin.cpp:124-126` | `bypass_process` copies in to out; the send's gain is applied to what it sends only. |
| A send's gain is dB to linear, smoothed | `src/plugins/send_plugin.cpp:45-48`; `include/sushi/constants.h:43` | -120 to +24 dB, `dBToLinPreProcessor`; 20 ms smoothing. |
| A track's gain, pan and mute come after its plugins | `src/engine/track.cpp:154-198`, 380-411; the pan law at 28-46 | So after its sends: a track's own output is not what its send passed on unless its strip is at unity. At the centre the pan law is unity on both sides. |
| Changing a send's destination | `src/plugins/send_plugin.cpp:180-206` | `set_property_value` looks the return up and swaps the pointer and the return's sender list on the calling thread, with no event to the audio thread. Whether that is safe while it plays is **untested**. |
| Sushi's track limit | `src/engine/audio_engine.cpp:45` | `MAX_TRACKS = 32`. |
| The offline and dummy frontends | `src/audio_frontends/offline_frontend.h:36-37`, `offline_frontend.cpp:108-112` | Offline: 2 channels, bus 0 only. Dummy (`-d`): 10. The rig's JACK frontend: 8 (`base_audio_frontend.h:27`). |

And in this repository (`tool/src/sushi_rig/rigfile.py`, master at 66e5266):
each channel's track outputs to its own stem bus, `MASTER_BUS + 1 + index`
(2010), and sends to `master_return` (2014) at its level and pan; the master
is appended last (2055); the three-channel limit is `outputs = 2 * (1 +
len(rig.channels))` (1507-1513).

## How it was measured

`tests/test_groups_spike.py`, in CI's rig container (`rig-container.yml`
runs the whole suite less the browser tests, and fails on any skip). Offline
renders, with `render.render_offline` as the null tests use it, and one run
on the dummy frontend over gRPC, as `test_tuner_sushi.py` does.

**The rig.** Five mono channels, named by input and amp: `in1_nam` and
`in1_dry` (iD14 input 1 amped and dry), `in2_nam` and `in2_dry` (input 2),
and `mic`. The neural amp runs in Carla outside Sushi and is not in CI's
image, so each `nam` channel has an mda amp (Combo, Overdrive) in its place:
what is measured is the routing. Levels from -12 to -6 dB, `in1_dry` panned
-40 and `in2_nam` panned 30. Group a: `in1_nam` and `in1_dry`. Group b:
`mic`. Group c: nothing. Input 2's channels in no group.

**The prototype** ([`groups.py`](groups.py)) takes what `compile_rig` emits
and rewrites it: every channel's own output removed, a group track per group
(`group_<name>`: `group_<name>_return`, then `group_<name>_send` at unity
into `master_return`) on out 2-3, 4-5 and 6-7, and each grouped channel's
send(s) pointed at its group's return. To compile five channels it lifts the
three-channel limit while it compiles, and only that problem (`uncapped`).
`compile_rig` is not changed: every committed rig compiles to the same JSON,
which a fast test holds for the frozen rigs.

**One bus at a time.** The offline frontend has bus 0 only, so each render
keeps the whole graph and moves the one bus being listened to onto bus 0,
taking every other track's output away (`groups.view`). Every send still
runs, so what the master or a group's return gathers is the same in each.
The stimulus is the null tests' sweep on the left and the same sweep,
inverted and 6 dB down, on the right; input 1's channels and the mic hear
the left, input 2's the right.

What each test requires, all **measured (CI)** once green:

| Test | Requires |
|---|---|
| `test_option_b_two_tracks_on_one_engine_output_are_added` | (b): group a's bus, with both its channels' own outputs on it, equals the sum of the two rendered alone, within 1e-6. |
| `test_option_b_stem_is_the_channels_before_their_level_and_pan_and_option_a_after` | (a): group a's stem equals its channels at their sends' gains and pans, within 1e-5 (the gains worked out here, not by Sushi). (b)'s stem differs from it by more than half its peak: it is the channels before their level and pan. |
| `test_an_impulse_through_a_group_reaches_the_master_and_the_stem_on_the_sample_it_went_in` | An impulse at sample 2000 through `in1_dry` and group a, and one at 7000 through `in2_dry` and no group, are at 2000 and 7000 at the master on both sides, at full level, as with no groups; group a's stem has the first at 2000 and nothing of the second. |
| `test_a_group_before_its_channels_is_a_chunk_late_in_its_stem_and_the_master` | The control: group tracks listed first put the grouped impulse at 2064 in the stem and the master. |
| `test_a_group_after_the_master_is_a_chunk_late_in_the_master_only` | The other control: listed after the master, the stem is at 2000 and the master at 2064. |
| `test_the_grouped_master_nulls_against_the_same_rig_without_groups` | Two renders of the rig with no groups agree within 1e-6 (the chains are deterministic, so a null can be read), and the grouped master is within 1e-6 of them. |
| `test_the_stems_and_the_channels_in_no_group_add_up_to_the_master_before_its_limiter` | With the limiter taken off the master: the mix peaks below the limiter's -1 dBFS; the master with its limiter equals it within 1e-6; group c's stem is exactly silent; group b is the mic at its gain; and stems a + b + c plus the ungrouped channels at their gains equal the mix within 1e-5. |
| `test_a_grouped_rig_loads_as_compiled_and_an_idle_group_costs_little` | The grouped layout, all eight outputs, loads on the dummy frontend with every send's destination as compiled (`verify.diff_state`) and each group track holding its return and send. Then Sushi's own timings over 3 s: each group track's average under 1 % of a chunk (13.3 µs of 1,333 µs). |

The 1e-6 limits are float32 rounding of the same sums in another order. The
1e-5 limits compare Sushi's sums with ones worked out here from the gains
the config holds; Sushi turns a normalised gain into dB and dB into a
linear gain in float32. Each comparison of a send's gain starts 100 ms in,
after its 20 ms smoothing. None was loosened.

## The numbers

**Pending CI.** CI had not run this branch when this was written. The
rig-container job's warnings summary will carry, from the tests above:

- (b)'s sum against its parts, and (a)'s stem against its channels;
- (b)'s stem against (a)'s, relative to (a)'s peak;
- where the impulses arrived;
- the master's null against the rig with no groups, and two renders' against
  each other;
- the stems' sum against the master before its limiter;
- Sushi's timings of each channel, each group and the master, and the engine.

**Cost is CI-only.** The timings are of CI's runner, on the dummy frontend,
with two empty chains and the dummy frontend's own input: rough, and not the
laptop. The bound in the test (1 % of a chunk) is a claim that a group track
is cheaper than a light plugin (GxTuner running: 4.3-5.0 µs; MANIFEST), not
a figure for the rig.

## Recommendation: (a), group tracks between the channels and the master

Why (a):

- **A group's stem is what you heard.** Its channels arrive at their level
  and pan, because those are their sends' (measured (CI), the second test
  above). A muted channel's sends are bypassed, so it is out of the stem as
  it is out of the mix (read from source: `send_plugin.cpp:124-160`; an
  offline render cannot show a bypass, `test_send_return.py`).
- **One gain per channel side, as today.** Joining a group changes only the
  send's destination, `group_<name>_return` for `master_return`. Every
  level, pan, mute and pedal move works on the same sends it does now.
- **Any channel in any group, in any order of channels.** Every channel runs
  before every group, and every group before the master, so no assignment
  can put a send behind its return.
- **Room for a group fader** later: the group's send to the master, or its
  track's own gain for the stem, without touching a channel.
- **Cost**: three tracks of 32 (with the master, the tuner and selftest's
  probe track, 26 are left for channels) and a return and a send each.

Why not (b): the stem would be its channels at 0 dB and centred, whatever
the mix says, and with a muted channel still in it. To make it right, each
channel's level, pan and mute would be written twice: on its sends for the
master, and on its track's own strip for the stem. The two pan laws are the
same (`rigfile.pan_sides` is Sushi's `calc_l_r_gain`, `track.cpp:28-46`),
so it could be done, but every live move, pedal, blend and undo would set
both, and the strip, which the compiler keeps at unity today because it
acts after the send (`rigfile.py`'s docstring), would carry the mix. Its one
advantage, no extra tracks, saves three tracks of 32.

Also considered, (c): each channel sends twice, once to the master and once
to its group, and the group track has no send. The master path would not
change at all, but every channel's sends double (four when panned), with
two gains to keep in step, for the same result as (a).

**What the compiler would need** (read from our source, not built):

- a `groups:` setting in the rig file (or the recording panel's), naming up
  to three groups and their channels;
- `check_rig` counting outputs as 2 x (1 + groups), not channels, so a rig's
  channel count is limited by its inputs, the 32 tracks and the CPU;
- each channel's `outputs: []`, a track per group on out 2-3, 4-5, 6-7, the
  grouped channels' sends at its return, and the group tracks between the
  tuner and the master (`compile_rig`, around `rigfile.py:2010-2066`);
- `group_*` names reserved, as `master` and `tuner` are;
- the patchbay and recorder taking stems from the group buses, a take's
  `take.yaml` naming each group's channels, and `transport.rig_stems` no
  longer refusing a channel with no output (`transport.py:607`);
- a channel moved between groups listed in `RESTART_REASONS` until a live
  change of a send's destination is shown safe.

A channel added live goes after the master (`audio_graph.cpp:109-120`), so
its send to a group lands a chunk late, then the group passes it to the
master on time: 1.3 ms late overall, as a live-added channel sending straight
to the master already is (ADR-0002). Read from source, untested.

## Untested

- **The JACK frontend.** Its eight outputs are exactly what the layout uses;
  the load was on the dummy frontend, which has ten. Nothing here ran on the
  laptop.
- **Multicore.** `up` runs Sushi on one core. With `-m`, tracks are dealt to
  cores round-robin, and a send between cores is a chunk late.
- **Changing a channel's group while it plays** (a send's destination over
  gRPC): read from source as a pointer swap off the audio thread, not tried.
- **Mute inside a group**: read from source, not rendered (offline a
  bypassed send still sends, `test_send_return.py`).
- **The neural amp**: it runs in Carla outside Sushi and feeds Sushi's
  inputs (in 0 and in 2 in Sonny's layout), so it is upstream of every
  channel and changes nothing here; not in CI's image, so not rendered.
- **The laptop's CPU** for group tracks, and how many channels fit.

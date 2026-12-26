**CI probes adding a channel live, on JACK (#400, ADR-0002's option C1).**
*Before:* that Sushi can add a track while it plays, and that one added
after the master reaches it a 64-frame chunk late, had been read from
Sushi's source and never tried; the live removal probe (#190) ran on the
offline frontend, not on JACK. *Now:* `tests/test_live_add_sushi.py`
(marked `slow`, so in the rig-container job) runs Sushi 1.3.0 on a dummy
jackd with one channel playing noise on input 0 into the master, and this
process recording the master and the stems frame for frame. Twenty times,
on one gRPC connection and with `live.py`'s read-back helpers, it creates
a track and its plugin (mda Overdrive, or mda JX10 every other time), a
send pointed at the master's return and then bypassed, and its stem on
outputs 4 and 5, and only then its source (input 1, or for JX10 a keyboard
connection and a note sent over gRPC); un-bypasses the send, holds it half a second, bypasses it
again (the removal ADR-0002 proposes) and takes the stem off. It asserts
that the playing channel's stem is its input, at the gain and lag fitted
before the first add, at every frame of the run; that nothing of an added
channel is in the master before its send is un-bypassed or after it is
bypassed; that the send's gain, read window by window against the added
channel's own stem, never steps more than 0.35 in 2 ms (Sushi's 10 ms
ramp is about 0.2, a cut 0.5 or more); that each added channel is in the
master at unity, exactly one chunk after the playing channel; and that no
xrun is reported. Its numbers go into a warning. The run is in JACK's
freewheel mode, each cycle held to the clock by the recording client: the
dummy jackd has no realtime scheduling, and a loaded runner would miss
cycles that are its own, not Sushi's (#212's amp test met it). Checked
here with a stand-in client under four busy loops at a load of about 15:
5.003 s of wall time recorded 5.003 s of audio, no xrun while freewheeling,
and the stand-in's output exact to its input at every frame. Sushi's JACK frontend
will not start without `/dev/snd/seq`, so `ci/Dockerfile` builds the tuner
spike's sequencer stand-in (`tool/spikes/tuner/alsa_seq_standin.c`) in a
stage of its own into `/opt/alsa-seq-standin`, and the test preloads it
into Sushi alone; it delivers no MIDI, so the keyboard connection is made
and read back but carries nothing. The analysis is tested without Sushi on
simulated recordings (a clean run passes; a cut, a channel early or a
period late, a dropout, a channel heard early and an xrun each fail by
name), and the recorder on a jackd with a stand-in client as above.

Run here on Sushi 1.3.0 (the release's AppImage, approved by Sonny for
local tests on 24 Dec; CI's Sushi is still what counts), with Ubuntu's
mda-lv2 and the stand-in. **It found an ordering fault**, which the first
order made: a send is created playing, and its 10 ms bypass ramp moves only
while it has a destination (`send_plugin.cpp`, `should_process() &&
_destination`). Bypassed before it was pointed at the master, it stayed
half-way, and once pointed it played the ramp's tail of its source into the
master before anything un-bypassed it: about 447 frames (9 ms) at -11 to
-14 dBFS, on every plain channel, in every run. The order is now: point
the send at the master while the track is silent, bypass it, wait 30 ms
for the ramp to run out, then connect the source. With that, 12 runs of
the module in 12 passed under four busy loops (load about 18 on four
cores), 240 adds and mutes: the playing channel exact at every frame, no
xrun while freewheeling, every added channel at unity and exactly 64
frames after the playing channel (input 1 to its own stem 256 frames, as
input 0 to the playing channel's), the send's largest step in 2 ms 0.21 to
0.29 coming in and 0.21 to 0.27 going out, against 0.77 to 0.84 for a cut
in the simulated control. Each gRPC step took 8 to 61 ms. Not yet run in
CI's image, which was not built where this was written. Not shown here: PipeWire, the iD14, the laptop's CPU and
realtime scheduling, and a channel's track deleted while the sound plays.
*(2026-12-24)*

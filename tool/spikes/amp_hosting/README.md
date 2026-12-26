# Two NAMs in Carla (#128)

Answers #128's first question: one Carla per amped channel, or one Carla
holding every NAM. The decision it feeds is
[ADR-0003](../../../docs/adr/0003-amp-per-channel.md).

**Run on 2026-12-24** in a container with:
- Ubuntu 24.04's Carla 2.5.8 and jackd2 1.9.21;
- neural-amp-modeler-lv2 v0.2.5, built as #212's `scripts/build-nam.sh`
  builds it, with NAM Core's MIT example model as `test.nam`.

jackd ran on its dummy driver at 48 kHz and a quantum of 256. A 220 Hz sine
at −23 dBFS was played into each NAM, and each NAM's output measured in the
same JACK client. **Nothing ran on the rig, under PipeWire, or with Sonny's
models. No CPU figure is taken: the dummy driver says nothing about the
laptop.**

## What it found

1. **Two Carlas started as the rig starts one today:** the same project, and
   the same OSC port asked for (23752 here, to keep off the rig's 22752).
   - The first is client `NAM`, on OSC 23752.
   - The second is client `Carla.01/NAM`, with ports
     `Carla.01/NAM:Input` and `:Output`, on OSC **23753**.
   - Neither says a word about it.
2. **Each Carla with its own `CARLA_CLIENT_NAME`, plugin `<Name>`, and
   `CARLA_OSC_TCP_PORT` and `CARLA_OSC_UDP_PORT`:**
   - The clients are `NAM-in0` and `NAM-in2`, each with its own `Input` and
     `Output`. The OSC ports are the ones asked for, 23760 and 23770.
   - Output Lvl −20 sent to `/Carla_in2/0/set_parameter_value` on 23770
     moved `NAM-in2` from −42.35 to −62.35 dBFS, and `NAM-in0` not at all.
   - A message to `/Carla/0/…` was refused. Carla's log said "message not
     for this client -> '/Carla/0/set_parameter_value' != '/Carla_in2/'".
   - `NAM-in2`'s Carla was stopped and started again on the same project
     and port, as a model change restarts it. Its ports were back after
     0.32 to 0.47 s over three runs. `NAM-in0` had **no silent block** in
     about 250 blocks of 5.3 ms across it.
3. **One Carla holding both NAMs, as plugins 0 and 1:**
   - Each is still its own JACK client (`NAM-in0`, `NAM-in2`).
   - `/Carla_amps/1/set_parameter_value` set only the second.
   - Restarting that one Carla silenced **both** for 56 and 58 blocks
     (about 0.3 s).

## Read from Carla 2.5.8's source (tag v2.5.8, 4f94d61)

- **OSC ports:** `CARLA_OSC_TCP_PORT` and `CARLA_OSC_UDP_PORT` set them. When
  the port asked for is taken, Carla tries the next four
  (`source/backend/engine/CarlaEngineOsc.cpp:69-70`, `:94`, `:127`).
- **OSC paths:** a message is for this engine only if its path starts with
  the engine's name, with every character but letters, digits and `_` made
  `_` (`CarlaEngineOscHandlers.cpp:86-94`, `CarlaString::toBasic`).
- **No live model change over OSC:** `set_custom_data` is a TODO that
  returns at once (`CarlaEngineOscHandlers.cpp:196-197`). A model is that
  custom data, so either option needs a restart to change one.
- **Client names:** in multiple-client mode, each plugin opens a JACK client
  named after it. When JACK renamed the engine's main client, Carla puts
  `<name>.<suffix>/` in front of every plugin client
  (`CarlaEngineJack.cpp:1504-1519`, `:1950-1975`).
- **Process mode:** it comes from Carla's settings file, not from the
  project. The default with JACK is multiple clients
  (`source/frontend/carla_host.py:3330`, `carla_shared.py:316`).

## Not done

- Anything on the rig: CPU of two NAMs at the rig's quantum, the dry-to-amped
  offset of one socket, and a model change's gap through PipeWire and the
  supervisor's links. Sonny's steps are in the ADR.
- Carla's own `--cnprefix` option, which would prefix every client of one
  Carla. It isn't needed while each Carla names its engine and plugin.

## Running it

```bash
python3 tool/spikes/amp_hosting/spike.py --nam DIR --work /tmp/amp-hosting \
    --python python3.12
```

`DIR` is where `scripts/build-nam.sh` put its build. `--python` names the
Python whose PyQt5 Carla's frontend can load. Here `python3` was 3.13 and
PyQt5 was built for 3.12. The Python running the script itself needs
JACK-Client, numpy and python-osc. It prints its findings as JSON.

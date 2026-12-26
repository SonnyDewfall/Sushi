**A session Sushi sends that cannot be decoded.** test_limits_sushi.py,
run on the approved local Sushi 1.3.0, passed 40 of 41 runs on
24 December. After the machine restarted it failed every run, at its
first look at the session: gRPC INTERNAL, "Exception deserializing
response!", and protobuf's "Wire format was corrupt" for `SessionState`.

The raw reply showed the cause. The OSC state, field 3, is two bytes:
`08 f5`, the bool `enable_all_processor_outputs` sent as 0xf5. That is a
varint that does not end, so Python's protobuf refuses the whole reply.
Sushi's source (1.3.0, as cloned) says why. With no OSC frontend,
`SessionController::_save_osc_state` returns a `control::OscState` whose
bool it never set (src/engine/controller/session_controller.cpp,
include/sushi/control_interface.h). Whatever byte is there is sent, and
anything of 0x80 or more breaks the reply. Sushi has no OSC frontend on
the dummy frontend (`-d`, as the tests and `verify` run it) or with
`--no-osc`. The rig runs Sushi on JACK with OSC (`rig.py`), so there the
bool is set: from the code, not seen on the rig.

Nothing reads the OSC state. So `live._session_plugins`, given the
address, now reads the session again when the reply could not be decoded.
That read is a call by name with a 10 s deadline. It decodes the reply
with field 3 taken out (`live.without_field`), using the message class
elkpy registered. Any other failure is raised as before. Every read that
names a Sushi by address passes it down.

After the change, test_limits_sushi.py passed 5 of 5 on the same Sushi.
New tests in tool/tests/test_live_session.py:
- the reply as seen, refused whole and decoded without field 3;
- the field taken out byte for byte, with what follows it kept;
- the read again;
- every other failure raised;
- each read passing its address.

The code was broken 11 ways on purpose, and the tests caught every
break. Fixes #435.

After the review, four more:
- **A log line.** Each OSC state dropped is said on stderr, once per
  process for each value (`_OSC_SAID`). Here the value changed with every
  look: `08 a2`, `08 a3`, `08 a5`, `08 a6` in three runs.
- **Plain failures.** A reply still undecodable without field 3 is
  `LiveError`, "Sushi's session could not be read: its reply cannot be
  decoded, even without its OSC state".
- **No default address.** A caller that passes its own controller and names
  no address is not read again from `localhost:51051`, which may be another
  Sushi. The first error is raised instead. The five reads' default is now
  `UNNAMED_ADDRESS`: the same address, but told apart from one named.
- **A real reply.** A reply captured from the same Sushi on `-d` is now a
  fixture: tool/tests/fixtures/sushi_session/, with its README. It decodes
  to its three tracks.

The four were broken 10 ways on purpose, and the tests caught every
break. *(2026-12-25)*

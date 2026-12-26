# Sushi's SaveSession reply, as sent: `live._session_without_osc`'s fixtures

**Captured, not written.** `save-session-osc-state-d6.bin` is the raw reply
(3768 bytes) of one SaveSession call to Sushi 1.3.0, the approved build
(commit 08f24e9), started headless with `-d` as the slow tests start it, on
2026-12-24 in the dev container, by a raw gRPC call (no elkpy parsing in
between). The rig loaded was test_limits_sushi.py's: a channel `board` of
GxEchoCat then Calf Multi Chorus, the compiler's tuner and master, from
plugins/.

Its `osc_state` (field 3) is `08 d6`: Sushi's never-set
`enable_all_processor_outputs` bool sent as 0xd6, a varint cut short, so
protobuf will not parse the reply ("Wire format was corrupt"). Without that
field it parses to every track and processor. Why Sushi sends it is in
`live.SESSION_OSC_STATE` and in changes/2026-12-25-a-session-sushi-sent-undecodable.md.
tests/test_live_session.py reads it.

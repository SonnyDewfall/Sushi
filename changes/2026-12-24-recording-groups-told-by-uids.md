**Recording groups: a group's track is told by Sushi's uids (#400).**
*Before:* on a running rig a group's track was known by its names alone,
`group_<x>` with `group_<x>_return` then `group_<x>_send`, and a rig
without group x may call a channel `group_x`: given a plugin called
`group_x_return`, that channel vanished from GET /live, its mix, GET
/live/plugins and the rack, its level and mute were refused, and so was a
plugin added to it live. *Now:* a group's track also needs its return and
send to be Sushi's own by uid (`rigfile.is_group_chain`), on every running
path and in rig.js; a compiled one needs the same of its plugins
(`is_group_track`). GET /live reads the session's uids only when a track is
shaped as a group's, once for a rig, and again after a start, stop or
switch. The reviewer's channel is a channel throughout. *(2026-12-24)*

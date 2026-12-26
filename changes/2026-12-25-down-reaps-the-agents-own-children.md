**The agent's stop waits for every child of its own in the rig's group.**
*Before:* the agent's `down` let its watch reap the children it had started,
and nothing else. An agent that is a reaper (pid 1 in a container, as the test
suite is in CI, or a subreaper) becomes the parent of any process orphaned in
the rig's group, such as the children of a Carla that crashed. Nobody waited for
those, and a zombie still counts as a member of its group. So the stop failed as
"survived SIGKILL", and the rig stayed held, its dry links still reported in
/health. *Now:* `rig.down` takes the poll that `stop_group` already took, and the
agent passes the same reap its failed-start teardown uses. Its known children
are polled first, so each keeps its exit status, and then any other child of its
own in the group is waited for. A new test puts a child of the test process the
watch does not know into the held group and checks that the rig stops and its
dry record goes. *(2026-12-25)*

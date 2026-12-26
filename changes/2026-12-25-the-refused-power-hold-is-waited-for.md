**Stand-ins that exit at once are waited for, not slept for.** Ten tests
in the supervisor's tests let a step go on after 0.3 s, "long enough" for
a stand-in to have exited, or for the agent to have seen it. Under load
that was not always long enough. The first found was the refused power
hold's: its stand-in exited after startup, and the warning, rightly, was
not given. That test failed 19 times in 60 with 40 busy processes on four
cores, and passed 80 in 80 once it waited.

**Now:** a helper waits for the stand-in to exit without reaping it, so the
agent still sees the exit itself. Each of these was made 0.5 s late and
failed, then waited and passed, with the late start too:

- the refused power hold's startup warning;
- the warning when the power hold has no daemon at all;
- the warning when logind refuses the sleep lock;
- an optional qpwgraph that dies at start: a warning and a crash;
- a child that exits during a failed start, listed with the failure;
- a Carla that exits on its new model, said, and the old one back.

Each still fails when the agent does not say what it tests.

Two failed starts check that neither hold is listed beside the cause. Made
late, they did not fail: a late exit is not seen at all, so they passed
without testing their point, even with the holds listed. They now wait for
the exit too, and listing a hold fails them, late or not.

**Left as they were**, since lateness cannot make them fail:

- **A tap killed once linked**, refused as not started. Late watches leave
  the start to see it first, which is refused the same way.
- **An impostor pid never signalled.** The sleep is a wait for nothing to
  happen, so no event can stand in for it.
- **A restart's failed start**, whose 0.3 s is time for a stand-in to write
  its log, not for one to exit.

Test only; the agent is unchanged.
*(2026-12-25)*

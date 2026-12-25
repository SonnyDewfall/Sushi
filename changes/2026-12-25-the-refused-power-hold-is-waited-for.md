**A refused power hold is waited for, not slept for.** The test of a power
hold that polkit refuses checks that `up` warns the hold exited during
startup. It let Sushi be ready after a 0.3 s sleep, "long enough for the
hold to have gone". Under load that was not long enough. The hold's
stand-in then exited after startup, and the warning, rightly, was not given.

**Before:** with 40 busy processes on four cores, it failed 19 times in 60.
A stand-in started 0.5 s late fails it every time.

**Now:** Sushi is ready once the stand-in has exited, so it always exits
during startup. The test waits for the exit without reaping the process,
so the agent still sees the exit itself. It passed 80 times in 80 under the
same load, and with the late start. A hold whose startup exit is not warned
of, or is taken as a crash, still fails it.

Nine other tests in the same file sleep 0.3 s for something to have gone.
They are unchanged here.

Test only; the agent is unchanged.
*(2026-12-25)*

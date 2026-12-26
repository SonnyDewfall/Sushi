**The keep buffer's tests close the recorder they arm**

Twenty-five tests (15 in `test_keep.py`, 4 in `test_agent_keep.py` and 6
in `test_agent_live_mode.py`) armed a keep buffer in an in-process recorder
and never closed it. The buffer's watcher thread kept polling for the rest
of the test run. It did no harm, because the poll does not touch numpy, but
it is the same leftover that made a take's writer fail in a later test
(#470).

Each now passes its recorder to a `closing` fixture. Once the test is done,
the fixture closes the recorder as the recorder process does at its end,
and then checks that no buffer watcher or take writer started during the
test is still running. The fixture is asked for after `monkeypatch`, so it
closes the recorder before the test's patches are undone. A whole run now
leaves no watcher and no writer running after any test. *(2026-12-26)*

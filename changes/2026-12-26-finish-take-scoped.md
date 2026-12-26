**A test that finishes its take checks only the writer it started**

The three agent tests that finish the take they leave recording (#470)
checked that no take writer was running anywhere in the test process
afterwards. So a writer left running by some other test would have failed
all three, and blamed them for it. Each now notes the writers running as
it begins, and checks only that none started since is still running once
its take is finished. A writer left running by a test that ran earlier no
longer fails them. One of their own that outlives the finish still fails
them, as before. *(2026-12-26)*

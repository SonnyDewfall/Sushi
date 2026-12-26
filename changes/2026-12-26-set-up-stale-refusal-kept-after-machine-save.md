**A rig refused as stale stays said after the machine file saves.**
*Before:* when one Save in Set up wrote the machine file but the rig's file
was refused `stale` (another writer had changed its channels since the
read), the screen read both files again for the machine file's new hash.
That read cleared what was said, so the refusal and its **Read again** key
went, and the line said "Nothing changed…" as if the rig had saved.
*Now:* the refusal lines and the stale state are kept through that read,
so the screen says the rig was not saved and offers **Read again**. Tested
in Chromium on exactly that case. *(2026-12-26)*

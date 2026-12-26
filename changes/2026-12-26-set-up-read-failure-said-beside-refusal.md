**A failed read after a machine save is said beside the rig's refusal.**
*Before:* when Save wrote the machine file but the rig's file was refused,
the screen read both files again. If that read failed, it said the file
"could not be read", and putting the refusal back then hid that line.
*Now:* both are said, the refusal first, then the failed read. Tested in
Chromium with the read made to fail. *(2026-12-26)*

**A channel's Add amp and Remove amp follow the file after an Undo.**
*Before:* the channel panel's Add amp and Remove amp were drawn from the
rig's file as read when the panel opened and after their own writes. After
an Undo, or any other write to the file, they still showed what the file
had before, and a press was then refused as a file changed since it was
read. Nothing tested that refusal, or Undo after either key. *Now:* each
forced re-read of the running rig's file after a write reads the panel's
copy again too. Two browser tests: a file changed by hand between the panel
and the press is refused, says so, and is not written over; and Undo after
Add amp and after Remove amp puts the file back, the panel following it.
Each fails with its code taken out. *(2026-12-26)*

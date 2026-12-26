**A rig's layout save refuses a file changed since it was read.**
*Before:* the set-up screen read a rig with `GET /rigs/{name}/layout`, and
posted the whole layout back on Save, and the desk's Add amp and Remove amp
did the same in a smaller window. `POST /rigs/{name}/layout` took no word
of which file the layout was made on, so an edit that landed in between (by
hand, from another page or another screen) was quietly written over.
*Now:* the layout read gives the file's hash, as `GET /machine` does for the
machine file, and the save must send it back. A file that is no longer the
one read is refused (409 `stale`, "changed since it was read: nothing was
written"), checked under the rig files' lock, and nothing is written. A
save without the hash is a 400. The answer has the hash as written. The
set-up screen sends the hash it read the rig at and offers Read again on
the refusal, as it does for the machine file. The desk sends the hash of
the file as it read it again at the press. Tests: the agent's refusal, the
400, the hash read and answered, the set-up screen's refusal and its save
once read again, and the desk's refusal of an edit landing mid-save. *(2026-12-26)*

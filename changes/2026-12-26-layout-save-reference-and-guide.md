**The reference and the guide describe the rig layout save's checks.**
*Before:* the reference's curl example for `POST /rigs/{name}/layout` sent
no `hash`, and its description named none of `hash`, `amps_hash`, the 400
without them, the 409 `stale`, or the hashes in the read and the answer.
The guide said nothing of what Save does when a file changed since the
screen read it. *Now:* the example sends the `hash`, the description says
what each hash covers, when each is needed, what each refuses and that the
answer gives both as written, and the guide's Set up section says when a
Save is refused, what **Read again** does, and which knobs saved on the
desk are kept. *(2026-12-26)*

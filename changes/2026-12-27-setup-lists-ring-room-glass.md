**The set-up lists' room for a focus ring is 6 px, Glass's reach, and its
tests check more.** The room inside each set-up list was 4 px, the reach
of Rack's outline, but Glass draws its ring as three bands of shadow 6 px
out, so its outer band was cut by 2 px. The room is now 6 px. The ring
test takes a ring's reach from the shadows focus adds as well as from the
outline, and it runs in Rack and in Glass, where a room of 4 px fails it.
A new test checks that the room moves nothing: every element in
a list is drawn where it would be without the room. A version that kept
the padding without the margin that takes it back passed before, and now
fails. Each state's checks also name controls they must have looked at,
so a selector that matched nothing cannot pass. The rule that kept a
channel's settings from shrinking is gone: none of them has a min-height
of its own, so none shrinks, and dropping the rule changed nothing even
with the column forced shorter than its settings. *(2026-12-27)*

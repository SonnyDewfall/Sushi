**Old page, part 6: the old page's CSS.** style.css loses the rules that
can match nothing the desk draws: 132 rules whose every selector needs a
class no live script or index.html sets (the old rack, stage, drawer,
activity zone, Pedals panel, tuner, lock, Undo, steps and the rest), and
the dead selectors in 9 lists whose others live (`.empty`, `.act`,
`.channels .agent`, `.shown .label/.value/.note`, `.wiring .selector`,
`.files code`). Five of those went dead with part 5's offers (`.act`,
`.rig-act.primary`, `.rigfile-result .offer`) or never matched on the desk
(`a.rig-act`, `.dismiss.small`). Comments left describing removed rules go
with them, and so do the empty phone blocks and blank runs left by earlier
pruning. Every rule removed holds a dead selector, and no other rule
changed, checked by comparing the parsed rules. Every element's computed
style in the desk's Play, Edit, a unit's panel and each of the panel's
tabs, at 1280x800 and 390x844 over the stand-in rig, is the same before
and after. **Not run** on the rig. *(2026-12-19)*

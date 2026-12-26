**`test_ci_split.py` holds the shards to the whole browser selection.**
Two of `test_ci_split.py`'s tests named what they held to: the shard
test took one file's browser tests (`test_ui_help.py`, at least three),
and the marks test one `test_ui.py` test asking for `browser` itself. A branch that
removed the old page's tests left `test_ui_help.py` two and that test gone,
and both failed on the merge of master. They now take what the job takes,
`tests/test_ui*.py` as found: the shards are of the whole browser selection,
and every test in those files that asks for `browser` itself or for
`blank` is held to being marked, at least one of each. *(2026-12-11)*

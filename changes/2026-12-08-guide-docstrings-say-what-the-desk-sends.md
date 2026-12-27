**The guide's code says what the desk sends it.** *Before:* guide.py's
docstrings described the old screens: `?from=` as `stage`, `rack`,
`new-rig` or `desk`; "Back to the rig" with none opening the stage on a
phone and the rack on a laptop; and `img/rack.png` as the example of a
picture, which the guide no longer has. *Now:* `back_from` says it gives the
`from` as taken (one of `BACK`), the page's `back` is the `from` the guide
was opened with (`desk` from the page), and the example is `img/desk.png`.
The desk stack rewrote the module's Links paragraph, `BACK`'s comment and
`back_href`'s docstring the same way, with `BACK` sending `desk` and the old
screens to `/`, and its words are the ones kept. No code changed. A test
holds it to the page: every `helpLink` call in rig.js and app.js passes
`"desk"`, every `from` rig.js can send is one `BACK` takes, and the
docstring names `desk` as the one the page opens it with; it fails on the
old docstring. **Not run**: a browser. *(2026-12-08)*

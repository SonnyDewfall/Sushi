**The guide's code says what the desk sends it.** *Before:* guide.py's
docstrings described the old screens: `?from=` as `stage`, `rack`,
`new-rig` or `desk`; "Back to the rig" with none opening the stage on a
phone and the rack on a laptop; and `img/rack.png` as the example of a
picture, which the guide no longer has. *Now:* they say that the page sends
`desk` alone, from the library's Help tab, that the other three are the old
screens' and still taken for a link made before, that their way back is an
old address the page opens as the desk (`#new-rig` the Rigs tab with New
rig's form in Edit), and that with no `from` the way back is `/`, the desk;
the example is `img/desk.png`. No code changed. A test holds it to the page:
every `helpLink` call in rig.js and app.js passes `"desk"`, every `from`
rig.js can send is one `BACK` takes, and the docstring names `desk`; it
fails on the old docstring. **Not run**: a browser. *(2026-12-08)*

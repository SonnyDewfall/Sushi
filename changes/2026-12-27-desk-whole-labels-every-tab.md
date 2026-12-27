**The whole-label test reaches every tab's items, the More panels and armed keys**

The browser test that checks each desk key shows all its words and is at
least 24 px tall now runs over a fuller stand-in, so it reaches the keys
of what each tab lists. Plugins lists the plugin library and its Adds,
Takes has a take with a Save for each stem, Pedals has an old MIDI line
with its Drop, and Messages has the recorder's exit with its Dismiss. It
also checks a plugin's More panel, each channel's More panel and the amp's
More panel. It checks the armed words too: a rig's **Switch?**, a channel
Remove's **Sure?**, a Revert over unsaved work (**Drop?**), the Rig
plate's Stop (**Sure?**) and the amp's Load (**Restart?**). It runs at
1280x800 and 390x844, in Rack and Glass.

It found no other cut label, so the page is unchanged. To show the test
fails where a label is cut, each newly reached key was narrowed in turn,
and each time the test failed on that key.

Not measured: Setlists' own forms, `select`s, and the keys that arm only
after a refusal (a channel's Load and With amp, whose first press loads,
and Reload).

One fix to the stand-in: a stand-in with both a recorder and pedals lost
its pedals, because the recorder wrote a machine file without the FBV
controllers. It now writes the same machine file as the rest of the
stand-in.

*(2026-12-27)*

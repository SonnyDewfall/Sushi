**GET /profiles keeps each profile's parse until its file changes.**

**Before:** the agent parsed every profile under tool/examples/profiles/ on
every GET /profiles. That is 17 files of pure-Python YAML: about 0.2 s on an
idle machine, and 4 to 10 s in a loaded test run. It held the GIL from the
agent's other requests meanwhile.

**Now:**
- **Each file's parse is kept** by its real path and its `(mtime_ns,
  ctime_ns, size, inode)`. The folder is listed on every request, so a
  profile added, removed, edited or replaced is seen on the next one, with
  no restart. The ctime catches a rewrite in place that puts the old mtime
  back (`cp -p`, `touch -r`, `rsync -t --inplace`).
- **A file changed within 2 s of being read is read again next time**, by
  its ctime. A second write in the same filesystem tick, at the same size,
  would leave its stat as it was.
- **The file read is the resolved one**, so a symlink retargeted mid-read
  cannot put one file's parse under another's key. It is resolved with
  `os.path.realpath`, so a symlink loop stays one problem line on every
  Python.
- **A bad file gives the same problem as before.** A parse that fails is
  kept as its error without a path, and each answer names the file it was
  asked by, so a symlink, or a folder reached by two spellings, names its
  own. A file that could not be read is asked again, since a `chmod` can
  mend it without touching its stat.
- **The answers are unchanged.** Each request gets copies, and one lock
  keeps the agent's threads from seeing a half-made entry.
- **Preset reads (`/plugin-presets`) use the same cache.** It is one for
  the process, so the agents of a test run share it.

GET /profiles through the agent's route took a median of 203 ms before and
9 ms after once kept, on an idle machine. With twelve busy processes on
four cores it was 774 ms before and 30 ms after. The first request still
parses everything.

Tested with unit tests and timed in this container; not run on the rig.
*(2026-12-27)*

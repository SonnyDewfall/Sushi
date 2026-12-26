# Many channels: the spike (#400)

Written 2026-12-24. The spike's findings are in
[docs/design/channels.md](../../../docs/design/channels.md), and the decision
they lead to is [ADR-0002](../../../docs/adr/0002-many-channels.md),
*Proposed*. Nothing was built and nothing on the rig was touched.

## What was done

- **Read:** Sushi 1.3.0's source (the 1.3.0 tag of elk-audio/sushi), its gRPC
  API at the commit that tag pins (elk-audio/sushi-grpc-api `d4584f9`), and
  elkpy 1.3.0, whose `sushi_rpc.proto` is the same file byte for byte
  (checked with `diff`). Also this repository's compiler, take planner, live
  edits and earlier spikes. File and line for each finding are in the
  design page.
- **Not measured:** CPU and live adds. The Sushi AppImage could not be
  fetched into this container, because `gh release download 1.3.0 --repo
  elk-audio/sushi` was refused with "HTTP 403: GitHub access to this
  repository is not enabled for this session." The design page's CPU
  figures are earlier measurements, which it cites, and its totals are
  estimates.
- **Rendered:** every diagram in the design page and the ADRs, with
  `render_mermaid.py` below.

## render_mermaid.py

Renders each ```mermaid block of a Markdown page to SVG and PNG, and exits 1
if any block does not parse, naming its line. GitHub shows a block that does
not parse as an error box, so this is the check before a diagram is pushed.

```bash
# once, somewhere outside the checkout
npm install @mermaid-js/mermaid-cli          # PUPPETEER_SKIP_DOWNLOAD=1 if a Chromium is already there
echo '{"executablePath": "/opt/pw-browsers/chromium", "args": ["--no-sandbox"]}' > puppeteer.json

python3 tool/spikes/channels/render_mermaid.py docs/design/channels.md docs/adr/*.md \
    --out /tmp/diagrams --mmdc-dir <where npm installed> --puppeteer puppeteer.json
```

It was run with mermaid-cli 12.2.0 and the Playwright Chromium in the dev
container. A block with a syntax error made it exit 1 with Mermaid's "Parse
error on line 2". Parsing is not legibility: Mermaid's C4 diagrams parsed
but were unreadable, so look at the PNGs as well.

**As a docs test:** this would be cheap to turn into one. It needs one Node
package and a Chromium, which CI's browser-test job already installs. Each
diagram would take about 2 s: 14 renders here (an SVG and a PNG of each of
the seven diagrams in channels.md) took 28 s. It is not in CI, and adding it
is a separate decision.

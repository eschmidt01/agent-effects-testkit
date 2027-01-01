# Visual assets

The logo and examples are local. The screenshots use synthetic data, system
fonts and the same HTML readers can open in the documentation.

| Asset | Source |
| --- | --- |
| [Logo](mark.svg) | Original vector mark for Agent Effects. The docs also use it as the favicon. |
| `replay-*.png` | [Policy comparison](../index.md#replay) at desktop and mobile widths in light and dark mode. |
| [Social preview](social-preview.png) | The same comparison and headline at 1280 × 640, with the navigation hidden. |
| [Report preview](failure-report.png) | Summary of the [synthetic refund report](../reports/refund-lost-ack.html). |
| [Terminal recording](agent-effects-demo.gif) | CLI session recorded with `source/agent-effects-demo.tape`. |

## Refresh the screenshots

Run these commands from the repository root with Google Chrome installed.
The capture script uses Playwright in a separate environment. It opens the
local build with network access disabled.

```bash
uv run --locked --extra dev --extra docs python scripts/generate_failure_report.py
uv run --locked --extra docs make check-docs
uv run --no-project --with playwright python scripts/capture_docs.py site
```

Compare the rendered README in both themes before committing. Fonts and
rasterization can vary by platform.

## Refresh the recording

Use a clean checkout with the current `agent-effects` command on your path
and no existing `.agent-effects/` directory. This keeps the bundle wildcard
unambiguous.

```bash
vhs docs/assets/source/agent-effects-demo.tape
```

Check the first, middle and final frames for absolute paths, usernames,
unexpected failures or unfinished commands.

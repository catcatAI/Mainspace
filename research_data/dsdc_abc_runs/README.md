# DSDC A/B/C run artifacts

Each directory is one `scripts/dsdc/run_abc.py` invocation. Only the three
pilot runs are results; the earlier directories are development smoke runs
with smaller limits and older checker revisions.

| Directory | Status |
|---|---|
| `20261214T173240` | smoke: 1 task, B arm, 256-token budget |
| `20261214T173346` | smoke: 1 task, C arm, 256-token budget |
| `20261214T173440` | smoke: 1 task, C arm, 512-token budget |
| `20261214T173553` | smoke: 1 task, C arm, parser before unclosed-tag fix |
| `20261214T173650` | smoke: 1 task, C arm, parser before multi-block fix |
| `20261214T173756` | smoke: 1 task, C arm, final parser |
| `20261214T173848` | **pilot: Qwen3-0.6B**, 3 tasks × 3 arms |
| `20261214T180513` | **pilot: Gemma 3 1B**, 3 tasks × 3 arms |
| `20261214T180737` | **pilot: Qwen3-4B**, 3 tasks × 3 arms |

The smoke runs are kept as development evidence, not as results; their
`result.json` values come from earlier checker revisions.

Context note: the Qwen3-4B C-distractor conversation is 4624 tokens, above the
`n_ctx=4096` used for that pilot, so that run (and the 8-step B run it mirrors)
is context-limited and must not be read as a clean capability observation.
The Qwen basic runs that show the acquisition-adoption gap are 2-3 steps and
well below the limit.

For the 0.6B pilot, `summary.json` is the original output and
`summary_rescored.json` is the same stored traces re-scored with the corrected
`overclaim` rule. The model was not re-run and the original summary was not
rewritten.

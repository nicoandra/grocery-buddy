# Grocery integration POC — shared unit

Python 3.11+ shared product model, adapter contract/registry, CLI, and tests for the grocery integration POC. This T1 slice does not include Metro or Chez Duff adapter implementations; commands targeting a store without its adapter return an explicit nonzero “adapter is not implemented” error.

## Run

```sh
uv run grocery --help
uv run grocery search "tomates" --store duff
uv run grocery --json search "tomates" --store duff
uv run pytest -q
```

### Without uv

```sh
python3 -m venv .venv
.venv/bin/python -m pip install 'pytest>=8' -e .
.venv/bin/grocery --help
.venv/bin/python -m pytest -q
```

`--json` is also accepted after a command. Combined search and verify return per-store results or errors; they preserve successful results and exit nonzero if any store failed. Store adapters can be implemented independently as `grocery.adapters.metro` and `grocery.adapters.duff`; each registers itself through the shared registry. Cart lists use `CartLine(product, quantity)`.

The CLI has no checkout or payment command, does not load credentials, and does not access or control a browser session. Cart operations reach only a registered adapter. An `add_to_cart` handoff mapping is passed through as-is; `None` is reserved for an adapter that completed the cart mutation. This shared slice has no merchant code and never reports a missing adapter as successful.

## Verification status

`verification/results.json` is an intentionally UNKNOWN T1 foundation, not a reconciled merchant report. The parent-provided L5 sample observed 11 bounded Chez Duff UCP catalog searches returning HTTP 200 with three products each; that is live search evidence only and does not mean a Chez Duff adapter or T3 is complete. See [`PROGRESS.md`](PROGRESS.md) for the exact conservative evidence and limitations. No T1 code path made a merchant request.

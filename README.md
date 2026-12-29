# Lightboard

Lightboard records work an assistant does around a Constellation commission. A host registers an operation, Chiron binds the permission, and a local SQLite journal records what actually ran. A returned result stays open until a reader claims the same value and its callback returns. You can open the resulting graph in Atlas.

Try the demo. It runs a digest, passes the result to a length reader, then attempts to use a shell. The journal shows one consumed action and one held request. No shell starts.

## Run locally

Use Python 3.11 or newer. The graph and journal work independently. Live operations use the actual Chiron decision code from a trusted [Constellation](https://github.com/andyfunke/constellation) checkout. The CLI verifies the three execution files and Chiron checks its register. The command examples assume sibling checkouts and a private working folder.

```sh
git clone https://github.com/andyfunke/constellation.git
git clone https://github.com/andyfunke/lightboard.git
python -m pip install ./lightboard
python -m lightboard --rail ./constellation --db board.sqlite demo
python -m lightboard --db board.sqlite show
python -m lightboard --db board.sqlite atlas board-export
```

For a reproducible baseline use Constellation commit `ddbadea1fd7fb39a9bbb8c09cce4c3b52c56e8e8`. Compatible later revisions can add the optional Horus binding. Uninstall with `python -m pip uninstall andyfunke-lightboard`. Keep or erase your SQLite file separately. No daemon or network service is installed.

## Read the graph

Select both files in the new export directory in the Atlas handshake reader. The legend identifies a Lightboard projection. Each exchange retains an occurrence ID, status and parent. Export checks remain conservative because a projection cannot attest to native Constellation qualification. The SQLite record is the source of truth.

```python
from lightboard import Ledger, project, view, trace, encode, decode

board = Ledger("board.sqlite")
graph = project(board.events())
print(view(graph, "consumption"))
print(trace(graph, graph["nodes"][0]["id"]))
assert decode(encode(graph)) == graph
board.close()
```

The Loom projection stores column dictionaries, binary indices and presence masks. A missing value stays distinct from false. The graph includes dependency edges and separate references for authority, action, evidence and consumption. `qualify` measures local recorded completion only. Unmeasured games and transfer remain unknown. Use `lightboard.graph.match_scope` locally with a shared private comparison key, the original per-ID inputs and an agreed premise before comparing independent boards. Never publish those inputs or the key. An equal operation and payload says nothing about the equivalence of two arbitrary implementations.

## Permission boundary

The command line and stdio MCP server expose digest and length. A trusted application can register its own callbacks. Bind a capability requirement from the actual commission outside the proposed action. The same plan filename can conceal a different capability. See [the regression](tests/test_boundary.py) and [host guide](USAGE.md).

The controlled API can deny a request before invoking a handler. It cannot stop an independently available terminal or inspect the internals of trusted callbacks. It cannot infer the semantics of arbitrary prose. An absent board is unobserved. External coverage is unknown. A granted read never implies a grant to write. A pending attempt needs independent reconciliation before retry.

Keep the database private. It contains scoped references and their local key. Treat exported topology and activity counts as sensitive. Never pass secrets on a command line. Host callbacks, counsel, MCP traffic and command outputs may receive real operands. Only use trusted recipients.

## Reproduce

Set `CONSTELLATION_ROOT` to the trusted checkout. In this repository run `python -m unittest discover -s tests`. For an independent reader check run `node tests/atlas-check.cjs /path/to/atlas/src/js /path/to/board-export` with Node 22. The reader test needs the actual Atlas source.

[Construction requirements and adverse cases](SPECIFICATION.md) describe the full horizon. A passing test or a successful export alone cannot establish unrestricted client enforcement, automated semantic equivalence or general optimization.

## Host observations and recovery

Use `lightboard.monitor.Monitor(ledger, revision)` for trusted local sensors.
The Constellation adapter handles Codex hook input. Supply individual App
Server notifications or OTLP JSON log exports to `ingest`. Pass independently
observed effects to `observe("effect", session, call, stage, data)`. A matching
session and call ID groups reports. Different identifiers remain unmatched.
An observation cannot prove authority, successful execution or recipient use.

`audit()` reports pre/post pairs, pending calls, holds, anomalies and observations
without a matching pre-call. External coverage remains unknown. Protect the
database and sensor input channel. Values are locally keyed, and the database
also contains the key. Never expose the recovery interface as an untrusted RPC.

A trusted reader may use `rescue` to deliver the independently recovered result
of an interrupted attempt once. Supply the original ticketed payload, an
observed result carrying the same commitments, independent evidence and the
reader. The host must verify the evidence and recipient before calling.
No operation is re-executed. Interrupted readers require separate effect
reconciliation. The original frozen qualification covers only its original files.

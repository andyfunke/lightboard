# Lightboard

Use a trusted checkout of Constellation at `ddbadea1fd7fb39a9bbb8c09cce4c3b52c56e8e8`. Set `CONSTELLATION_ROOT` to its root or use `--rail ROOT`. The CLI checks the Chiron and governor source bytes before loading them. A rail checkout is required for live operations. Show and Atlas export read local data offline.

With the installed package, run these commands in a private working directory.

```sh
lightboard --rail ROOT --db demo.sqlite demo
lightboard --db demo.sqlite show
lightboard --db demo.sqlite atlas new-atlas-folder
lightboard --rail ROOT --db demo.sqlite run digest abc
lightboard --rail ROOT --db demo.sqlite mcp
```

For a source assembly, from the directory containing the three card folders, set `PYTHONPATH=Ledger:Graph:Host` on POSIX or `$env:PYTHONPATH="Ledger;Graph;Host"` in PowerShell. Use `python -B Host/host.py` instead of `lightboard`. For a flat assembly use `python -B host.py`. Choose a distinct `--revision` when the undertaking changes.

The demo produces a digest, measures the length of the actual return through a reader and holds an unsupported shell request. Open the exported legend and exchanges together in Atlas. The projected exchanges represent submissions from the host to the ledger. They carry separate actor and reader references and confer no native receipt authority.

MCP uses one JSON-RPC object per line on standard input and output. After initialization, the exposed tools are digest and length with one text payload. There is no command evaluator, grant setter or adapter installer. Avoid sensitive command-line operands. The local journal minimizes payloads to scoped references, but command histories, client transcripts, returned results and the database itself require separate protection.

## Trusted host integration

Only the controlling application may construct the host, install callbacks and bind capability requirements. Use immutable, audited callbacks over JSON data. Keep any executable bytes and external dependencies fixed in the trusted application. A script fingerprint alone cannot enforce what an unrestricted Python callback does.

```python
app = Host(ledger, chiron, "r1", {"size": True}, required="count")
app.register("size", lambda data: len(data), "count")
reply = app.run("size", "abc", ticket="native-ticket", phase="execute")
if reply["state"] == "returned":
    ledger.consume(reply["id"], reply["result"], "reader", lambda n: n == 3)
```

The native ticket is separate from an optional parent ledger occurrence. A host-owned required capability may also be a mapping keyed by operation. A call-level requirement can narrow permission. A grant of `"counsel"` requires a host-provided Ada counsel callback. The live request includes operands, so only attach a trusted local recipient. A held request performs no work. After a changed grant or premise create a fresh occurrence linked by parent. Review `ledger.pending()` and reconcile observed effects before a retry. Do not infer consumption from a return.

Enforcement covers only requests entering this host. Unrestricted programs, arbitrary Python, external clients and unobserved physical effects remain outside its control. The journal does not change native rail receipts, grant independent examination or assert global coverage.

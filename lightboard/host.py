"""Host-owned admission boundary for bounded Lightboard operations."""
import argparse
from copy import deepcopy
import hashlib
from importlib import import_module
import json
import marshal
import os
from pathlib import Path
import sys


def _digest(value):
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def _identity(callback):
    code = getattr(callback, "__code__", None)
    if code is None:
        raise ValueError("register a Python function")
    return hashlib.sha256(marshal.dumps(code)).hexdigest()


def _length(text):
    return len(text)


_PUBLIC = {"digest": _digest, "length": _length}


class Host:
    """Only trusted application code constructs this object or installs adapters."""
    def __init__(self, ledger, chiron, revision, grants, counsel=None, *, required=None):
        self.ledger, self._rail, self.revision = ledger, chiron, revision
        self._grants, self._required = dict(grants), deepcopy(required)
        self._counsel = counsel
        self._installed = {}
        for name, callback in _PUBLIC.items():
            self.register(name, callback, name)

    def register(self, name, callback, capability, *, script=None):
        if not name or name in self._installed or not isinstance(capability, str) or not capability:
            raise ValueError("invalid or repeated registration")
        source = hashlib.sha256(script).hexdigest() if script is not None else None
        self._installed[name] = (callback, capability, _identity(callback), source)

    def run(self, operation, payload, *, required=None, ticket=None, parent=None,
            phase="execute", actor="host", purpose="tool", context=None):
        rail = self._rail
        revision = self.revision
        value = deepcopy(payload)
        key = self.ledger.begin(operation, revision, parent=parent, payload=value,
                                ticket=ticket, phase=phase, actor=actor, purpose=purpose)
        registration = self._installed.get(operation)
        grant = self._grants.get(operation)
        policy = self._required
        if isinstance(policy, dict):
            policy = policy.get(operation, False)
        binding = None
        started = False

        def finish(state, **detail):
            self.ledger.mark(key, state, **detail)
            return dict(id=key, state=state, binding=binding, **detail)

        if not registration or (grant is not True and grant != "counsel"):
            return finish("held", reason="missing registration or grant")
        callback, capability, code, script = registration
        if ((policy is not None and policy != capability)
                or (required is not None and required != capability)):
            return finish("held", reason="capability mismatch")
        if operation in _PUBLIC and not isinstance(value, str):
            return finish("held", reason="expected text")
        try:
            material = dict(occurrence=key, capability=capability, payload=value, grant=grant,
                            code=code, script=script, actor=actor, purpose=purpose,
                            context=deepcopy(context), cwd=os.getcwd(), ticket=ticket, parent=parent)
            expected = rail.fingerprint(material)
            packet = rail.admit("lightboard", revision, operation, {operation: deepcopy(material)},
                                phase=phase, evidence=dict(occurrence=key, grant=grant, required=capability),
                                parent=ticket if ticket is not None else parent,
                                rule="host grant " + capability if grant is True else None,
                                counsel=self._counsel if grant == "counsel" else None)
            binding = packet["decision"]["binding"]

            def record(admission):
                decision = admission["decision"]
                if decision["status"] == "authorized":
                    self.ledger.mark(key, "authorized", binding=binding, capability=capability,
                                     evidence=decision)

            def perform(option, operand):
                nonlocal started
                if (started or operand or self.revision != revision or _identity(callback) != code
                        or os.getcwd() != material["cwd"] or rail.fingerprint(option) != expected
                        or self._grants.get(operation) != grant):
                    raise ValueError("changed or repeated action")
                self.ledger.mark(key, "attempted")
                started = True
                return callback(deepcopy(option["payload"]))

            result = rail.realize(packet, {operation: perform}, record)
        except rail.Withheld as exc:
            if started:
                return finish("failed", reason="handler withheld")
            self.ledger.mark(key, "held", binding=binding, evidence=exc.decision)
            return dict(id=key, state="held", binding=binding, reason="admission withheld")
        except Exception as exc:
            return finish("failed", reason=type(exc).__name__)
        if not started:
            return finish("held", reason="no execution observed")
        return finish("returned", result=result)

    def replay(self):
        return self.ledger.events()

    def export(self, graph):
        module = import_module((__package__ + "." if __package__ else "") + "graph")
        expected = module.project(self.replay())
        if self._rail.fingerprint(graph) != self._rail.fingerprint(expected):
            raise ValueError("different ledger snapshot")
        return deepcopy(graph)

    def rpc(self, request):
        """Line-oriented MCP. There is no registration or grant method."""
        if not isinstance(request, dict):
            request = {}
        base = dict(jsonrpc="2.0", id=request.get("id"))
        method = request.get("method")
        params = request.get("params", {})

        def error(code, message):
            return dict(base, error=dict(code=code, message=message))

        if request.get("jsonrpc") != "2.0" or not isinstance(method, str):
            return error(-32600, "Invalid request")
        if "id" not in request:
            return None
        if not isinstance(params, dict):
            return error(-32602, "Expected object")
        if method == "initialize":
            version = params.get("protocolVersion")
            if version not in ("2024-11-05", "2025-03-26", "2025-06-18", "2025-11-25"):
                version = "2025-06-18"
            result = dict(protocolVersion=version, capabilities=dict(tools={}),
                          serverInfo=dict(name="lightboard", version="1.0"))
        elif method == "ping":
            result = {}
        elif method == "tools/list":
            schema = dict(type="object", properties={"payload": {"type": "string"}},
                          required=["payload"], additionalProperties=False)
            result = dict(tools=[dict(name=n, inputSchema=schema) for n in _PUBLIC
                                 if self._grants.get(n) in (True, "counsel")])
        elif method == "tools/call":
            name, args = params.get("name"), params.get("arguments")
            if not isinstance(name, str) or not name or not isinstance(args, dict) or set(args) != {"payload"}:
                return error(-32602, "Expected name and payload")
            if name not in _PUBLIC:
                key = self.ledger.begin(name, self.revision, actor="client")
                self.ledger.mark(key, "held", reason="not a public adapter")
                outcome = dict(id=key, state="held")
            else:
                outcome = self.run(name, args["payload"], actor="client")
            result = dict(content=[dict(type="text", text=json.dumps(outcome))],
                          isError=outcome["state"] != "returned")
        else:
            return error(-32601, "Method not found")
        return dict(base, result=result)


def _chiron(root):
    if not root:
        raise SystemExit("Set CONSTELLATION_ROOT or --rail to a trusted Constellation checkout")
    path = Path(root).resolve() / "skills" / "chiron-constellation" / "scripts"
    pins = {
        "chiron.py": "40e3015a58704dd30d1bcb9000ab558576479b49e7b51a545e141c32b264e704",
        "governor.py": "e3ec9058e7de5ef09c0c4cc7456c20b7feca36e293d820b27158217289211141",
        "governer.pin": "30024e160fa512eb1e1daccc6ce9769bb10a47628c9cea3a51bb3c96e49803b2",
    }
    for filename, digest in pins.items():
        if hashlib.sha256((path / filename).read_bytes()).hexdigest() != digest:
            raise SystemExit("Unexpected rail revision")
    sys.path.insert(0, str(path))
    try:
        for name in ("governor", "chiron"):
            module = import_module(name)
            if not module.__file__ or Path(module.__file__).resolve() != path / (name + ".py"):
                raise SystemExit("Conflicting rail module")
        return import_module("chiron")
    finally:
        sys.path.pop(0)


def main():
    parser = argparse.ArgumentParser(prog="lightboard")
    parser.add_argument("--db", default="lightboard.sqlite")
    parser.add_argument("--rail", default=os.environ.get("CONSTELLATION_ROOT"))
    parser.add_argument("--revision", default="r1")
    sub = parser.add_subparsers(dest="action", required=True)
    for action in ("demo", "show", "mcp"):
        sub.add_parser(action)
    sub.add_parser("atlas").add_argument("directory")
    command = sub.add_parser("run")
    command.add_argument("operation")
    command.add_argument("payload")
    args = parser.parse_args()
    prefix = (__package__ + ".") if __package__ else ""
    graph = import_module(prefix + "graph")
    board = import_module(prefix + "ledger").Ledger(args.db)
    try:
        if args.action == "show":
            print(json.dumps(dict(events=board.events(), coverage=board.coverage())))
            return
        if args.action == "atlas":
            bundle = graph.atlas(graph.project(board.events()))
            directory = Path(args.directory)
            directory.mkdir()
            for filename, text in bundle.items():
                with (directory / filename).open("x", encoding="utf8", newline="") as out:
                    out.write(text)
            return
        app = Host(board, _chiron(args.rail), args.revision, {"digest": True, "length": True})
        if args.action == "mcp":
            for line in sys.stdin:
                try:
                    response = app.rpc(json.loads(line))
                except ValueError:
                    response = dict(jsonrpc="2.0", id=None, error=dict(code=-32700, message="Invalid JSON"))
                if response is not None:
                    print(json.dumps(response), flush=True)
        elif args.action == "demo":
            returned = app.run("digest", "abc")
            if returned["state"] == "returned":
                board.consume(returned["id"], returned["result"], "reader", len)
            app.run("shell", "denied")
            print(json.dumps(app.export(graph.project(board.events()))))
        else:
            print(json.dumps(app.run(args.operation, args.payload)))
    finally:
        board.close()


if __name__ == "__main__":
    main()

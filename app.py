"""Run the service, inspect or invoke its commands, and replay the seeded demonstration."""
import argparse
from importlib import import_module
import json
import logging
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

from runtime import auth, dispatch, gateway, services, storage, web
from runtime.errors import BusinessError


def parser():
    root = argparse.ArgumentParser(description=__doc__)
    root.add_argument("--database", help="Override the SQLite file for this invocation")
    commands = root.add_subparsers(dest="action", required=True)
    commands.add_parser("seed", help="Install demo records without resetting existing state")
    commands.add_parser("demo", help="Replay the business example in a temporary database")
    commands.add_parser("key-demo", help="Replay the 64-clause console-key leader journey")
    commands.add_parser("api", help="Serve the authenticated HTTP API")
    commands.add_parser("gateway", help="Forward HTTP traffic to the API container")
    call = commands.add_parser("call", help="Invoke a business command on the local database")
    call.add_argument("command")
    call.add_argument("--body", default="{}")
    call.add_argument("--role", choices=auth.ROLES, default="viewer")
    call.add_argument("--request-key")
    ls = commands.add_parser("commands", help="List operations for a role")
    ls.add_argument("--role", choices=auth.ROLES, default="viewer")
    for name, help_text in (("monitor", "Run a background operation"), ("health", "Check a background process")):
        runner = commands.add_parser(name, help=help_text)
        runner.add_argument("service", choices=services.JOBS)
    return root


def seed(path):
    module = import_module("domain.seed")
    with storage.transaction(path) as conn:
        result = module.seed(conn)
    return {"status": "seeded", "result": result}


def demo():
    module = import_module("domain.seed")
    with TemporaryDirectory(prefix="service-replay-") as directory:
        path = Path(directory) / "scenario.sqlite3"
        seed(path)
        with storage.transaction(path) as conn:
            return module.demo(conn)


def key_demo():
    """Replay the leader console-key journey with the 64-clause timing check."""
    import time
    from domain import key_scene
    from runtime.dispatch import invoke

    with TemporaryDirectory(prefix="key-journey-") as directory:
        path = Path(directory) / "key.sqlite3"
        with storage.transaction(path) as conn:
            scene = key_scene.build_scene(conn)

        def ask(query, role="operator"):
            return invoke(
                "follow-rehearsal-question",
                {"code": key_scene.QUESTION_CODE, "at": key_scene.AT_MINUTE, "follow": query},
                role, path,
            )

        first = ask(key_scene.POLITE_QUERY)
        retry = ask(key_scene.POLITE_QUERY)
        timings = []
        for _ in range(40):
            started = time.perf_counter()
            burst = ask(key_scene.POLITE_QUERY)
            timings.append((time.perf_counter() - started) * 1000.0)
        fast = sum(1 for elapsed in timings if elapsed < 1.0)

        card_code = first["card"]["code"]
        gate_revision = first["citation"]["clause_revision"]
        invoke("withdraw-clause",
               {"code": key_scene.GATE_CLAUSE, "if_revision": gate_revision}, "admin", path)
        after = ask(key_scene.POLITE_QUERY)
        old_review = invoke("revalidate-quote-card",
                            {"code": card_code, "at": key_scene.AT_MINUTE,
                             "follow": key_scene.POLITE_QUERY}, "operator", path)
        new_review = invoke("revalidate-quote-card",
                            {"code": after["card"]["code"], "at": key_scene.AT_MINUTE,
                             "follow": key_scene.POLITE_QUERY}, "operator", path)
        return {
            "scene": {"room": scene["room"], "clauses": scene["clause_count"],
                      "gate": scene["gate"], "steward": scene["steward"]},
            "first": {"status": first["status"], "clause": first["citation"]["code"],
                      "page": first["citation"]["page"], "card": card_code},
            "retry_card_matches": retry["card"]["code"] == card_code,
            "burst": {"calls": 40, "under_1ms": fast,
                      "min_ms": round(min(timings), 4), "median_ms": round(sorted(timings)[20], 4),
                      "max_ms": round(max(timings), 4), "last_clause": burst["citation"]["code"]},
            "after_withdrawal": {"clause": after["citation"]["code"], "page": after["citation"]["page"],
                                 "card": after["card"]["code"]},
            "original_card_review": old_review,
            "replacement_card_review": new_review,
        }


def main(argv=None):
    args = parser().parse_args(argv)
    logging.basicConfig(level=logging.INFO)
    try:
        if args.action == "call":
            outcome = dispatch.invoke(args.command, json.loads(args.body), args.role, args.database, args.request_key)
        elif args.action == "commands":
            outcome = {"commands": dispatch.list_for(args.role)}
        elif args.action == "seed":
            outcome = seed(args.database)
        elif args.action == "demo":
            outcome = demo()
        elif args.action == "key-demo":
            outcome = key_demo()
        elif args.action == "health":
            return 0 if services.healthy(args.service) else 1
        elif args.action == "monitor":
            services.monitor(args.service)
            return 0
        elif args.action == "api":
            seed(args.database)
            web.serve()
            return 0
        else:
            gateway.serve()
            return 0
        print(dispatch.canonical(outcome))
        return 0
    except (BusinessError, ValueError) as error:
        result = error.payload() if isinstance(error, BusinessError) else {"error": "invalid_input", "detail": str(error)}
        print(dispatch.canonical(result), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())

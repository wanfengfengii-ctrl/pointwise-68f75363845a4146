import argparse
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Barrier

from tests.support import Desk, admission_body, departure_body, session_body

NORMAL = "/departures"
GRANT = "/turnbacks"
RETURN = "/turnback-departures"


def equal(actual, expected):
    if actual != expected:
        raise AssertionError(f"expected {expected!r}, got {actual!r}")


def expect(desk, status, method, path, body=None):
    actual, reply = desk.call(method, path, body)
    if actual != status:
        raise AssertionError(f"{method} {path}: expected {status}, got {actual}: {reply!r}")
    return reply


def open_show(desk, sid):
    expect(desk, 200, "POST", "/sessions", session_body(sid))
    return f"/sessions/{sid}"


def admit(desk, sid, request_id, visitor):
    return expect(desk, 200, "POST", "/admissions", admission_body(request_id, visitor, session_id=sid))


def fixture(desk):
    base = open_show(desk, "fixture")
    first = admit(desk, "fixture", "a", "甲")
    second = admit(desk, "fixture", "b", "丙")
    one = departure_body(first, "d1", session_id="fixture")
    two = departure_body(second, "d2", session_id="fixture")
    with desk.hold_post(NORMAL, two) as release:
        with desk.unavailable("entry"):
            sent = desk.lose_reply(NORMAL, one)
            equal(expect(desk, 200, "POST", NORMAL, one), sent)
        equal(expect(desk, 200, "GET", base + "/pending")["pending"], ["fixture:2"])
        status, reply = release()
        equal(status, 200)
        equal(reply["departure"]["exit_sequence"], 2)
    with desk.unavailable("exit"):
        expect(desk, 202, "GET", base + "/pending")
    summary = expect(desk, 200, "POST", base + "/close")
    desk.restart()
    equal(expect(desk, 200, "GET", base + "/summary"), summary)
    return {"fixture": "reply loss, paused request, isolated stores and restart", "closed_tickets": [
        row["ticket_id"] for row in summary["lines"]
    ]}


def west_first(desk):
    base = open_show(desk, "W")
    first = admit(desk, "W", "a", "甲")
    leave = departure_body(first, "leave", session_id="W")
    request = {"session_id": "W", "request_id": "return", "proof": first["proof"]}
    original = desk.lose_reply(NORMAL, leave)
    expect(desk, 409, "POST", GRANT, request)
    desk.restart()
    equal(expect(desk, 200, "POST", NORMAL, leave), original)
    summary = expect(desk, 200, "POST", base + "/close")
    equal(summary["passage_count"], 1)
    equal(summary["lines"][0]["departure"], original)
    return {"west_first": original}


def east_first(desk):
    base = open_show(desk, "S")
    first = admit(desk, "S", "a", "甲")
    west_late = departure_body(first, "leave")
    request = {"session_id": "S", "request_id": "return", "proof": first["proof"]}
    with desk.hold_post(NORMAL, west_late) as release:
        with desk.unavailable("exit"):
            expect(desk, 503, "POST", GRANT, request)
        lost = desk.lose_reply(GRANT, request)
        equal(release()[0], 409)
    desk.restart()
    expect(desk, 409, "POST", NORMAL, west_late)
    grant = expect(desk, 200, "POST", GRANT, request)
    equal(grant, lost)
    equal((grant["request_id"], grant["ticket_id"]), ("return", "S:1"))

    second = admit(desk, "S", "b", "丙")
    expect(desk, 409, "POST", GRANT, {**request, "proof": second["proof"]})
    expect(desk, 409, "POST", GRANT, {**request, "request_id": "another"})
    west_body = departure_body(second, "return")
    with desk.unavailable("entry"):
        west = expect(desk, 200, "POST", NORMAL, west_body)
    equal(expect(desk, 200, "GET", base + "/pending")["pending"], ["S:1"])
    blocked = expect(desk, 409, "POST", base + "/close")
    equal(blocked["pending"], ["S:1"])
    expect(desk, 404, "GET", base + "/summary")
    east_body = {"session_id": "S", "gate": "east", "request_id": "return", "permit": grant["permit"]}
    expect(desk, 409, "POST", RETURN, {**east_body, "gate": "west"})
    expect(desk, 409, "POST", RETURN, {**east_body, "session_id": "W"})
    expect(desk, 409, "POST", RETURN, {**east_body, "permit": first["proof"]})
    with desk.unavailable("exit"):
        east = desk.lose_reply(RETURN, east_body)
        equal(expect(desk, 200, "POST", RETURN, east_body), east)
    expect(desk, 409, "POST", RETURN, {**east_body, "request_id": "another"})
    expect(desk, 409, "POST", RETURN, {**east_body, "gate": "west"})
    ready = expect(desk, 200, "GET", base + "/pending")
    equal(ready, {"session_id": "S", "status": "ready", "pending": [], "paired": [
        {"ticket_id": "S:1", "entry_sequence": 1, "exit_sequence": 1},
        {"ticket_id": "S:2", "entry_sequence": 2, "exit_sequence": 1},
    ]})
    summary = expect(desk, 200, "POST", base + "/close")
    equal(summary["passage_count"], 2)
    lines = summary["lines"]
    equal([(row["ticket_id"], row["exit"]) for row in lines], [("S:1", "east"), ("S:2", "west")])
    equal([row["admission"] for row in lines], [first, second])
    equal([row["departure"] for row in lines], [east, west])
    equal(east, {"request_id": "return", "departure": {
        "session_id": "S", "ticket_id": "S:1", "exit": "east", "exit_sequence": 1,
    }})
    desk.restart()
    equal(expect(desk, 200, "GET", base + "/summary"), summary)
    equal(expect(desk, 200, "POST", base + "/close"), summary)
    equal(expect(desk, 200, "POST", GRANT, request), grant)
    equal(expect(desk, 200, "POST", RETURN, east_body), east)
    return {"permit_only_pending": blocked["pending"], "offline_departure": east, "closed_lines": [
        {k: row[k] for k in ("ticket_id", "exit", "entry_sequence", "exit_sequence")} for row in lines
    ]}


def contested(desk):
    open_show(desk, "race")
    first = admit(desk, "race", "a", "甲")
    west = departure_body(first, "leave", session_id="race")
    grant = {"session_id": "race", "request_id": "return", "proof": first["proof"]}
    barrier = Barrier(2)

    def together(release):
        barrier.wait(timeout=5)
        return release()

    with desk.hold_post(NORMAL, west) as leave, desk.hold_post(GRANT, grant) as turn:
        with ThreadPoolExecutor(max_workers=2) as pool:
            outcomes = [pool.submit(together, release) for release in (leave, turn)]
            statuses = [outcome.result()[0] for outcome in outcomes]
    for index, (path, body) in enumerate(((NORMAL, west), (GRANT, grant))):
        if statuses[index] == 503:
            statuses[index] = desk.call("POST", path, body)[0]
    equal(sorted(statuses), [200, 409])
    return {"contested_http": dict(zip((NORMAL, GRANT), statuses))}


def main():
    parser = argparse.ArgumentParser(description="Run the corridor desk turnback drill")
    parser.add_argument("mode", choices=("fixture", "verify", "demo"))
    mode = parser.parse_args().mode
    with TemporaryDirectory() as directory, Desk(Path(directory)) as desk:
        if mode == "fixture":
            result = fixture(desk)
        elif mode == "verify":
            result = {**west_first(desk), **east_first(desk), **contested(desk)}
        else:
            open_show(desk, "W")
            result = east_first(desk)
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()

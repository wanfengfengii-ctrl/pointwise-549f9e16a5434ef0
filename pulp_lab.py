import argparse
import json
import sqlite3
from contextlib import contextmanager
from http.client import RemoteDisconnected
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event, Lock
from unittest.mock import patch

import release.http as release_http
from paper.device import LandingReplyLost
from tests.support import Room


class WriteGate:
    def __init__(self, owner, phase, *, hold=False, disconnect=False, when=None):
        if phase not in ("before", "after"):
            raise ValueError("unknown write phase")
        self.owner = owner
        self.phase = phase
        self.disconnect = disconnect
        self.when = when
        self.reached = Event()
        self.resume = Event()
        self.lock = Lock()
        if not hold:
            self.resume.set()

    def observe(self, owner, phase):
        if (owner, phase) != (self.owner, self.phase) or self.reached.is_set():
            return
        if self.when is not None and not self.when():
            return
        with self.lock:
            if self.reached.is_set():
                return
            self.reached.set()
        if not self.resume.wait(4):
            raise RuntimeError("write gate was not released")
        if self.disconnect:
            raise LandingReplyLost(f"{owner}:{phase}")


class LabRoom(Room):
    def __init__(self, directory):
        super().__init__(directory)
        self.gate = None
        self.binding_unavailable = Event()

    def start(self):
        initialize = release_http.initialize_workspace

        def instrument(directory):
            workspace = initialize(directory)
            open_original = workspace.open

            @contextmanager
            def open_observed(owner, *, write=False):
                if owner == "binding" and self.binding_unavailable.is_set():
                    raise sqlite3.OperationalError("database is locked")
                gate = self.gate if write else None
                if gate is not None:
                    gate.observe(owner, "before")
                with open_original(owner, write=write) as connection:
                    yield connection
                if gate is not None:
                    gate.observe(owner, "after")

            workspace.open = open_observed
            return workspace

        with patch.object(release_http, "initialize_workspace", instrument):
            super().start()


def seed_twins(room, job_id="J", *, pulpable=None):
    payload = {"job_id": job_id, "revision_id": "reading-room", "pages": ["甲"]}
    if pulpable is not None:
        payload["pulpable"] = pulpable
    status, job = room.request("/publish", payload=payload)
    if status != 201:
        raise AssertionError((status, job))
    twins = {}
    for label in ("S", "T"):
        before = room.sheets()
        status, origin = room.print_page(1, f"{job_id}-{label}", job_id=job_id)
        if status != 200 or origin["status"] != "landed":
            raise AssertionError((status, origin))
        sheet = room.only_new_sheet(before)
        twins[label] = (sheet, {
            "sheet_id": sheet["sheet_id"],
            "request_id": origin["request_id"],
            "action_id": origin["action_id"],
            "landing_id": origin["landing_id"],
        })
    first, spare = (twins[label][0] for label in ("S", "T"))
    if first["sheet_id"] == spare["sheet_id"] or first["body"] != spare["body"]:
        raise AssertionError((first, spare))
    return twins


def demo():
    with TemporaryDirectory() as directory:
        room = LabRoom(Path(directory))
        room.start()
        try:
            twins = seed_twins(room)
            first, origin = twins["S"]
            spare, _ = twins["T"]
            gate = WriteGate("binding", "after", disconnect=True)
            room.gate = gate
            try:
                room.collect(first, "J")
            except RemoteDisconnected:
                if not gate.reached.is_set():
                    raise AssertionError("no committed binding write observed")
            else:
                raise AssertionError("expected a dropped reply")
            room.gate = None
            room.reopen()
            status, receipt = room.collect(first, "J")
            if status != 200 or receipt.get("source") != origin:
                raise AssertionError((status, receipt))
            if room.collect(first, "J") != (200, receipt):
                raise AssertionError("receipt replay changed")
            status, rejected = room.collect(spare, "J")
            if (status, rejected.get("reason")) != (409, "position_occupied"):
                raise AssertionError((status, rejected))
            status, book = room.issue("J")
            if (status != 200 or len(book["pages"]) != 1
                    or book["pages"][0]["source"] != origin
                    or book["pages"][0]["receipt_id"] != receipt["receipt_id"]):
                raise AssertionError((status, book))
            if room.request("/read", book_no=book["book_no"]) != (200, book):
                raise AssertionError("book lookup changed")
            print(json.dumps({
                "first_sheet": first["sheet_id"],
                "spare_sheet": spare["sheet_id"],
                "spare_decision": rejected,
                "book": book,
            }, ensure_ascii=False))
        finally:
            room.stop()


def main():
    parser = argparse.ArgumentParser(description="青禾读本印房现场夹具")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("demo")
    serve = commands.add_parser("serve")
    serve.add_argument("host", choices=("127.0.0.1",))
    serve.add_argument("port", type=int)
    serve.add_argument("--workdir", default="work")
    args = parser.parse_args()
    if args.command == "demo":
        demo()
        return
    with release_http.make_server(args.workdir, args.port) as server:
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            return


if __name__ == "__main__":
    main()

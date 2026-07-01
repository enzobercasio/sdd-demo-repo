#!/usr/bin/env python3
"""
moto_server_ctl.py — shared hermetic-mock lifecycle helper for
s3_bucket_provisioning Molecule scenarios (AUTO-2026-0100).

This process-manages a single `moto[server]` ThreadedMotoServer instance so
that Molecule's prepare/converge/verify/cleanup playbooks can all talk to the
SAME in-memory S3 backend across separate `ansible-playbook` invocations
(moto's server mode keeps state for the lifetime of the server process, not
per-request — that's why we need one long-lived process, not per-task
mocking).

Why moto[server] over library-level moto mocking (@mock_aws decorators):
Molecule invokes converge.yml/verify.yml as separate ansible-playbook
processes, so in-process Python decorators would not share state across
them. A real (if fake) HTTP endpoint that ansible's AWS modules can point
`endpoint_url` at is the only way to keep one hermetic bucket-state across
prepare -> converge -> verify -> cleanup.

Usage:
  moto_server_ctl.py start <state_file>   # start server, write port to state_file
  moto_server_ctl.py stop  <state_file>   # stop server using pid/port in state_file

NOT a substitute for testing against real AWS — see molecule.yml and the
role README for the specific fidelity scope this hermetic suite covers.
"""
import json
import os
import sys
import time
import signal


def start(state_file: str) -> None:
    # Fork BEFORE starting the server: the child becomes the long-lived
    # server holder (binding its own socket independently of the parent),
    # and the parent (this process, invoked synchronously by Ansible's
    # command: task) writes connection details and returns immediately.
    # Starting the server first and forking afterwards is wrong — the
    # listening socket/thread would live in the parent, which exits,
    # leaving the child with no working server and the parent's exit
    # tearing down the socket.
    read_fd, write_fd = os.pipe()

    pid = os.fork()
    if pid > 0:
        # Parent: wait for the child to report its bound host/port over the
        # pipe, record it to state_file, then return.
        os.close(write_fd)
        with os.fdopen(read_fd) as r:
            payload = r.readline().strip()
        host, port = payload.split(":")
        with open(state_file, "w") as f:
            json.dump({"pid": pid, "host": host, "port": int(port)}, f)
        return

    # Child: become the long-lived server holder.
    os.close(read_fd)
    os.setsid()

    from moto.server import ThreadedMotoServer

    server = ThreadedMotoServer(port=0, verbose=False)
    server.start()
    host, port = server.get_host_and_port()
    # moto binds "0.0.0.0"; report a connectable loopback address instead,
    # since some environments cannot reliably dial 0.0.0.0 as a destination.
    if host in ("0.0.0.0", "::"):
        host = "127.0.0.1"

    with os.fdopen(write_fd, "w") as w:
        w.write(f"{host}:{port}\n")
        w.flush()

    try:
        while True:
            time.sleep(3600)
    except KeyboardInterrupt:
        pass


def stop(state_file: str) -> None:
    if not os.path.exists(state_file):
        print(f"No state file at {state_file}; nothing to stop.")
        return
    with open(state_file) as f:
        state = json.load(f)
    pid = state.get("pid")
    if pid:
        try:
            os.killpg(os.getpgid(pid), signal.SIGTERM)
        except ProcessLookupError:
            pass
        except PermissionError:
            try:
                os.kill(pid, signal.SIGTERM)
            except ProcessLookupError:
                pass
    os.remove(state_file)


if __name__ == "__main__":
    if len(sys.argv) != 3 or sys.argv[1] not in ("start", "stop"):
        print(__doc__)
        sys.exit(2)
    action, state_file_arg = sys.argv[1], sys.argv[2]
    if action == "start":
        # start() blocks (via the pipe read) until the child confirms it is
        # actually bound and listening, so no fixed sleep is needed here.
        start(state_file_arg)
    else:
        stop(state_file_arg)

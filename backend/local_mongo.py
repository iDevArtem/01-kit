"""Owned loopback-only replica set for local development and tests."""

import socket
import subprocess
import time
from contextlib import contextmanager
from pathlib import Path

from pymongo import MongoClient
from pymongo.errors import ConnectionFailure, OperationFailure

HOST = "127.0.0.1"
REPLICA = "kit_local"


def free_port(port: int = 0) -> int:
    with socket.socket() as sock:
        # Closed connections can outlive `make migrate` in TIME_WAIT.
        # Never enable SO_REUSEPORT: an active listener must still block startup.
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        sock.bind((HOST, port))
        sock.listen()
        return sock.getsockname()[1]


def local_uri(port: int) -> str:
    return f"mongodb://{HOST}:{port}/?replicaSet={REPLICA}&directConnection=true"


@contextmanager
def replica(folder: Path, port: int):
    free_port(port)
    folder.mkdir(parents=True, mode=0o700, exist_ok=True)
    command = [
        "mongod",
        "--dbpath",
        str(folder.resolve()),
        "--bind_ip",
        HOST,
        "--port",
        str(port),
        "--replSet",
        REPLICA,
        "--nounixsocket",
        "--oplogSize",
        "64",
        "--logpath",
        str(folder / "mongo.log"),
        "--logappend",
    ]
    child = subprocess.Popen(command)
    try:
        with MongoClient(HOST, port, directConnection=True, serverSelectionTimeoutMS=500) as client:
            deadline = time.monotonic() + 30
            while time.monotonic() < deadline:
                if child.poll() is not None:
                    raise RuntimeError(f"MongoDB exited ({child.returncode}), see {folder}/mongo.log")
                try:
                    info = client.admin.command("serverStatus")
                    path = client.admin.command("getCmdLineOpts")["parsed"]["storage"]["dbPath"]
                    if info["pid"] != child.pid or Path(path).resolve() != folder.resolve():
                        raise RuntimeError("Unexpected MongoDB instance")
                    try:
                        config = client.admin.command("replSetGetConfig")["config"]
                    except OperationFailure as error:
                        if error.code != 94:
                            raise
                        client.admin.command(
                            "replSetInitiate",
                            {
                                "_id": REPLICA,
                                "members": [{"_id": 0, "host": f"{HOST}:{port}"}],
                            },
                        )
                    else:
                        if config["_id"] != REPLICA or [m["host"] for m in config["members"]] != [
                            f"{HOST}:{port}"
                        ]:
                            raise RuntimeError("Unexpected replica set configuration")
                        if client.admin.command("hello")["isWritablePrimary"]:
                            break
                except ConnectionFailure:
                    pass
                time.sleep(0.15)
            else:
                raise RuntimeError("Local MongoDB did not become ready")
        yield child
    finally:
        if child.poll() is None:
            child.terminate()
            child.wait(timeout=45)

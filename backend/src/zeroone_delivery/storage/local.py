import asyncio
import os
import re
from pathlib import Path
from tempfile import NamedTemporaryFile
from uuid import uuid4

from . import ObjectRef, checked_key

MOUNTINFO = Path("/proc/self/mountinfo")


def check_mount(root: Path, expected: str) -> None:
    """Linux container mounts, including bind mounts on the same device."""
    if not re.fullmatch(r"[a-f0-9]{32}", expected) or root.resolve() != root:
        raise OSError("Invalid volume identity or path")
    with MOUNTINFO.open() as mounts:
        for line in mounts:
            before, _, after = line.partition(" - ")
            if before.split()[4] == str(root):
                if after.split()[0] in {"tmpfs", "ramfs", "overlay"}:
                    raise OSError("Ephemeral volume")
                break
        else:
            raise OSError("Dedicated volume mount required")
    if not os.access(root, os.R_OK | os.W_OK | os.X_OK):
        raise OSError("Volume is not writable")


def check_volume(root: Path, expected: str) -> None:
    check_mount(root, expected)
    if read_marker(root / ".kit-volume") != expected:
        raise OSError("Wrong volume identity")


def initialize_volume(root: Path, expected: str) -> None:
    """Only for a brand new database under the API startup lock."""
    check_mount(root, expected)
    if not any(root.iterdir()):
        with (root / ".kit-volume").open("x") as marker:
            marker.write(expected + "\n")
    check_volume(root, expected)


def read_marker(marker: Path) -> str:
    if marker.is_symlink() or not marker.is_file():
        raise OSError("Missing storage volume identity")
    data = marker.read_bytes()
    if not re.fullmatch(rb"[a-f0-9]{32}\n?", data):
        raise OSError("Invalid storage volume identity")
    return data[:32].decode()


class LocalStorage:
    def __init__(self, root: Path, volume_id: str | None = None):
        self.root = root
        self.volume_id = volume_id
        self.marker = root / ".kit-volume"
        self.local_id = None
        self.check_identity()

    def provision(self):
        # Only migrate and isolated restore can create a development marker.
        # Mounted volumes always require the operator's pre-existing identity.
        if self.volume_id is None and not self.marker.exists():
            with self.marker.open("x") as out:
                out.write(uuid4().hex + "\n")

    @property
    def target(self):
        self.check_identity()
        if self.volume_id is None and self.local_id is None:
            self.local_id = read_marker(self.marker)
        return {"object_volume_id": self.volume_id or self.local_id}

    def check_identity(self):
        if self.volume_id is not None:
            check_volume(self.root, self.volume_id)
        elif self.local_id is not None and read_marker(self.marker) != self.local_id:
            raise OSError("Wrong storage volume identity")

    async def check(self) -> None:
        self.check_identity()
        if not self.root.is_dir() or not os.access(self.root, os.R_OK | os.W_OK | os.X_OK):
            raise OSError("Недоступен локальный каталог объектов")

    async def empty(self) -> bool:
        await self.check()
        return all(
            (self.volume_id or self.local_id) and entry == self.marker for entry in self.root.iterdir()
        )

    async def put(self, data: bytes, *, owner_id: str, mime: str) -> ObjectRef:
        ref = ObjectRef.describe(data, owner_id, mime)
        await self.put_version(ref, data)
        return ref

    async def put_version(self, ref: ObjectRef, data: bytes) -> None:
        ref.verify(data)

        def write() -> None:
            self.check_identity()
            # Имя версии становится видимым только после записи всех байтов.
            with NamedTemporaryFile(dir=self.root) as f:
                f.write(data)
                f.flush()
                os.link(f.name, self.root / ref.object_key)

        await asyncio.to_thread(write)

    async def get(self, ref: ObjectRef) -> bytes:
        def read() -> bytes:
            self.check_identity()
            fd = os.open(self.root / ref.object_key, os.O_RDONLY | os.O_NOFOLLOW)
            with os.fdopen(fd, "rb") as f:
                return ref.verify(f.read(ref.size + 1))

        return await asyncio.to_thread(read)

    async def delete(self, ref: ObjectRef) -> None:
        self.check_identity()
        try:
            await self.get(ref)
        except FileNotFoundError:
            return
        await self.discard(ref.object_key)

    async def discard(self, key: str) -> None:
        self.check_identity()
        await asyncio.to_thread((self.root / checked_key(key)).unlink, missing_ok=True)

    async def close(self) -> None:
        pass

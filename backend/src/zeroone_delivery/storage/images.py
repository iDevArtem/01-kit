"""Проверка и перекодирование превью или аватара в изолированном процессе."""

import asyncio
import struct
import sys
import warnings
from dataclasses import dataclass, field
from io import BytesIO

from PIL import Image, ImageOps

MAX_INPUT = 8 * 1024 * 1024
MAX_PIXELS = 20_000_000
MAX_PHOTO = 10_000_000
TIMEOUT = 10
_FORMATS = {"image/jpeg": "JPEG", "image/png": "PNG", "image/webp": "WEBP"}
_HEADER = struct.Struct(">II")


class InvalidImage(ValueError):
    pass


class ImageTooLarge(InvalidImage):
    pass


class UnsupportedImage(InvalidImage):
    pass


@dataclass(frozen=True, slots=True)
class Normalized:
    data: bytes = field(repr=False)
    mime: str
    width: int
    height: int


def _signature(data: bytes) -> str:
    if data.startswith(b"\xff\xd8\xff"):
        return "JPEG"
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "PNG"
    if data.startswith(b"RIFF") and data[8:12] == b"WEBP":
        return "WEBP"
    raise UnsupportedImage


def _dimensions(width: int, height: int) -> None:
    if width * height > MAX_PIXELS:
        raise ImageTooLarge
    if min(width, height) < 1 or width + height > 10_000 or max(width, height) > 20 * min(width, height):
        raise InvalidImage


class _Output(BytesIO):
    def write(self, data: bytes) -> int:
        if self.tell() + len(data) > MAX_PHOTO:
            raise ImageTooLarge
        return super().write(data)


def normalize(data: bytes, mime: str, avatar: bool = False) -> Normalized:
    if len(data) > MAX_INPUT:
        raise ImageTooLarge
    if _signature(data) != _FORMATS.get(mime):
        raise UnsupportedImage
    fmt = _FORMATS[mime]
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            with Image.open(BytesIO(data), formats=[fmt]) as probe:
                if (
                    probe.format != fmt
                    or getattr(probe, "n_frames", 1) != 1
                    or getattr(probe, "is_animated", False)
                ):
                    raise UnsupportedImage
                _dimensions(*probe.size)
                probe.verify()
            with Image.open(BytesIO(data), formats=[fmt]) as source:
                source.load()
                ImageOps.exif_transpose(source, in_place=True)
                alpha = source.has_transparency_data
                with source.convert("RGBA" if alpha else "RGB") as pixels, _Output() as out:
                    if avatar:
                        pixels = ImageOps.fit(pixels, (256, 256), Image.Resampling.LANCZOS)
                    else:
                        pixels.thumbnail((768, 768), Image.Resampling.LANCZOS)
                    pixels.info.clear()
                    if fmt == "PNG" or alpha:
                        pixels.save(out, format="PNG")
                    else:
                        pixels.save(out, format="JPEG", quality=90)
                    encoded = out.getvalue()
        with Image.open(BytesIO(encoded), formats=["JPEG", "PNG"]) as check:
            _dimensions(*check.size)
            result = Normalized(encoded, Image.MIME[check.format], check.width, check.height)
            check.verify()
        return result
    except (Image.DecompressionBombError, Image.DecompressionBombWarning, MemoryError):
        raise ImageTooLarge from None
    except InvalidImage:
        raise
    except (OSError, SyntaxError, ValueError, OverflowError, struct.error):
        raise InvalidImage from None


async def decode(data: bytes, mime: str, avatar: bool = False) -> Normalized:
    # Число одновременно занятых слотов ограничено до чтения тела запроса.
    if len(data) > MAX_INPUT:
        raise ImageTooLarge
    if mime not in _FORMATS:
        raise UnsupportedImage
    proc = await asyncio.create_subprocess_exec(
        sys.executable,
        "-I",
        __file__,
        mime,
        str(int(avatar)),
        env={},
        stdin=asyncio.subprocess.PIPE,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.DEVNULL,
    )
    try:
        async with asyncio.timeout(TIMEOUT):
            stdout, _ = await proc.communicate(data)
    finally:
        if proc.returncode is None:
            proc.kill()
            await proc.wait()
    if proc.returncode == 2:
        raise ImageTooLarge
    if proc.returncode == 3:
        raise UnsupportedImage
    if proc.returncode == 4:
        raise InvalidImage
    if proc.returncode or len(stdout) <= _HEADER.size:
        raise OSError("Не удалось запустить декодирование")
    width, height = _HEADER.unpack_from(stdout)
    encoded = stdout[_HEADER.size :]
    return Normalized(
        encoded, "image/png" if _signature(encoded) == "PNG" else "image/jpeg", width, height
    )


if __name__ == "__main__":
    if sys.platform == "linux":
        import resource

        budget = 512 * 1024 * 1024
        resource.setrlimit(resource.RLIMIT_AS, (budget, budget))
    try:
        image = normalize(sys.stdin.buffer.read(MAX_INPUT + 1), sys.argv[1], sys.argv[2] == "1")
    except ImageTooLarge:
        sys.exit(2)
    except UnsupportedImage:
        sys.exit(3)
    except InvalidImage:
        sys.exit(4)
    sys.stdout.buffer.write(_HEADER.pack(image.width, image.height))
    sys.stdout.buffer.write(image.data)

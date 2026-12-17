"""Lossless PNG read/write for RGB frames, with only numpy and zlib.

The analysis never uses JPEG. Frames are written with the PNG "Sub" filter,
and the reader handles the filters this writer produces (None and Sub).
"""
from __future__ import annotations

import os
import struct
import zlib
from pathlib import Path

import numpy as np

_SIG = b"\x89PNG\r\n\x1a\n"


def _chunk(tag: bytes, data: bytes) -> bytes:
    return struct.pack(">I", len(data)) + tag + data + struct.pack(
        ">I", zlib.crc32(tag + data) & 0xFFFFFFFF)


def encode(rgb: np.ndarray, level: int = 4) -> bytes:
    if rgb.dtype != np.uint8 or rgb.ndim != 3 or rgb.shape[2] != 3:
        raise ValueError("Expected uint8 H x W x 3")
    h, w, _ = rgb.shape
    flat = rgb.reshape(h, w * 3)
    sub = flat.copy()
    sub[:, 3:] = flat[:, 3:] - flat[:, :-3]          # uint8 wraps modulo 256
    rows = np.empty((h, w * 3 + 1), np.uint8)
    rows[:, 0] = 1                                    # filter type Sub
    rows[:, 1:] = sub
    ihdr = struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)
    return (_SIG + _chunk(b"IHDR", ihdr)
            + _chunk(b"IDAT", zlib.compress(rows.tobytes(), level))
            + _chunk(b"IEND", b""))


def write(path: str | Path, rgb: np.ndarray, level: int = 4) -> None:
    """Write atomically: temporary file first, then rename."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    with open(tmp, "wb") as f:
        f.write(encode(rgb, level))
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, path)


def read(path: str | Path) -> np.ndarray:
    data = Path(path).read_bytes()
    if data[:8] != _SIG:
        raise ValueError("Not a PNG file")
    pos, idat = 8, []
    w = h = None
    while pos < len(data):
        (length,) = struct.unpack(">I", data[pos:pos + 4])
        tag = data[pos + 4:pos + 8]
        body = data[pos + 8:pos + 8 + length]
        pos += 12 + length
        if tag == b"IHDR":
            w, h, depth, ctype = struct.unpack(">IIBB", body[:10])
            if depth != 8 or ctype != 2:
                raise ValueError("Only 8-bit RGB PNG files are supported")
        elif tag == b"IDAT":
            idat.append(body)
        elif tag == b"IEND":
            break
    raw = np.frombuffer(zlib.decompress(b"".join(idat)), np.uint8).reshape(h, w * 3 + 1)
    filters, rows = raw[:, 0], raw[:, 1:].copy()
    if np.any((filters != 0) & (filters != 1)):
        raise ValueError("PNG uses a filter this reader does not handle")
    sub_rows = filters == 1
    if sub_rows.any():
        part = rows[sub_rows].reshape(-1, w, 3)
        rows[sub_rows] = np.cumsum(part, axis=1, dtype=np.uint8).reshape(-1, w * 3)
    return rows.reshape(h, w, 3)

"""Read pixel dimensions from PNG and JPEG headers without any imaging library."""
from __future__ import annotations

import struct
from pathlib import Path

PNG_SIG = b"\x89PNG\r\n\x1a\n"


def image_size(path: Path) -> tuple[int, int] | None:
    """(width, height) for a PNG or JPEG file, or None if it can't be read."""
    try:
        with open(path, "rb") as f:
            head = f.read(65536)
    except OSError:
        return None
    if head.startswith(PNG_SIG) and len(head) >= 24:
        return struct.unpack(">II", head[16:24])
    if head[:2] == b"\xff\xd8":
        i = 2
        while i + 9 < len(head):
            if head[i] != 0xFF:
                i += 1
                continue
            marker = head[i + 1]
            if marker in (0xD8, 0x01) or 0xD0 <= marker <= 0xD7:
                i += 2
                continue
            seg = struct.unpack(">H", head[i + 2:i + 4])[0]
            if 0xC0 <= marker <= 0xCF and marker not in (0xC4, 0xC8, 0xCC):
                h, w = struct.unpack(">HH", head[i + 5:i + 9])
                return w, h
            i += 2 + seg
    return None


def png_format(path: Path):
    """(color_type, bit_depth, has_transparency_chunk) of a PNG, or None. color_type 6 is RGBA, 2 is RGB."""
    try:
        with open(path, "rb") as f:
            data = f.read(1 << 20)
    except OSError:
        return None
    if not data.startswith(PNG_SIG) or len(data) < 33:
        return None
    bit_depth, color_type = data[24], data[25]
    return color_type, bit_depth, b"tRNS" in data[33:]


def has_alpha(path: Path):
    """True/False for PNG (alpha channel or tRNS), False for JPEG, None if unreadable."""
    f = png_format(path)
    if f:
        return f[0] in (4, 6) or f[2]
    return False if image_size(path) else None

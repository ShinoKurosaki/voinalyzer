"""Generate clean Voinalyzer desktop icons (256x256 PNG + Windows ICO) with zero extra deps."""

from __future__ import annotations

import math
import struct
import zlib
from pathlib import Path


def _make_png(width: int, height: int, rgba: bytes) -> bytes:
    def chunk(tag: bytes, data: bytes) -> bytes:
        return (
            struct.pack("!I", len(data))
            + tag
            + data
            + struct.pack("!I", zlib.crc32(tag + data) & 0xFFFFFFFF)
        )

    raw = bytearray()
    stride = width * 4
    for y in range(height):
        raw.append(0)  # filter type 0
        raw.extend(rgba[y * stride : (y + 1) * stride])

    ihdr = struct.pack("!IIBBBBB", width, height, 8, 6, 0, 0, 0)
    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", ihdr)
        + chunk(b"IDAT", zlib.compress(bytes(raw), level=9))
        + chunk(b"IEND", b"")
    )


def _render_icon_rgba(size: int = 256) -> bytes:
    buf = bytearray(size * size * 4)
    cx = (size - 1) / 2.0
    cy = (size - 1) / 2.0
    radius = size * 0.44
    corner_r = size * 0.22
    half_box = size * 0.46

    # 7 vertical waveform bars with cyan -> fuchsia gradient
    bar_heights = [0.16, 0.34, 0.56, 0.72, 0.52, 0.36, 0.18]
    n_bars = len(bar_heights)
    bar_span = size * 0.62
    bar_step = bar_span / (n_bars - 1)
    bar_half_w = size * 0.032

    for y in range(size):
        for x in range(size):
            dx = abs(x - cx)
            dy = abs(y - cy)
            # Rounded square SDF
            qx = max(dx - (half_box - corner_r), 0.0)
            qy = max(dy - (half_box - corner_r), 0.0)
            sdf = math.hypot(qx, qy) - corner_r
            if sdf > 1.0:
                continue

            alpha = max(0.0, min(1.0, 1.0 - sdf))
            # Dark studio slate-indigo background gradient
            t_bg = y / max(size - 1, 1)
            r = int(10 + 14 * t_bg)
            g = int(16 + 18 * t_bg)
            b = int(34 + 32 * t_bg)

            # Subtle glowing ring
            dist_c = math.hypot(x - cx, y - cy)
            if abs(dist_c - radius * 0.90) < size * 0.012:
                r = int(r * 0.65 + 34 * 0.35)
                g = int(g * 0.65 + 211 * 0.35)
                b = int(b * 0.65 + 238 * 0.35)

            # Waveform bars
            for i, bh in enumerate(bar_heights):
                bx = cx - bar_span / 2.0 + i * bar_step
                bh_px = size * bh * 0.46
                bdx = abs(x - bx)
                bdy = max(abs(y - cy) - (bh_px - bar_half_w), 0.0)
                if math.hypot(bdx, bdy) <= bar_half_w:
                    u = i / (n_bars - 1)
                    # Cyan (#22d3ee) -> Fuchsia (#e879f9)
                    r = int(34 * (1 - u) + 232 * u)
                    g = int(211 * (1 - u) + 121 * u)
                    b = int(238 * (1 - u) + 249 * u)
                    break

            idx = (y * size + x) * 4
            buf[idx] = r
            buf[idx + 1] = g
            buf[idx + 2] = b
            buf[idx + 3] = int(alpha * 255)
    return bytes(buf)


def generate_icons(icons_dir: Path) -> None:
    icons_dir.mkdir(parents=True, exist_ok=True)
    png_256 = _make_png(256, 256, _render_icon_rgba(256))
    (icons_dir / "icon.png").write_bytes(png_256)

    # Modern Windows ICO wrapping PNG frames (256x256, 64x64, 32x32)
    frames = [
        (0, 0, png_256),  # 0 means 256 in ICO header
        (64, 64, _make_png(64, 64, _render_icon_rgba(64))),
        (32, 32, _make_png(32, 32, _render_icon_rgba(32))),
    ]
    header = struct.pack("<HHH", 0, 1, len(frames))
    entries = bytearray()
    payload = bytearray()
    offset = 6 + 16 * len(frames)
    for w, h, data in frames:
        entries.extend(struct.pack("<BBBBHHII", w, h, 0, 0, 1, 32, len(data), offset))
        payload.extend(data)
        offset += len(data)
    (icons_dir / "icon.ico").write_bytes(header + bytes(entries) + bytes(payload))


if __name__ == "__main__":
    out = Path(__file__).resolve().parents[1] / "src-tauri" / "icons"
    generate_icons(out)
    print(f"Generated icons in {out}")

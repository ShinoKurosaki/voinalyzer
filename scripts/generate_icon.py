"""Generate crisp Voinalyzer desktop icons (PNG + multi-size Windows ICO) with zero extra deps.

Renders the official minimalist 5-bar symmetrical rounded waveform logo (#949496 on #FFFFFF)
with anti-aliased SDF rendering and a clean subtle rounded-square frame for Windows taskbar clarity.
"""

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
        raw.append(0)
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
    half_box = size * 0.47
    corner_r = size * 0.19

    # Exact measured geometry of the 5 symmetrical rounded capsule bars (cx_norm, w_norm, h_norm)
    # Scaled slightly (+1.18x) inside the rounded-square tile so taskbar 16px-32px icons stay super legible.
    scale = 1.18
    bars = [
        (0.5 + (0.2735 - 0.5) * scale, 0.0566 * scale, 0.1244 * scale),
        (0.5 + (0.3840 - 0.5) * scale, 0.0626 * scale, 0.2528 * scale),
        (0.5000, 0.0702 * scale, 0.4091 * scale),
        (0.5 + (0.6160 - 0.5) * scale, 0.0626 * scale, 0.2528 * scale),
        (0.5 + (0.7265 - 0.5) * scale, 0.0566 * scale, 0.1244 * scale),
    ]
    bar_rgb = (148, 148, 150)  # #949496
    bg_rgb = (255, 255, 255)   # #FFFFFF
    border_rgb = (226, 229, 234)  # subtle hairline edge for light backgrounds

    for y in range(size):
        for x in range(size):
            dx = abs(x - cx)
            dy = abs(y - cy)
            qx = max(dx - (half_box - corner_r), 0.0)
            qy = max(dy - (half_box - corner_r), 0.0)
            sdf_box = math.hypot(qx, qy) - corner_r
            if sdf_box > 1.0:
                continue

            alpha = max(0.0, min(1.0, 1.0 - sdf_box))
            r, g, b = bg_rgb

            # Subtle 1.2px border around white tile
            if sdf_box > -max(1.2, size * 0.010):
                t_edge = max(0.0, min(1.0, (sdf_box + max(1.2, size * 0.010)) / max(1.2, size * 0.010)))
                r = int(r * (1.0 - t_edge) + border_rgb[0] * t_edge)
                g = int(g * (1.0 - t_edge) + border_rgb[1] * t_edge)
                b = int(b * (1.0 - t_edge) + border_rgb[2] * t_edge)

            # Anti-aliased capsule SDF for each of the 5 bars
            best_cov = 0.0
            for bx_n, bw_n, bh_n in bars:
                bx = bx_n * (size - 1)
                rad = (bw_n * size) * 0.5
                half_seg = max(0.0, (bh_n * size) * 0.5 - rad)
                bdx = abs(x - bx)
                bdy = max(abs(y - cy) - half_seg, 0.0)
                sdf_bar = math.hypot(bdx, bdy) - rad
                if sdf_bar < 1.0:
                    cov = max(0.0, min(1.0, 0.5 - sdf_bar))
                    if cov > best_cov:
                        best_cov = cov

            if best_cov > 0.0:
                r = int(r * (1.0 - best_cov) + bar_rgb[0] * best_cov)
                g = int(g * (1.0 - best_cov) + bar_rgb[1] * best_cov)
                b = int(b * (1.0 - best_cov) + bar_rgb[2] * best_cov)

            idx = (y * size + x) * 4
            buf[idx] = r
            buf[idx + 1] = g
            buf[idx + 2] = b
            buf[idx + 3] = int(alpha * 255)
    return bytes(buf)


def generate_icons(icons_dir: Path, frontend_public: Path | None = None) -> None:
    icons_dir.mkdir(parents=True, exist_ok=True)
    png_256 = _make_png(256, 256, _render_icon_rgba(256))
    (icons_dir / "icon.png").write_bytes(png_256)
    if frontend_public is not None:
        frontend_public.mkdir(parents=True, exist_ok=True)
        (frontend_public / "icon.png").write_bytes(png_256)

    # Multi-resolution Windows ICO (256, 64, 48, 32, 16)
    frames = [
        (0, 0, png_256),  # 0 means 256 in ICO directory
        (64, 64, _make_png(64, 64, _render_icon_rgba(64))),
        (48, 48, _make_png(48, 48, _render_icon_rgba(48))),
        (32, 32, _make_png(32, 32, _render_icon_rgba(32))),
        (16, 16, _make_png(16, 16, _render_icon_rgba(16))),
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
    root = Path(__file__).resolve().parents[1]
    out = root / "src-tauri" / "icons"
    pub = root / "frontend" / "public"
    generate_icons(out, pub)
    print(f"Generated icons in {out} and {pub}")

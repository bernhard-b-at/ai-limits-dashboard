"""Linux framebuffer layout and pixel packing for 32-bit and 64-bit Pi OS."""

import ctypes as c
from dataclasses import dataclass
import os
import stat


class FixedInfo(c.Structure):
    _fields_ = [
        ("id", c.c_char * 16), ("smem_start", c.c_ulong), ("smem_len", c.c_uint32),
        ("type", c.c_uint32), ("type_aux", c.c_uint32), ("visual", c.c_uint32),
        ("xpanstep", c.c_uint16), ("ypanstep", c.c_uint16), ("ywrapstep", c.c_uint16),
        ("line_length", c.c_uint32), ("mmio_start", c.c_ulong), ("mmio_len", c.c_uint32),
        ("accel", c.c_uint32), ("capabilities", c.c_uint16), ("reserved", c.c_uint16 * 2),
    ]


@dataclass(frozen=True)
class FrameLayout:
    width: int
    height: int
    stride: int
    offset: int
    bits: int
    channels: tuple


def frame_layout(fixed, var, width, height):
    x, y, x_virtual, y_virtual, x_offset, y_offset, bits, grayscale = var[:8]
    channels = tuple(tuple(var[i:i + 3]) for i in (8, 11, 14))
    if fixed.type != 0 or fixed.visual != 2 or grayscale:
        raise ValueError("Expected a packed true-color framebuffer")
    if (x, y) != (width, height):
        raise ValueError(f"Expected {width}x{height}; device reports {x}x{y}")
    if bits not in (16, 24, 32) or (x_offset + x) > x_virtual or (y_offset + y) > y_virtual:
        raise ValueError("Unsupported framebuffer depth or offsets")
    occupied = 0
    for shift, length, reversed_bits in channels:
        mask = ((1 << length) - 1) << shift if length <= 8 and shift < bits else 0
        if not mask or reversed_bits or (shift + length) > bits or occupied & mask:
            raise ValueError("Unsupported framebuffer color channels")
        occupied |= mask
    pixel_bytes = bits // 8
    offset = y_offset * fixed.line_length + x_offset * pixel_bytes
    if (x_offset + x) * pixel_bytes > fixed.line_length:
        raise ValueError("Framebuffer stride is smaller than the image")
    if offset + (y - 1) * fixed.line_length + x * pixel_bytes > fixed.smem_len:
        raise ValueError("Framebuffer memory is smaller than the visible image")
    return FrameLayout(x, y, fixed.line_length, offset, bits, channels)


def inspect_framebuffer(stream, width, height):
    if not stat.S_ISCHR(os.fstat(stream.fileno()).st_mode):
        raise ValueError("Expected a Linux framebuffer character device")
    import fcntl

    fixed = FixedInfo()
    var = (c.c_uint32 * 40)()
    fcntl.ioctl(stream, 0x4602, fixed, True)  # FBIOGET_FSCREENINFO
    fcntl.ioctl(stream, 0x4600, var, True)  # FBIOGET_VSCREENINFO
    return frame_layout(fixed, var, width, height)


def pack_pixels(image, brightness, rotate, layout):
    import numpy as np

    rgb = np.asarray(image, dtype=np.uint8)
    if rotate:
        rgb = rgb[::-1, ::-1]
    if brightness < 100:
        rgb = (rgb.astype(np.uint16) * brightness // 100).astype(np.uint8)
    packed = np.zeros(rgb.shape[:2], dtype="<u2" if layout.bits == 16 else "<u4")
    for plane, (shift, length, _) in enumerate(layout.channels):
        packed |= (rgb[:, :, plane].astype(packed.dtype) >> (8 - length)) << shift
    if layout.bits == 24:
        return packed.view(np.uint8).reshape(layout.height, layout.width, 4)[:, :, :3].tobytes()
    return packed.tobytes()


def write_frame(stream, layout, pixels):
    row_size = layout.width * (layout.bits // 8)
    pixels = memoryview(pixels)
    stream.seek(layout.offset)
    if row_size == layout.stride:
        stream.write(pixels)
    else:
        for y in range(layout.height):
            stream.seek(layout.offset + y * layout.stride)
            stream.write(pixels[y * row_size:(y + 1) * row_size])

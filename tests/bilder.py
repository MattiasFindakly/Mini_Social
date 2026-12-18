import struct
import zlib


def png(width, height):
    """En solnedgång, så skärmbilden går att bedöma."""
    rows = bytearray()
    for y in range(height):
        rows.append(0)
        for x in range(width):
            sun = (x - width / 2) ** 2 + (y - height * 0.6) ** 2 < (height * 0.2) ** 2
            rows += bytes((255, 214, 90) if sun else (255 - y * 120 // height, 110 + y * 60 // height, 180))

    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))

    head = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", head) + chunk(b"IDAT", zlib.compress(bytes(rows))) + chunk(b"IEND", b"")


def file(name, data, mime="image/png"):
    return {"name": name, "mimeType": mime, "buffer": data}

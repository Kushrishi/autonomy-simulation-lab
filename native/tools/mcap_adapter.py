"""Convert one camera topic of a local MCAP log into an ASL replay manifest.

Supported message types (decoded here without ROS or Foxglove SDKs):

* ROS 2 ``sensor_msgs/msg/CompressedImage`` and ``sensor_msgs/msg/Image``
  (CDR, little or big endian);
* ``foxglove.CompressedImage`` and ``foxglove.RawImage`` in protobuf or JSON.

PNG payloads are copied byte for byte. Raw ``rgb8``/``bgr8``/``mono8`` images
are written as PNG losslessly with the standard library. JPEG and other
compressed formats need Pillow and are decoded once to RGB8 PNG; decoding
JPEG is not bit-defined across libjpeg builds, so the provenance file records
the decoder version and every source/output hash.

Requires the ``mcap`` package (pinned 1.7.0 in CI). Never downloads data.
"""

from __future__ import annotations

import argparse
import base64
import hashlib
import io
import json
import os
import struct
import zlib
from pathlib import Path

MAX_FRAMES = 10_000
MAX_IMAGE_BYTES = 64 * 1024 * 1024
MAX_PIXELS = 100_000_000
PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"


class Cdr:
    """Minimal OMG CDR reader for the two sensor_msgs layouts used here."""

    def __init__(self, data):
        if len(data) < 4 or data[0] != 0 or data[1] not in (0, 1):
            raise ValueError("unsupported CDR encapsulation")
        self.data, self.offset = memoryview(data)[4:], 0
        self.endian = "<" if data[1] == 1 else ">"

    def _align(self, size):
        self.offset += (-self.offset) % size

    def _take(self, size):
        if self.offset + size > len(self.data):
            raise ValueError("truncated CDR message")
        value = self.data[self.offset : self.offset + size]
        self.offset += size
        return value

    def u8(self):
        return self._take(1)[0]

    def u32(self):
        self._align(4)
        return struct.unpack(self.endian + "I", self._take(4))[0]

    def i32(self):
        self._align(4)
        return struct.unpack(self.endian + "i", self._take(4))[0]

    def string(self):
        size = self.u32()
        if size == 0 or size > 4096:
            raise ValueError("invalid CDR string")
        raw = bytes(self._take(size))
        if raw[-1] != 0:
            raise ValueError("unterminated CDR string")
        return raw[:-1].decode("utf-8")

    def octets(self):
        size = self.u32()
        if size > MAX_IMAGE_BYTES:
            raise ValueError("image payload exceeds bound")
        return bytes(self._take(size))

    def stamp(self):
        seconds, nanos = self.i32(), self.u32()
        if seconds < 0 or nanos >= 1_000_000_000:
            raise ValueError("invalid header stamp")
        self.string()  # frame_id
        return seconds * 1_000_000_000 + nanos


def _varint(data, offset):
    result = shift = 0
    while True:
        if offset >= len(data) or shift > 63:
            raise ValueError("invalid protobuf varint")
        byte = data[offset]
        offset += 1
        result |= (byte & 0x7F) << shift
        if not byte & 0x80:
            return result, offset
        shift += 7


def protobuf_fields(data):
    """Wire-format fields {number: [values]} for varint and length-delimited."""
    fields, offset = {}, 0
    while offset < len(data):
        key, offset = _varint(data, offset)
        number, wire = key >> 3, key & 7
        if wire == 0:
            value, offset = _varint(data, offset)
        elif wire == 2:
            size, offset = _varint(data, offset)
            if offset + size > len(data):
                raise ValueError("truncated protobuf field")
            value, offset = bytes(data[offset : offset + size]), offset + size
        elif wire in (1, 5):
            size = 8 if wire == 1 else 4
            if offset + size > len(data):
                raise ValueError("truncated protobuf field")
            value = struct.unpack("<Q" if wire == 1 else "<I", data[offset : offset + size])[0]
            offset += size
        else:
            raise ValueError("unsupported protobuf wire type")
        fields.setdefault(number, []).append(value)
    return fields


def _pb_stamp(raw):
    if raw is None:
        return 0
    fields = protobuf_fields(raw)
    seconds = fields.get(1, [0])[-1]
    nanos = fields.get(2, [0])[-1]
    if nanos >= 1_000_000_000:
        raise ValueError("invalid protobuf timestamp")
    return seconds * 1_000_000_000 + nanos


def _json_stamp(value):
    if not value:
        return 0
    seconds, nanos = int(value.get("sec", 0)), int(value.get("nsec", 0))
    if seconds < 0 or not 0 <= nanos < 1_000_000_000:
        raise ValueError("invalid JSON timestamp")
    return seconds * 1_000_000_000 + nanos


def decode(schema_name, encoding, data):
    """Return (stamp_ns, kind, payload, meta); kind is 'compressed' or 'raw'."""
    if encoding == "cdr" and schema_name == "sensor_msgs/msg/CompressedImage":
        cdr = Cdr(data)
        stamp = cdr.stamp()
        image_format = cdr.string()  # field order: header, format, data
        return stamp, "compressed", cdr.octets(), {"format": image_format}
    if encoding == "cdr" and schema_name == "sensor_msgs/msg/Image":
        cdr = Cdr(data)
        stamp = cdr.stamp()
        height, width = cdr.u32(), cdr.u32()
        image_encoding = cdr.string()
        big_endian, step = cdr.u8(), cdr.u32()
        meta = {"height": height, "width": width, "encoding": image_encoding}
        meta.update(step=step, big_endian=big_endian)
        return stamp, "raw", cdr.octets(), meta
    if encoding == "protobuf" and schema_name == "foxglove.CompressedImage":
        f = protobuf_fields(data)
        meta = {"format": f.get(3, [b""])[-1].decode("utf-8")}
        return _pb_stamp(f.get(1, [None])[-1]), "compressed", f.get(2, [b""])[-1], meta
    if encoding == "protobuf" and schema_name == "foxglove.RawImage":
        f = protobuf_fields(data)
        meta = {
            "width": f.get(2, [0])[-1],
            "height": f.get(3, [0])[-1],
            "encoding": f.get(4, [b""])[-1].decode("utf-8"),
            "step": f.get(5, [0])[-1],
            "big_endian": 0,
        }
        return _pb_stamp(f.get(1, [None])[-1]), "raw", f.get(6, [b""])[-1], meta
    if encoding == "json" and schema_name in ("foxglove.CompressedImage", "foxglove.RawImage"):
        message = json.loads(bytes(data))
        payload = base64.b64decode(message.get("data", ""), validate=True)
        stamp = _json_stamp(message.get("timestamp"))
        if schema_name == "foxglove.CompressedImage":
            return stamp, "compressed", payload, {"format": message.get("format", "")}
        meta = {k: message.get(k) for k in ("width", "height", "encoding", "step")}
        return stamp, "raw", payload, {**meta, "big_endian": 0}
    raise ValueError(f"unsupported message type {schema_name!r} ({encoding})")


def png_bytes(width, height, rows):
    def chunk(kind, body):
        return struct.pack(">I", len(body)) + kind + body + struct.pack(">I", zlib.crc32(kind + body))

    raw = b"".join(b"\0" + row for row in rows)
    return (
        PNG_SIGNATURE
        + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0))
        + chunk(b"IDAT", zlib.compress(raw, 6))
        + chunk(b"IEND", b"")
    )


def raw_to_png(payload, meta):
    width, height, step = int(meta["width"]), int(meta["height"]), int(meta["step"])
    channels = {"rgb8": 3, "bgr8": 3, "mono8": 1}.get(meta["encoding"])
    if channels is None:
        raise ValueError(f"unsupported raw encoding {meta['encoding']!r}")
    if not width or not height or width * height > MAX_PIXELS or step < width * channels:
        raise ValueError("invalid raw image geometry")
    if len(payload) < step * height:
        raise ValueError("raw image payload shorter than step * height")
    rows = []
    for y in range(height):
        row = payload[y * step : y * step + width * channels]
        if meta["encoding"] == "bgr8":
            swapped = bytearray(row)
            swapped[0::3], swapped[2::3] = row[2::3], row[0::3]
            row = bytes(swapped)
        elif channels == 1:
            row = bytes(v for v in row for _ in range(3))
        rows.append(bytes(row))
    return png_bytes(width, height, rows)


def compressed_to_png(payload, meta, decoder):
    if payload.startswith(PNG_SIGNATURE):
        return payload, "copied"
    if decoder is None:
        raise ValueError(
            f"format {meta.get('format')!r} needs Pillow to convert to PNG; install Pillow"
        )
    with decoder.open(io.BytesIO(payload)) as image:
        if image.width * image.height > MAX_PIXELS:
            raise ValueError("decoded image exceeds pixel bound")
        output = io.BytesIO()
        image.convert("RGB").save(output, format="PNG")
    return output.getvalue(), "decoded"


def adapt(log, topic, output, limit=1000, timestamp="header"):
    from mcap.reader import make_reader

    if timestamp not in ("header", "log"):
        raise ValueError("timestamp must be 'header' or 'log'")
    if not 1 <= limit <= MAX_FRAMES:
        raise ValueError(f"limit must be 1..{MAX_FRAMES}")
    log, output = Path(log), Path(output)
    try:
        from PIL import Image as decoder
        import PIL

        decoder_version = f"Pillow {PIL.__version__}"
    except ImportError:
        decoder, decoder_version = None, None
    output.mkdir()
    frames = output / "frames"
    frames.mkdir()
    lines = ["frame_id\ttimestamp_ns\tpath\tsha256"]
    records, previous = [], -1
    with log.open("rb") as stream:
        reader = make_reader(stream)
        for schema, channel, message in reader.iter_messages(topics=[topic]):
            if len(records) >= limit:
                break
            name = schema.name if schema else ""
            stamp, kind, payload, meta = decode(name, channel.message_encoding, message.data)
            when = stamp if timestamp == "header" else message.log_time
            if timestamp == "header" and stamp == 0:
                raise ValueError("message has no header stamp; rerun with --timestamp log")
            if when <= previous:
                raise ValueError(
                    f"timestamps not strictly increasing at message {len(records)}"
                )
            previous = when
            if kind == "raw":
                png, conversion = raw_to_png(payload, meta), "raw-to-png"
            else:
                png, conversion = compressed_to_png(payload, meta, decoder)
            frame_id = f"{len(records):06d}"
            path = frames / f"{frame_id}.png"
            path.write_bytes(png)
            digest = hashlib.sha256(png).hexdigest()
            lines.append(f"{frame_id}\t{when}\tframes/{frame_id}.png\t{digest}")
            records.append(
                {
                    "frame_id": frame_id,
                    "timestamp_ns": when,
                    "header_stamp_ns": stamp,
                    "log_time_ns": message.log_time,
                    "schema": name,
                    "message_encoding": channel.message_encoding,
                    "conversion": conversion,
                    "source_payload_sha256": hashlib.sha256(payload).hexdigest(),
                    "png_sha256": digest,
                    **{k: v for k, v in meta.items() if k != "big_endian"},
                }
            )
    if not records:
        raise ValueError(f"no messages on topic {topic!r}")
    manifest = output / "manifest.tsv"
    manifest.write_text("\n".join(lines) + "\n", encoding="utf-8")
    with log.open("rb") as stream:
        log_sha = hashlib.file_digest(stream, "sha256").hexdigest()
    provenance = {
        "schema": "asl-mcap-import-v1",
        "source": os.path.basename(log),
        "source_sha256": log_sha,
        "topic": topic,
        "timestamp_source": timestamp,
        "frames": len(records),
        "limit": limit,
        "decoder": decoder_version,
        "manifest_sha256": hashlib.sha256(manifest.read_bytes()).hexdigest(),
        "records": records,
    }
    (output / "provenance.json").write_text(json.dumps(provenance, indent=2) + "\n")
    return manifest


def main():
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    p.add_argument("log", type=Path, help="local .mcap file")
    p.add_argument("topic", help="camera topic, e.g. /camera/image_raw/compressed")
    p.add_argument("output", type=Path, help="new directory to create")
    p.add_argument("--limit", type=int, default=1000)
    p.add_argument("--timestamp", choices=("header", "log"), default="header")
    a = p.parse_args()
    try:
        manifest = adapt(a.log, a.topic, a.output, a.limit, a.timestamp)
    except ImportError:
        p.exit(2, "mcap import failed: install the 'mcap' package (pip install mcap==1.7.0)\n")
    except (ValueError, OSError, KeyError, TypeError) as error:
        p.exit(2, f"mcap import failed: {error}\n")
    print(f"manifest: {manifest}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

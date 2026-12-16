"""MCAP camera import: golden vectors, real MCAP round trips and rejections.

GOLDEN holds messages serialized by independent implementations (rosbags'
ROS 2 Humble CDR serializer, little and big endian, and the official
foxglove-schemas-protobuf classes), so the hand-written decoders are checked
against encoders they share no code with. Requires the mcap package and Pillow.
"""

import base64
import hashlib
import io
import json
import subprocess
import sys
import tempfile
from pathlib import Path

try:
    from mcap.writer import Writer
    from PIL import Image
except ImportError as error:
    # CTest reports exit code 77 as skipped (SKIP_RETURN_CODE in CMakeLists.txt).
    print(f"skipped: {error}. Install with: python3 -m pip install mcap==1.7.0 Pillow")
    sys.exit(77)

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import mcap_adapter as m

GOLDEN = {
    "cdr_compressed_le": (
        "000100000c000000590100000400000063616d0004000000706e67001800000089504e470d0a1a0a66616b652d706e672d7061796c6f6164"
    ),
    "cdr_image_bgr8_le": (
        "0001000001000000020000000d00000063616d6572615f6672616d650000000003000000040000000500000062677238000000000e0000002a000000000102030405060708090a0b00000c0d0e0f1011121314151617000018191a1b1c1d1e1f202122230000"
    ),
    "cdr_compressed_be": (
        "000000000000000c000001590000000463616d0000000004706e67000000001889504e470d0a1a0a66616b652d706e672d7061796c6f6164"
    ),
    "cdr_image_bgr8_be": (
        "0000000000000001000000020000000d63616d6572615f6672616d650000000000000003000000040000000562677238000000000000000e0000002a000102030405060708090a0b00000c0d0e0f1011121314151617000018191a1b1c1d1e1f202122230000"
    ),
    "pb_compressed": (
        "0a0408071009121889504e470d0a1a0a66616b652d706e672d7061796c6f61641a03706e67220363616d"
    ),
    "pb_raw_rgb8": (
        "0a02080315040000001d030000002204726762382d0c0000003224000102030405060708090a0b0c0d0e0f101112131415161718191a1b1c1d1e1f202122233a0363616d"
    ),
}

PIXELS = bytes(range(36))  # 4x3 RGB rows, 12 bytes each
FAKE_PNG = bytes.fromhex("89504e470d0a1a0a") + b"fake-png-payload"


def golden(name):
    return bytes.fromhex(GOLDEN[name])


def png(colour, size=(6, 4)):
    out = io.BytesIO()
    Image.new("RGB", size, colour).save(out, format="PNG")
    return out.getvalue()


def write_mcap(path, schema, encoding, messages, schema_encoding=""):
    with path.open("wb") as stream:
        writer = Writer(stream)
        writer.start()
        sid = writer.register_schema(schema, schema_encoding, b"")
        cid = writer.register_channel("/camera", encoding, sid)
        other = writer.register_channel("/other", encoding, sid)
        for log_time, data in messages:
            writer.add_message(cid, log_time, data, log_time)
            writer.add_message(other, log_time, b"not an image", log_time)
        writer.finish()


def cdr_compressed(sec, nsec, payload, little=True):
    e = "<" if little else ">"
    import struct

    out = bytearray(b"\0\1\0\0" if little else b"\0\0\0\0")
    body = bytearray()

    def align(n):
        body.extend(b"\0" * ((-len(body)) % n))

    def u32(v):
        align(4)
        body.extend(struct.pack(e + "I", v))

    def string(s):
        raw = s.encode() + b"\0"
        u32(len(raw))
        body.extend(raw)

    u32(sec)
    u32(nsec)
    string("cam")
    string("png")
    u32(len(payload))
    body.extend(payload)
    return bytes(out + body)


def main(binary=None):
    for t in ("le", "be"):
        stamp, kind, payload, meta = m.decode(
            "sensor_msgs/msg/CompressedImage", "cdr", golden(f"cdr_compressed_{t}")
        )
        assert (stamp, kind, payload, meta["format"]) == (12_000_000_345, "compressed", FAKE_PNG, "png")
        stamp, kind, payload, meta = m.decode(
            "sensor_msgs/msg/Image", "cdr", golden(f"cdr_image_bgr8_{t}")
        )
        assert (stamp, meta["width"], meta["height"], meta["step"]) == (1_000_000_002, 4, 3, 14)
        decoded = Image.open(io.BytesIO(m.raw_to_png(payload, meta)))
        assert decoded.size == (4, 3) and decoded.mode == "RGB"
        expected = bytearray(PIXELS)
        expected[0::3], expected[2::3] = PIXELS[2::3], PIXELS[0::3]  # bgr8 -> RGB
        assert decoded.tobytes() == bytes(expected), "step padding or channel order wrong"
    stamp, kind, payload, meta = m.decode("foxglove.CompressedImage", "protobuf", golden("pb_compressed"))
    assert (stamp, payload, meta["format"]) == (7_000_000_009, FAKE_PNG, "png")
    stamp, kind, payload, meta = m.decode("foxglove.RawImage", "protobuf", golden("pb_raw_rgb8"))
    assert (stamp, meta["width"], meta["height"], meta["step"], payload) == (3_000_000_000, 4, 3, 12, PIXELS)
    assert Image.open(io.BytesIO(m.raw_to_png(payload, meta))).tobytes() == PIXELS

    for bad in (golden("cdr_compressed_le")[:-30], b"\1\1\0\0" + b"\0" * 20):
        try:
            m.decode("sensor_msgs/msg/CompressedImage", "cdr", bad)
        except ValueError:
            pass
        else:
            raise AssertionError("malformed CDR accepted")

    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        frames = [png((10 * i, 20, 30)) for i in range(4)]
        log = tmp / "ros2.mcap"
        write_mcap(
            log,
            "sensor_msgs/msg/CompressedImage",
            "cdr",
            [(100 + i, cdr_compressed(5, 1000 * (i + 1), f)) for i, f in enumerate(frames)],
            "ros2msg",
        )
        manifest = m.adapt(log, "/camera", tmp / "out")
        rows = manifest.read_text().splitlines()
        assert rows[0] == "frame_id\ttimestamp_ns\tpath\tsha256" and len(rows) == 5
        for i, row in enumerate(rows[1:]):
            frame_id, stamp, path, digest = row.split("\t")
            assert int(stamp) == 5_000_000_000 + 1000 * (i + 1)
            data = (tmp / "out" / path).read_bytes()
            assert data == frames[i], "PNG payload must be copied byte for byte"
            assert digest == hashlib.sha256(data).hexdigest()
        provenance = json.loads((tmp / "out/provenance.json").read_text())
        assert provenance["source_sha256"] == hashlib.sha256(log.read_bytes()).hexdigest()
        assert {r["conversion"] for r in provenance["records"]} == {"copied"}
        assert len(m.adapt(log, "/camera", tmp / "two", limit=2).read_text().splitlines()) == 3

        jpeg_log = tmp / "foxglove.mcap"
        jpegs = []
        for i in range(3):
            buffer = io.BytesIO()
            Image.new("RGB", (8, 8), (200, 10 * i, 40)).save(buffer, format="JPEG")
            jpegs.append(buffer.getvalue())
        write_mcap(
            jpeg_log,
            "foxglove.CompressedImage",
            "json",
            [
                (
                    50 + i,
                    json.dumps(
                        {
                            "timestamp": {"sec": 1, "nsec": i + 1},
                            "frame_id": "cam",
                            "format": "jpeg",
                            "data": base64.b64encode(j).decode(),
                        }
                    ).encode(),
                )
                for i, j in enumerate(jpegs)
            ],
            "jsonschema",
        )
        m.adapt(jpeg_log, "/camera", tmp / "jpeg")
        jp = json.loads((tmp / "jpeg/provenance.json").read_text())
        assert jp["decoder"].startswith("Pillow") and jp["records"][0]["conversion"] == "decoded"

        def refused(build, message, **kwargs):
            path = tmp / f"bad{len(list(tmp.iterdir()))}.mcap"
            build(path)
            try:
                m.adapt(path, "/camera", tmp / (path.stem + "-out"), **kwargs)
            except ValueError as error:
                assert message in str(error), error
            else:
                raise AssertionError(f"accepted: {message}")

        refused(
            lambda p: write_mcap(
                p, "sensor_msgs/msg/CompressedImage", "cdr",
                [(1, cdr_compressed(5, 2, frames[0])), (2, cdr_compressed(5, 1, frames[1]))],
            ),
            "strictly increasing",
        )
        refused(
            lambda p: write_mcap(
                p, "sensor_msgs/msg/CompressedImage", "cdr",
                [(1, cdr_compressed(0, 0, frames[0]))],
            ),
            "no header stamp",
        )
        refused(lambda p: write_mcap(p, "geometry_msgs/msg/Pose", "cdr", [(1, b"x")]), "unsupported")
        refused(
            lambda p: write_mcap(p, "sensor_msgs/msg/CompressedImage", "cdr", []),
            "no messages",
        )
        # Log time is accepted explicitly when header stamps are absent.
        zero = tmp / "zero.mcap"
        write_mcap(
            zero, "sensor_msgs/msg/CompressedImage", "cdr",
            [(10 + i, cdr_compressed(0, 0, f)) for i, f in enumerate(frames)],
        )
        m.adapt(zero, "/camera", tmp / "zero-out", timestamp="log")

        if binary:
            verified = subprocess.run(
                [binary, "verify-files", str(manifest)], capture_output=True, text=True
            )
            assert verified.returncode == 0, verified.stderr
    print("MCAP import checks passed (golden ROS 2 CDR and Foxglove vectors, round trips)")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else None)

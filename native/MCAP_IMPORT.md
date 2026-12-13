# Importing a camera topic from MCAP

`native/tools/mcap_adapter.py LOG.mcap TOPIC OUTPUT_DIR` reads one camera topic
from a local [MCAP](https://mcap.dev) log and writes `manifest.tsv`, `frames/*.png`
and `provenance.json`. The result replays with `asl-replay run` like any other
recording. Requires `pip install mcap==1.7.0`; Pillow is needed only for
JPEG and other non-PNG compressed images.

| Schema | Encoding | Conversion |
| --- | --- | --- |
| `sensor_msgs/msg/CompressedImage` (ROS 2) | CDR, little or big endian | PNG copied byte for byte; other formats decoded once with Pillow |
| `sensor_msgs/msg/Image` (ROS 2) | CDR | `rgb8`, `bgr8`, `mono8` written losslessly as RGB PNG; row padding (`step`) respected |
| `foxglove.CompressedImage` | protobuf or JSON | as for CompressedImage |
| `foxglove.RawImage` | protobuf or JSON | as for Image |

The decoders are written from the message definitions with no ROS or Foxglove
dependency. `tests/test_mcap_adapter.py` checks them against messages
serialized by independent implementations (rosbags' ROS 2 Humble CDR
serializer in both byte orders, and the official `foxglove-schemas-protobuf`
classes), stored as golden bytes. That check found and fixed two decoder bugs
during development (CompressedImage field order and protobuf fixed32 fields).

Rules:

- Frame timestamps come from the message header stamp by default. Messages
  without a stamp are refused; `--timestamp log` uses MCAP log time instead.
  Timestamps must be strictly increasing, or the import stops.
- `--limit` caps the frame count (default 1000, maximum 10,000). Declare the
  count before evaluating; do not pick a flattering subset.
- `provenance.json` records the source file hash, topic, timestamp source,
  decoder version, and for every frame the source payload hash, PNG hash, both
  times and the conversion used.
- JPEG decoding is not bit-defined across libjpeg builds. Compare runs only on
  PNGs produced by the same import, and keep the provenance file with them.

Not supported: ROS 1 bags, rosbag2 SQLite files (convert with
`ros2 bag convert` or `mcap convert`), 16-bit, Bayer or YUV encodings, and
non-camera topics. Logs are never downloaded or redistributed by this tool.

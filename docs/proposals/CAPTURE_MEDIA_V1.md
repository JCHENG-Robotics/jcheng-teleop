# Proposal — Camera frames in the capture package (media v1)

> Status: **Draft for review**, 2026-11-29. No code, schema or test is changed
> by this document. It is the minimal change set that makes a real captured
> episode carry camera frames, so a real dual-camera dataset can exist.
>
> Blocking fact it addresses: `docs/DATA_COLLECTION.md:23` records
> **"Media, camera references, `README.txt` — Not implemented"**. A capture
> today has no pixels; `jcheng-learning` can only train on synthetic frames.
> Everything downstream (phase annotation, SmolVLA fine-tuning, evaluation) is
> blocked on this one gap.

## 1. Problem

The capture package (`jcheng.teleop.capture.v1`) records five JSONL streams:
`input`, `action`, `command`, `observation`, `events`. `observation` carries
joint state only. `manifest.capture.frame_count` is hard-coded to `0`
(`src/jcheng_teleop/capture/provenance.py:286`), and `CaptureWriter.close()`
hashes exactly the five stream files (`capture/writer.py:208-217`).

The learning contract already states what it will consume
(`docs/DATA_COLLECTION.md:291`):

```text
observation.images.*  | camera frames with stamp_ns, frame_id, calibration_id
```

and `docs/DATA_COLLECTION.md:304-305`: "The capture declares its required
camera set; a missing required camera makes the episode invalid, not silently
black."

So the shape is agreed; only the implementation is missing. This proposal
defines the smallest version that satisfies that sentence and nothing more.

## 2. Scope and non-goals

In scope:

- two RGB camera streams (external and wrist) per capture;
- one index row per frame with acquisition stamp, frame id and calibration id;
- media files inside the capture package, covered by `SHA256SUMS`;
- a manifest `media` block declaring the required camera set;
- an operator-side tap that records frames; no device ownership change.

Out of scope:

- **depth frames.** The policy consumes RGB; depth is used by perception to
  compute object centers, and those arrive through the contract in
  `object-centric-handoff-v1`, not through the capture.
- camera discovery, driver start/stop, exposure or white-balance control;
- cross-host clock alignment beyond recording both stamps;
- video encoding, transcoding, thumbnails or playback;
- detections, tracks or labels in the capture;
- capture → `jcheng.dataset.v1` conversion (learning-owned, separate change);
- changing any existing stream row.

## 3. Boundary decision

`docs/DATA_COLLECTION.md:381-382` states: "Camera ingestion and timestamp
alignment are perception-owned; teleop records references and stamps, it does
not decode or re-encode video in M3." That sentence constrains the design and
admits two readings. Both are evaluated here.

### 3.1 Option A — references only

Teleop records a `frame_ref` (opaque URI or path) plus `stamp_ns`, `frame_id`
and `calibration_id`. It never stores pixels.

- Pro: literally matches the sentence above; capture packages stay small.
- Con: nothing in the ecosystem produces such references today. Perception
  publishes `CompressedImage` streams and detections, not frame files; a new
  perception-side recorder and a new reference topic would be required. That is
  more total work and moves a dataset prerequisite into a repository that does
  not own the capture.
- Con: a reference that points outside the sealed package cannot be covered by
  `SHA256SUMS`, so the dataset cannot prove which pixels were used.

### 3.2 Option B — store the encoded frames verbatim

The operator-side tap subscribes to the already-published `CompressedImage`
topics and stores the received bytes unchanged, with an index row.

- Pro: the package is self-contained and hash-sealed; a dataset export can
  prove exactly which frame was used.
- Pro: storing an already-encoded JPEG is neither decoding nor re-encoding, so
  the prohibition in `DATA_COLLECTION.md` is respected in substance.
- Pro: no new perception-side work; the capture owns its own evidence.
- Con: storage grows (see §8) and the capture package now contains pixels, so
  the `consent` block becomes meaningful rather than theoretical.

**Recommendation: Option B.** Option A is the fallback if the boundary review
reads `DATA_COLLECTION.md:381` as "teleop must never persist pixels". In that
case this proposal shrinks to the index rows plus a pointer, and the pixels
become a separate perception-owned artifact.

Either way the tap is **operator-side**, exactly like the input adapter
(`docs/INPUT.md`, ADR-002: operator devices stay outside the repository). It
does **not** start `realsense2_camera`, open `/dev/video*`, or own a device.

Consequences of the recommendation:

- `jcheng_teleop.capture` stays ROS-free and contains no `cv2`, `realsense2`,
  `sensor_msgs` or `rclpy` import. The byte sink is plain Python.
- The ROS node lives in `ros2_ws/src/jcheng_teleop_ros/` and only marshals
  messages into `MediaSink` calls. It needs `sensor_msgs` added to
  `package.xml:8-10`.
- `capability.yaml` stays `hardware_access: none`; `ros_domains` stays empty.
  Subscribing to an existing image topic is not a published capability, but the
  `capability.yaml` comment should state that explicitly.

## 4. Package layout

```text
<record_root>/<capture_id>/
├── input.jsonl
├── action.jsonl
├── command.jsonl
├── observation.jsonl
├── events.jsonl
├── media.jsonl                 # new — one row per frame, append-only
├── media/                      # new — raw encoded frames, never re-encoded
│   ├── external/000137.jpg
│   └── wrist/000137.jpg
├── manifest.json               # new "media" block
└── SHA256SUMS                  # now covers media.jsonl and media/
```

Note: `docs/DATA_COLLECTION.md:76` shows `<data-root>/captures/<capture_id>/`,
but the code writes `<record_root>/<capture_id>` (`writer.py:71`). This change
does not fix that documentation drift; it keeps the code layout.

`media.jsonl` row, schema `jcheng.teleop.media.v1`:

```json
{"schema":"jcheng.teleop.media.v1","capture_id":"cap-1","tick_id":42,
 "t_mono_ns":1234567890,"clock_id":"host_mono",
 "camera_id":"external","role":"external","seq":137,
 "stamp_ns":1234567000,"received_ns":1234567890,
 "frame_id":"camera_color_optical_frame","encoding":"jpeg",
 "width":640,"height":480,"bytes":41233,
 "sha256":"sha256:...","path":"media/external/000137.jpg",
 "calibration_id":"sha256:..."}
```

Rules:

1. `stamp_ns` is the acquisition stamp **copied from the message header**. It
   is never rewritten with the receive or write time. `received_ns` is the host
   receipt time; both are stored so a later clock study is possible.
2. `seq` is per-camera monotonic. It is the association key for the dataset
   adapter, not the filename.
3. `path` is relative to the capture root, built only from validated
   `camera_id` values, and must not contain `..`.
4. `sha256` is the hash of the stored bytes, so a per-file integrity check does
   not require the whole package.
5. `calibration_id` is copied from the capture metadata; a frame without one is
   invalid in a hardware capture.
6. Frames are stored **exactly as received**. No decode, no resize, no
   re-encode: the dataset adapter decodes, and re-encoding here would destroy
   the only evidence of what the camera actually produced.

## 5. Minimal change list

Ordered by dependency. "M" = must for the first valid capture, "S" = should in
the same change set.

| # | File | Change | Why | Size |
|---|---|---|---|---|
| 1 | `capture/writer.py:23-29` | add `"media": "media.jsonl"` to `STREAMS`; touch it at `:94-95` | one index stream with the same append semantics | M |
| 2 | `capture/writer.py:207-217` | `close()` also walks `media/` and appends every file to `files` with `stream: "media"` | a capture is sealed only if every byte is hashed | M |
| 3 | `capture/writer.py:253-259` | build `SHA256SUMS` from all files, not from `sorted(STREAMS.values())` | today media files would be silently unhashed | M |
| 4 | `capture/verify.py:86-88` | allow one media subdirectory: `media/<camera>/<file>` instead of requiring `file_path.parent == path` | **current verifier rejects every subdirectory entry** (`manifest path escapes the capture`); without this, a sealed capture with media is `invalid` | M |
| 5 | `capture/verify.py:19-25` | add the media stream to `_EXPECTED_SCHEMA`; add frame-continuity and frame-count checks | a media stream without a schema entry fails verification | M |
| 6 | `replay/anomaly.py:14-20` | add `"media"` to `EXPECTED_SCHEMA` | `anomaly.py:47-48` indexes it directly; a new stream raises `KeyError` and replay breaks | M |
| 7 | `capture/provenance.py:91` | add `cameras: tuple[CameraSpec, ...] = ()` next to `calibration_id` | declares the required set | M |
| 8 | `capture/provenance.py:94-195` | `validate()`: unique camera ids, role in `{external,wrist}`, `calibration_id` required when cameras exist, environment-class rules | makes "missing camera ⇒ invalid" enforceable | M |
| 9 | `capture/provenance.py:284-291` | write `capture.frame_count` and a `media` block from real counts instead of `"frame_count": 0` | today the field is a constant | M |
| 10 | new `capture/media.py` | `CameraSpec` (id, role, encoding, width, height, frame_id, calibration_id, required) and `MediaSink` with a bounded queue and one drain thread; `put()` returns a row or `False`; `close()` returns counts and hashes | keeps the capture core ROS-free and I/O off the caller | M |
| 11 | `capture/recorder.py:22-26` | add `MEDIA_SCHEMA = "jcheng.teleop.media.v1"` | schema constant lives with the other five | M |
| 12 | `capture/recorder.py:153-183` | add `record_frame(frame, now_ns, *, tick_id=None)` after `record_observation` | one call site for the tap | M |
| 13 | `capture/recorder.py:311-345` | pass per-camera counts into `to_manifest` | otherwise `frame_count` cannot be filled | M |
| 14 | new `ros2_ws/src/jcheng_teleop_ros/jcheng_teleop_ros/media_tap.py` | operator-side node: two `CompressedImage` subscriptions, best-effort depth 1, `record_root`/`capture_id` parameters; refuses to start without an open capture | the only ROS-coupled piece; no device access | M |
| 15 | `ros2_ws/src/jcheng_teleop_ros/package.xml:8-10` | add `sensor_msgs` | the tap needs it; the core does not | M |
| 16 | `capture/__init__.py` | export `CameraSpec`, `MediaSink` | explicit public surface | S |
| 17 | `cli.py:72-77` | `--camera id=role=...` (repeatable) or `--camera-config`; default = no cameras | mock CLI can record synthetic frames for tests | S |
| 18 | `tests/test_capture.py:246-248` | extend the exact file enumeration with `media.jsonl` and `media/` | the test asserts an exact file list and will fail otherwise | M |
| 19 | `tests/test_capture.py` (new cases) | seal with two synthetic streams; `SHA256SUMS` verifies; missing required camera faults; `..` camera id refused; row count equals file count | acceptance in code | M |
| 20 | `tests/test_replay.py:104-118` | include the media stream in `scan_streams` | otherwise replay coverage silently skips frames | M |
| 21 | `tests/test_no_hardware.py:45-71` | keep `cv2.VideoCapture`, `picamera`, `/dev/` in `FORBIDDEN`; add a positive test that the capture core imports no `cv2`/`realsense2`/`sensor_msgs` | the operator-side decision is enforced, not just documented | M |
| 22 | `docs/DATA_COLLECTION.md:23,83,177,247,291,304-307` | update the status row, the tree, and the `observation.images.*` mapping to the concrete `media.jsonl` row | keeps the doc true | S |

Not in this change set:

- existing stream rows are untouched, so the observation label gates and the
  input/action determinism tests stay valid;
- `jcheng.teleop.capture.v1` field meanings do not change and the manifest
  schema name does not change.

## 6. Backward compatibility

- **Additive only.** A capture without cameras seals as today, with
  `media.cameras: []`, `media.frames: 0` and an empty `media.jsonl`.
- The manifest schema string stays `jcheng.teleop.capture.v1`. This mirrors the
  `offline-artifact-contract-v1` rule: additive optional fields are allowed in
  v1; renaming a field, changing a hash rule or changing a unit is a v2 change.
- Readers that iterate the five known streams ignore `media.jsonl`. Readers
  that iterate `manifest.capture.files` see new entries; the `stream` field
  keeps them distinguishable.
- `verify_capture` becomes stricter (subdirectories allowed, frame count
  checked) but stays backward compatible for captures without media.

## 7. Acceptance

A capture is acceptable only if all of these hold:

1. Two-camera, 60 s mock capture seals; `SHA256SUMS` verifies from a clean
   shell; `verify_capture` reports `valid`.
2. `verify_capture` accepts `media/<camera>/<file>` entries; the current
   `manifest path escapes the capture` check must not fire.
3. `media.jsonl` row count equals the number of files under `media/`, and every
   row's `sha256` matches its file.
4. Declaring two cameras and recording one makes the seal `invalid`, not a
   silent black frame.
5. `stamp_ns` for a recorded frame equals the header stamp fed to the tap, not
   the write time.
6. Replay over a capture with media does not raise `KeyError` and reports the
   media stream in its scan.
7. The boundary test passes: no device/ROS import in the capture core.
8. A hardware capture without `calibration_id` refuses to record frames.

## 8. Risks

| Risk | Mitigation |
|---|---|
| Storage growth | 640×480 JPEG ≈ 45 KB and 640×400 ≈ 35 KB; two cameras at 12 fps for 60 s ≈ 65 MB; 30 episodes ≈ 2 GB. Declare a per-capture byte budget and fault the capture when exceeded, rather than filling the disk |
| Queue back-pressure | media rows are ordinary priority, so a full queue drops frames before stop/action rows; a drop increments `quality_flags` and makes the episode unusable for training |
| Two clocks | both stamps recorded; no conversion in capture; the dataset adapter documents its association tolerance |
| Privacy | frames can contain people; the existing `consent` block stays `human_present`/`consent_ref`; no redaction is added here |
| Frame/state skew | rows carry `tick_id` and both clocks; the association tolerance is a dataset-adapter decision, not a capture decision |
| Boundary interpretation | Option A fallback in §3.1 if the review rejects storing pixels |

## 9. Work estimate and order

| Step | Days | Note |
|---|---|---|
| 1-13 (writer, verify, replay, provenance, sink, recorder) | 2-3 | pure Python, no ROS; `verify.py` and `anomaly.py` are the easy-to-miss parts |
| 14-17 (tap, package.xml, CLI) | 1-2 | needs live topics, no hardware motion |
| 18-22 (tests + docs) | 1 | mostly fixtures |
| Total | 4-6 days | camera topics only; no robot motion |

This can run in parallel with P3 (motion chain) because it touches neither the
vendor bridge nor `ExecuteMotion`.

## 10. Related

- [Data collection and provenance](../DATA_COLLECTION.md)
- [Architecture](../ARCHITECTURE.md) — capture package, dataset adapter
- [Input adapters](../INPUT.md) — operator-side device precedent
- `jcheng-interfaces/docs/proposals/object-centric-handoff-v1.md` — the contract
  that consumes these frames
- [M7 plan](../M7_PLAN.md) — the training/deployment path this unblocks

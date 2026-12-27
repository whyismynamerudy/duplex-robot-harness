# RoboParty direct JSON baseline reconstruction

This research setup uses a Mac for the policy and a Linux GPU host (called Eagle below) for simulated motion. The benchmark runs independently of the browser demo. Live modes require authorized access to an undocumented external service, transmit simulation data and use account quota. No credentials belong in this repository.

## Host configuration

- On the Mac, set `DUPLEX_HOST` to your SSH destination or put it on one line in the ignored file `.local/ssh-host` inside this directory.
- On Linux, stage the contents of this directory under `~/projects/duplex-robot-harness`. Create logs, tmp and results directories. Stage the upstream checkouts at the revisions below and link adapter as dojo/XPolicyLab/policy/RUARepro. The environment snapshot and simulator patch document the tested setup. This is not a standalone Isaac Sim installer.
- In the Linux project's ignored `.local/sim-env.sh`, export `DUPLEX_SIM_ROOT` pointing to the parent of the Isaac Sim Python environment (`env`) and Isaac Lab checkout (`lab`). Review the [NVIDIA license](https://docs.omniverse.nvidia.com/platform/latest/common/NVIDIA_Omniverse_License_Agreement.html) and only export `OMNI_KIT_ACCEPT_EULA=YES` there if you have accepted it.
- Run `bash mac-setup.sh` from this directory on Apple silicon. Test the bridge offline with `PYTHONPATH=.mac/rua .mac/.venv/bin/python -m unittest test_mac_link`. The source frame must still be fresh on the first motion tick. After that, the Mac checks lease validity on each tick using current observations, action timeout and stop signals.


## Provenance

- [RoboParty](https://github.com/Roboparty/skydive-RUA) supplies the unchanged Python policy, direct action profile, media worker and [published episode records](https://github.com/Roboparty/skydive-RUA/tree/main/docs/robodojo). The original executor was not included. Published summary numbers in this folder are recomputed from those records only.
- [RoboDojo](https://github.com/RoboDojo-Benchmark/RoboDojo) supplies general_pickup and XPolicyLab. [HexaFuture](https://github.com/HexaFuture/SkyRUA) supplies ARX X5 kinematics, projection and motion primitives for our replacement executor. See results/revisions.txt for pins. The direct loop does not use HexaFuture's web coding interface.
- [Asset revision](https://huggingface.co/datasets/RoboDojo-Benchmark/RoboDojo/tree/7289160159f99f9a65d3dc56921b053e14676326/Assets) contains 15,018 files totalling 41,312,024,836 bytes. The six layouts and a subset of 211 files totalling 1,646,284,749 bytes including those layouts were staged on Eagle. File sizes and layout matches passed. The first layout rendered successfully with all three cameras. See results/layouts.sha256.

## Checks on Eagle

From the working directory run `source activate.sh`, then `rua doctor`, `python adapter/check.py`, and `bash server-check.sh`. The fixture sends three synthetic camera images through the original direct JSON policy using scripted left, open and done decisions. It checks receipts and the joint command interface. The separate upstream MuJoCo test uses a local colour policy to press two pads. Neither measures Skydive pickup performance.

## Existing simulator route on Eagle

The default launcher targets the existing Isaac Sim 6.0 Python 3.12 environment. Run `bash baseline.sh --preflight` from the Eagle project. This checks the interpreter, adapter imports and six layouts without starting Kit. The original 5.1 dependency check remains available via `DUPLEX_SIM=5.1`.

The isolated dojo6 tree comes from the pinned RoboDojo archive with sim6.patch applied and symlinks to the project's Assets and XPolicyLab. The patch adapts PhysX configuration, Warp tensor access, quaternion ordering and joint targets. It defers cuRobo import and disables the optional planner for joint-target execution. Both conditions must use the same simulator build, configuration and joint executor. This comparison differs from the published Isaac Sim 5.1 setup. The second live trial exercised grasping and passed RoboDojo scoring on layout 0.

Kit uses kit-runtime as its portable root. Initial startup attempts wrote automatic Kit cache and log files in the shared installation before that isolation was enabled. The project supplies isaacsim-test 6.0.0.0 in sim6-test, Python dependencies in sim6-packages and a bin/ffmpeg link to the imageio-ffmpeg binary. Source paths are in sim6-env.sh.

## Offline simulation check

From the Eagle project, run `bash launch-check.sh` and monitor `tail -f logs/scene.log` in a separate shell. The duplex-scene tmux job disables live access, checks the three 640 × 480 RGB frames and sends four holds. A scripted callback selects the left arm, requests a 10 mm rise, then ends the episode. Verify SCENE_CHECK_PASS for each layout and inspect OFFLINE_MOTION for measured displacement in mm. The endpoint comes from arm joint feedback and forward kinematics. Frames and policy traces are under results/scene-check/<layout>/. The check ends deliberately without picking up an object. Ignore RoboDojo’s failed pickup counters for these checks.

On 2026-12-26 all six layouts passed the scripted check on Isaac Sim 6.0.0.0. The measured rise was 9.92–9.95 mm. Run `python3 verify-scene.py evidence/scene-check.txt` on this snapshot to verify the extracted [run log](evidence/scene-check.txt). The full Eagle log is logs/scene-111604.log. Each layout logged a PhysX kinematic-body stage ID error and a USD stage open/close error. The simulator continued and finished. Contact, grasping and reward accuracy remain unverified.

## Split Mac and Eagle run

On Dec 26 the Mac opened one live Skydive session using its local login. Eagle replayed the three layout 0 views over SSH. Skydive selected the requested left arm and Eagle acknowledged it with motion disabled. This checks command delivery only. It cannot establish visual understanding or pickup performance.

The pinned RoboParty client reports Linux on every non-Windows host. The service rejected Linux. On Apple silicon, `bash mac-setup.sh` builds the native Go worker, installs Python dependencies and patches the project-local copy to identify Darwin as macOS. It requires ffmpeg with libx264, uv, Python 3.10+ and SSH access to the staged Eagle checkout. The Mac holds the only credentials used for this route. The reverse SSH forward connects two private Unix sockets. Eagle sends JPEG views, arm status, task and feedback. Mac runs the direct policy and returns commands. Eagle verifies the motion lease each tick. Network round trips add latency and the policy capture timestamp excludes transit. For comparisons, use Eagle's frame-to-execution measurement and the same transport in both conditions. No spatial memory is enabled for the baseline.

From this directory on the Mac, invoke `.mac/.venv/bin/python mac-client.py MODE` with one of the following modes.

- `offline-check` replays saved images and returns a scripted arm selection.
- `sim-check` runs layout 0 on Eagle with a scripted 10 mm rise. See Eagle’s logs/mac-scene.log.
- `live-check` uses account quota for a stationary one-command replay.
- `live-pickup` uses account quota for a single simulated pickup attempt. Review logs/mac-pickup.log and results/live/<run_id>/episode.json on Eagle. Mac journals are in .mac/runs/<run_id>/. Live modes send simulated views and task information to the external service.

The adapter sets the reported 1,500-step budget instead of the current 200-step default. It submits three RGB images every controller step by default, limits XY travel to 120 mm and uses the original JSON action vocabulary. It keeps moving or holding during decisions. Official reward checks stay with RoboDojo. Target displacement is read separately for reporting. The full Isaac Sim path, camera calibration, timing, prompt, prediction behavior and launch script still require live validation. This is a reconstruction. Use this same executor for both arms of the comparison.

## First autonomous pickup, 2026-12-26

Layout 0, seed 0, mint green scissors, spatial memory off. RoboDojo [scored a failure](evidence/pickup-001/_result.json). Final lift was effectively zero against a 100 mm goal. In 15.14 wall seconds the simulator advanced 70 steps including 45 holds. The right arm moved over the table and descended. There was no gripper-close command.

The local policy journal shows ticket 11 expired under the 1.8 s source-frame age limit. The client requested a reconnect and the single-session setting stopped it. Keep this failure in the record. The second attempt below restores the default reconnect limit. The 25 fps recordings show simulator time, faster than wall time.

Eagle artifacts are under `~/projects/duplex-robot-harness/results/live/55e66a9e33a74dae8711f10a66bdf3d6` and `dojo6/eval_result/RoboDojo/general_pickup/RUARepro/arx_x5/0_baseline/baseline_20261226T174748Z_16771` within the same project.

## Second autonomous pickup, 2026-12-26

Same layout, seed, direct policy and 1.8 s observation age limit. Spatial memory remained off. The live-pickup launcher now inherits RoboParty’s default of two reconnects. Diagnostic checks keep retries disabled. One source timeout at 17.25 s triggered a successful reconnect at 17.76 s. The episode continued and [RoboDojo scored a pass](evidence/pickup-002/_result.json) at 100.845 mm final lift in 79.76 wall seconds. The [episode record](evidence/pickup-002/episode.json) contains 371 steps, 226 holds and 49 dispatched actions. Of these, 30 completed, 18 were cancelled and the simulator ended during the final lift before its receipt. The three 25 fps replays run for 15.6 s in simulator time. This is one successful retry on the same layout, insufficient to establish a success rate across layouts.

Eagle run directories within the project are `results/live/3594af58db3b4547be350b2d3a79e947` and `dojo6/eval_result/RoboDojo/general_pickup/RUARepro/arx_x5/0_baseline/baseline_20261226T174935Z_18236`.

## Six-layout baseline, Dec 26, 2026

[Full report](evidence/six-001/README.md) · [Results CSV](evidence/six-001/episodes.csv) · [Official scores](evidence/six-001/_result.json)

Run `.mac/.venv/bin/python mac-client.py live-six` from this directory for six live episodes using account quota. The Mac must remain connected. Eagle needs batch-eagle.sh in the staged project alongside baseline.sh. Monitor the printed log path or the duplex-six tmux session. Each episode starts a fresh Mac policy. To recompute the recorded numbers offline, run `python3 summarize-six.py evidence/six-001`.

## Direct baseline rerun

The [current bridge rerun](evidence/six-003/README.md) scored 1/6. Two trials exhausted the connection budget. The [earlier interrupted batch](evidence/six-002/_result.json) contains only five scored layouts. It and the [standalone scissors pilot](evidence/pickup-003/_result.json) are excluded from both complete batches.

## Offline timing probe

Stage offline-timing.sh and the current adapter on Linux. Run `.mac/.venv/bin/python mac-client.py offline-timing` on the Mac. The duplex-timing tmux session uses Isaac Sim layout 0, the SSH bridge, three cameras, local scripted arm moves and RUA streaming logic. No Skydive session is opened. The stand-in approximates media handoff with a 100 ms timer. Delays of 467, 688, 878 and 965 ms are repeated four times, followed by 1200, 1400 and 1900 ms probes. The last probe intentionally exceeds the 1800 ms lifetime. The simulator check confirms command execution and shutdown, not a pickup or acceptance of every response.

Use `python3 timing-report.py .mac/runs/<session>/events.jsonl` to measure the gap between panels presenting distinct simulation ticks. Repeated panels for the same tick are excluded. [Measurements](results/offline-timing.txt) list the earlier scissors trial, the GPU-contended scissors trial and two offline probes in order. The first probe ended with a single-move displacement assertion after the journal closed. The second used a dedicated multi-move completion check. Both produced the same decision counts. The comparison mixes live and scripted inputs and cannot isolate GPU effects.

For complete live batches, save the Mac console log and run `python3 collect-six.py LOG OUTPUT` to retrieve six episodes and compute the summary. Add `--videos` to retrieve replays. The collector refuses incomplete batches.

## Camera delivery comparison

The simulator already reads all three cameras on every step. Earlier runs forwarded one in four observations. The adapter now forwards every observation without changing resolution, the 1.8 s freshness check, or the motion lease. Set `DUPLEX_CAMERA_STRIDE=4` in the simulator process environment to reproduce the previous cadence. The same synchronous SSH link carries observations and commands, so sending more frames can also increase control-step time.

[Offline results](results/camera-stride.txt) list the two earlier probes followed by two reruns on the scissors layout. Median time between distinct simulation ticks displayed by the policy fell from 785/813 ms to 216/216 ms. The 90th percentile fell from 939/935 ms to 285/273 ms. Both reruns completed all scripted responses through 1200 ms. One 1400 ms command expired before motion started. Both 1900 ms probes timed out as intended. The 467 ms counts include a final scripted finish. No live service was called. These are timing tests with a 100 ms simulated media handoff, not evidence of improved pickup success.

On the simulator host run `source activate.sh` and `python -m unittest test_camera_stride test_mac_link` for cadence and motion lease tests.

## Spatial memory prototype (offline only)

Run `.mac/.venv/bin/python mac-client.py offline-spatial` from this directory after updating the simulator host's adapter and offline-timing.sh. The simulator Python environment needs NumPy and OpenCV (tested with 4.13). The Mac uses the scripted timing backend. No Skydive session is created. The normal baseline has memory off.

The first valid move_xy identifies a landmark in the fixed head camera. [SpatialMemory](adapter/spatial.py) keeps a bounded buffer of original observations, timestamps and source ticks. It takes a 37 × 37 patch from the exact observation selected by the policy. It searches near the last observation with normalized correlation and a color check. Two consecutive matches are required. A stale, hidden or ambiguous landmark stays in memory as a historical pixel location with an age. Coordinates are head-camera pixels and deltas from the first mark. A match is evidence about a patch, not proof of object identity. No target coordinates, object poses or rewards enter this path.

The selected arm also retains the tool height at an inferred grasp. Opening or losing the grasp clears that reference. The policy receives signed tool travel in millimeters with a reminder to verify the object. The gripper can slip or grasp the wrong object. Only the independent evaluator scores lift. Grasp height and release were tested with synthetic feedback. The scripted integration test exercised the landmark path without picking anything up.

### Evidence and limitations

- Run `python -m unittest test_spatial test_camera_stride test_mac_link` in the host simulator Python environment.
- Run `python replay-spatial.py VIDEO_DIRECTORY results/replay-clicks.json` with the six original RoboDojo head videos. The first move_xy pixels come from the original agent logs. Recorded video can include extra render frames, so the click tick approximates the video frame index. The replay uses no success labels. Each controlled probe also hides the patch and then translates the entire source image by (−31, +17) pixels. It checks that hidden locations are withheld and a translated patch is confirmed on the second observation.
- [Replay output](results/spatial-replay.jsonl) shows all six controlled probes passed. During manipulation the detector reported a match in 118 of 2,405 post-mark frames (4.9%). This measures availability. No per-frame identity labels were available for accuracy. The gripper often covers the patch. Rotation, scale, lighting and moving backgrounds can also break a fixed template.
- In the [offline bridge probe](results/spatial-timing.txt), the fixture selected the right arm and replayed the first scissors click (492, 213) in place of a vertical command. Frame 4 was marked at tick 8 and confirmed at tick 10. The policy input included the mark in its state text. The median and p90 gaps between fresh views were 259 and 296 ms. One forecast and one queued command expired and the intentional 1.9 s delay timed out. The script does not reason about the hints. These checks establish plumbing, not a change in pickup performance.

Before spending live quota, test reacquisition against labeled visible frames, especially when the gripper moves away. A wrist-camera observation could verify what the head camera can no longer see.

## Offline 3D pickup experiment

This separate RGB-D experiment starts with layout zero. It adds simulator depth to
the three calibrated RGB cameras. The live RGB baseline stays unchanged.
The fixture contains only the dispatched motion parameters and tick numbers
from a successful scissors pickup. No model runs during capture or scoring.

On the provisioned Isaac Sim 6 Linux host, start in the baseline directory
with the existing project license configuration. Use a separate run for each
condition. Check the logs for RGBD_DONE and take the directory from RGBD_CAPTURE.

```sh
bash rgbd.sh pickup
bash rgbd.sh miss
source sim6-env.sh
"$sim6/bin/python" -m unittest discover
"$sim6/bin/python" score_rgbd.py results/rgbd/<run-id>
```

The launcher copies the simulator code into a temporary tree with depth enabled.
Allow about 1.3 GB per capture. Each numbered NPZ stores RGB, optical-axis
depth in metres, intrinsics and camera-to-world transforms for that tick.
The recorder writes independent simulator object positions to truth.json.
The tracker never receives those labels. The scorer writes tracks.json,
checks inline hints against replay when available, then reads truth.json.

### Original tracker at c752e65

The first move_xy marks the head image at tick 20, dispatched at tick 22.
The gripper obscures that pixel, so initialization searches within 12 pixels
for a colored surface 2–45 mm above the known tabletop. Subsequent observations
match chroma within 95 mm of the last world position. Each camera contributes
one median point. Disagreement over 60 mm in space or 20 mm vertically
suppresses the estimate. The track remembers its last position through gaps
and expires after ten ticks without an update. A new mark is then required.
Lift is the change in visible surface height. Rotation can move that surface
relative to the object's origin. Similar colors, thin surfaces, bad depth and
calibration drift can also produce errors. This tracks one mark per episode.

### Initial validation on Isaac Sim 6

| Script | Observed ticks | Final estimate | Simulator rise | Mean absolute error on observed ticks |
| --- | ---: | ---: | ---: | ---: |
| Pickup, head only | 154/171 | 115.13 mm | 112.53 mm | 0.50 mm |
| Pickup, all cameras | 158/171 | 115.86 mm | 112.53 mm | 0.66 mm |
| Skip final close, all cameras | 165/172 | −0.19 mm | 0.00 mm | 0.32 mm |

The negative control keeps the lift commands and omits the final close.
The successful script ends on the simulator's success tick. The miss runs
until the script finishes. Errors include stationary ticks and exclude unknowns.
In a separate replay masking the head camera on ticks 155–164, the right
wrist supplied all ten estimates with 0.94 mm mean absolute error on the pickup.
Head-only expired when the feed returned. The normal pickup had 143 fused ticks,
four wrist-only ticks and 13 unknowns. This example informed the tracker design.
Test on held-out objects before interpreting these numbers as general accuracy.
The scripted policy ignores hints, so this experiment cannot measure whether
they improve autonomous task success.

A second pickup with tracking inside the simulator loop produced 162/171
observations and a final estimate of 115.81 mm against 112.53 mm. Each
inline report matched rescoring that same capture. Coverage varied between
captures even though the simulator reported the same final lift.

### Five held-out layouts

Run this in the provisioned Linux baseline directory. Allow about 14 GB.
The launcher skips the scissors scene and records layouts 1–5. Set RUN to
the parent directory of the five numbered RGBD_CAPTURE directories.

```sh
bash rgbd.sh heldout
source sim6-env.sh
RUN=results/rgbd/YOUR_RUN_ID
for i in 1 2 3 4 5; do "$sim6/bin/python" score_rgbd.py "$RUN/$i" || exit 1; done
"$sim6/bin/python" summarize_rgbd.py "$RUN"
```

Each layout fixture contains dispatch tick, source tick, action, pixel and
millimetres from the original six-001 trace. Commands run sequentially at or
after dispatch. Mid-motion lease cancellations cannot be reconstructed from
these traces. Replayed trajectories differ from the live ones. For example,
the second car stayed on the table here despite passing in the live run.
All comparisons use fresh Isaac positions. The script ignores hints.

The first move_xy sets the only mark. A failed mark counts as unknown for
the full scoring interval, from dispatch through the last observation.
Coverage counts non-null estimates, including drift. False highs count ticks
at or above 100 mm when the object origin rose less than 100 mm from the
source frame. This checks one component of pickup success. The maximum
horizontal offset compares the tracked surface with the object origin, so
object size and orientation contribute. For the outage test we mask the head
for ten ticks from the first scripted upward move after the first close,
even if the gripper has since opened. The scissors control retains tick 155.

[Held-out results](results/heldout-rgbd.json) for the first offline batch
show estimates on 437/2,048 ticks with all cameras versus 139/2,048 with
head only. No layout had a final estimate. On the shovel, two estimates
exceeded 100 mm despite an actual peak of 83.31 mm. The seashell track
drifted up to 236 mm horizontally from the target origin and expired before
a 105.54 mm lift. The clock's click neighborhood was entirely above the
45 mm initialization limit. Keep these hints advisory until the tracker
can reacquire the right object and handle taller targets.

### Segmented RGB-D replay

Run from the provisioned Linux project root with NumPy and OpenCV in the
simulator environment. Use a fresh output directory for each run.

```sh
bash replay_rgbd.sh results/rgbd/YOUR_RUN_ID results/rgbd/new-replay
```

The wrapper links the input frames, commands and evaluator truth into the
new folder. It leaves old inline hints and scores alone. No simulator or
model starts. The same command accepts a single scissors capture. Keep the
original input folders while using the links.

The updated tracker uses the marked patch to seed an RGB-D segmentation.
It filters dark fingers and the tabletop, without imposing a maximum object
height. It splits connected regions at depth jumps over 12 mm, ranks them by
support and distance and withholds ambiguous matches. The appearance reference
stays fixed. The search allows up to 60 mm of sideways displacement after a
gap. After ten missing ticks, two consecutive candidates within 25 mm of each
other are required to resume. These are heuristics for this simulator.
Long displacements, dark objects and similar adjacent objects remain difficult.

[Updated scores](results/segmented-rgbd.json) use the same recordings as the
[original scores](results/heldout-rgbd.json). We adjusted the lateral gate
after inspecting drift on these recordings, so these are development results.
The 10 mm tolerance is a diagnostic chosen for this analysis. Both columns
count all ticks from first dispatch, including unknowns.

| Layout | Estimate available | Within 10 mm of Isaac | Returns after ≥10 unknowns |
| --- | ---: | ---: | ---: |
| Shovel | 61/67 | 42/67 | 0 |
| Seashell | 271/310 | 270/310 | 2 |
| Car 1 | 526/573 | 485/573 | 2 |
| Car 2 | 503/530 | 437/530 | 1 |
| Clock | 379/568 | 9/568 | 4 |
| Combined | 1,740/2,048 | 1,243/2,048 | 9 |
| Original combined | 437/2,048 | 358/2,048 | 0 |

A return means the tracker reported a point again. Identity is unverified.
On ticks with estimates, mean absolute error rose from 4.6 to 10.7 mm as
coverage expanded. The rotating clock alone averaged 30.17 mm. The shovel
ended in camera disagreement. The seashell finished at 80.92 mm estimated
versus 105.54 mm measured, missing the only 100 mm crossing in these five.
The scissors controls ended at 115.08 mm for pickup and 0.05 mm for the miss
versus 112.53 and 0 mm. During pickup the surface estimate crossed 100 mm
before the object origin did on 24 ticks. Keep lift advisory. A surface can
move vertically with object rotation, even without a corresponding change in
the object's center height.

### Rotation-aware pose experiment

[PoseTrack](adapter/pose.py) estimates rotation relative to the first marked
head frame and the world position of an approximate interior point. The
reference is a segmented patch, with no CAD model or object labels. Its
horizontal anchor is the patch median. Vertical position starts halfway
between the table and the patch's 95th-percentile height, assuming a resting
object. This anchor can be offset from the object's actual origin.

On every accepted surface observation, combine the supporting camera
segments and sample a 3 mm voxel grid. Trimmed iterative closest points
aligns the fixed reference to the observations using a previous-pose start
and a recentered start. Each iteration solves a rigid least-squares fit with
proper rotation. Reject fits with weak support, nearly collinear matches,
large residuals or an anchor too far from the tracked surface. A small
residual alone cannot disambiguate a symmetric shape or a partial view.

The offline policy still receives surface hints during capture. Scoring
runs the pose estimator causally after capture and checks that its underlying
surface estimates match those hints. It writes pose_tracks.json before
opening Isaac positions and orientation labels. Rotations in predictions
are XYZW relative to the marked frame in world axes. Labels use Isaac WXYZ.
Angular error is the shortest rotation between estimated and measured
relative rotations. Neither estimator receives labels or layout parameters.

On a provisioned Eagle checkout, run the following commands with RUN set
to the parent of the four RGBD_CAPTURE paths. Requires SciPy, OpenCV and
NumPy in the simulator environment.

```sh
bash rgbd.sh fresh
source sim6-env.sh
RUN=results/rgbd/YOUR_RUN_ID
for i in 0 1 2 5; do "$sim6/bin/python" score_pose.py "$RUN/$i" || exit 1; done
"$sim6/bin/python" -m unittest discover
```

[Fresh layouts](fresh_layouts.py) perturb the original target by 3–9 mm
per horizontal axis and 6–18 degrees of yaw. They reuse object assets,
distractors, cameras, and command traces. The clock trace includes commands
before tick 180 to focus on the initial tip and roll. The launcher overrides
the seed directory only in the temporary simulator copy. These are custom
scene variants and do not count as official benchmark trials.

[First fresh-scene results](results/fresh-pose.json) compare mean absolute
lift error only on ticks where both methods returned an estimate.

| Target | Paired ticks | Surface mm | Rigid mm | Mean angular error |
| --- | ---: | ---: | ---: | ---: |
| Scissors | 115/171 | 0.62 | 0.74 | 3.57° |
| Shovel | 61/67 | 11.52 | 6.35 | 1.28° |
| Seashell | 293/320 | 5.21 | 5.77 | 63.72° |
| Clock | 22/144 | 14.62 | 7.00 | 77.34° |

Across 491 paired ticks, lift error averaged about 5.34 mm for the surface
and 4.72 mm for the rigid fit. Falling back to the surface on the 68 extra
ticks available gives about 5.04 mm across 559 ticks versus 5.58 mm for
surface alone. Neither method reported a lift for the remaining 143 ticks.

The clock fit drifted while the object was still near its initial orientation.
It returned no pose on any of the 95 ticks with at least 15° of actual rotation.
The seashell turned nearly 169° and the visible patch did not reliably identify
orientation. Do not use these results as evidence of dependable pose recovery
or of better autonomous pickup success. Keep the estimator experimental.

### Persistent multi-view geometry

[MapTrack](adapter/object_map.py) maintains one map per marked object during
offline replay. Camera points are transformed back to the object's original
axes about the estimated anchor. The map stores up to 4,096 cells at 3 mm
resolution. Each cell records local XYZ, observation count, last update tick
and camera bits (head 1, left wrist 2, right wrist 4). Only fits supported
by at least two cameras with residual at most 5 mm can write. A new cell
needs evidence on two distinct accepted ticks at most three ticks apart.
A single source can contribute a cell within a multi-camera fit.

The original patch remains available. The tracker also fits visible points
into the accumulated geometry, compares both fits against the map and
penalizes abrupt turns. The current estimate is produced before integrating
the current observations. Rejected fits leave memory intact. The map persists
through occlusions and can be saved and reloaded with ObjectMap.load.
The snapshot stores confirmed geometry only. It does not restore pending
votes, a motion history or an automatic identity match across episodes.

Run from the provisioned Linux project directory using the four recording
folders from the pose experiment. Each replay starts empty and writes
mapping/object_map.npz, mapping/map_tracks.json and mapping/map_metrics.json
under the recording folder. Simulator labels are read only after prediction.

```sh
source sim6-env.sh
export OPENBLAS_NUM_THREADS=1
RUN=results/rgbd/YOUR_RUN_ID
for i in 0 1 2 5; do "$sim6/bin/python" score_map.py "$RUN/$i" || exit 1; done
"$sim6/bin/python" -m unittest discover
```

[Results](results/object-maps.json) reuse the four earlier recordings.
The original one-patch estimator returned 491/702 poses. The new matcher
with a frozen map returned 529, and enabling writes returned 532. On the
529 ticks shared by the frozen and updating variants, angular error averaged
37.2° and 26.0° respectively. Mean lift error increased from 4.89 to 6.24 mm.
These figures weight each paired tick equally. The new matcher accounts
for most of the increase in availability.

| Object | Frozen / updating rotation error on common ticks | Initial / final cells | Cells seen by multiple cameras |
| --- | ---: | ---: | ---: |
| Scissors | 6.05° / 7.77° | 306 / 541 | 345 |
| Shovel | 1.05° / 1.33° | 648 / 3,002 | 2,261 |
| Seashell | 64.77° / 43.37° | 88 / 595 | 309 |
| Clock | 4.18° / 2.86° | 485 / 646 | 140 |

The seashell accounts for most of the angular improvement. Neither map
variant recovered a pose during the clock's 95 ticks beyond 15° of rotation.
A growing map can absorb registration errors. Cell count measures stored
geometry, not reconstruction accuracy. This experiment stays offline.

### Independent rotation and lift replay

[SplitTrack](adapter/split.py) uses MapTrack for orientation. Lift uses only
the original marked depth patch and the accepted segments in the current
frame. For each camera, compare world heights at the 10th, 25th, 50th, 75th
and 90th percentiles with the same percentiles of the reference patch. Take
the median of the differences across all cameras and percentiles. Each camera
contributes five values regardless of point density. A failed rigid fit leaves
the lift channel available. Rejected segments and missing views give unknown
lift. Both channels still depend on segmentation. A rotating object can
change the visible height distribution without moving its center.

In the offline output, lift_mm is the independent vertical displacement,
surface_mm is the old surface reading for diagnostics, and rotation_xyzw
is relative to the mark. The underlying map still uses a rigid transform
internally to register observations. Its translation does not feed the
vertical estimator, and the independent estimate does not affect registration.

Run in the baseline directory on Eagle with a recorded scene folder containing
commands.json, numbered RGB-D frames and truth.json. Orientation labels are
optional. The scorer writes split/tracks.json and split/metrics.json.

```sh
source sim6-env.sh
export OPENBLAS_NUM_THREADS=1
"$sim6/bin/python" score_split.py results/rgbd/YOUR_RUN_ID/1
"$sim6/bin/python" -m unittest discover
```

[The scorer](score_split.py) reruns both estimators before opening labels.
It checks exact quaternion equality including missing rotations and identical
lift availability at every tick. The map_pose group covers only successful
rigid fits. The with_surface_fallback group also includes ticks where the
previous tracker could only supply surface rise. The latter is the main
comparison. Errors are mean absolute lift errors in mm. Threshold arrays
list previous then independent counts on observable ticks at 100 mm.

[Offline results](results/split-lift.json) reuse the four pose variants
and five earlier layouts. Rotation outputs and availability matched on
all 2,750 ticks. Earlier layouts have no orientation labels, so equality
does not establish angular accuracy. Mean absolute lift error on the 559
observable variant ticks decreased from 6.13 to 5.16 mm. On the original
1,740 observable ticks it increased from 10.12 to 10.61 mm. Both seashell
replays improved, while both shovel replays and the two cars got worse.
The independent channel still reported 24 premature threshold ticks on
scissors and missed the original seashell crossing on one tick. The
split tracker remains an offline option, with no change to live behavior.

### Lift from the reconstructed center

[CenterTrack](adapter/center.py) reads the persistent object map before
integrating the current observation. In the original coordinate frame it
takes the midpoint of the 5th and 95th percentile bounds along each axis.
It sets the lower vertical bound to the known tabletop because the initial
object is assumed to rest there. Each occupied voxel contributes once.
This approximates the center of the observed geometry. Missing parts and
an offset simulator origin can both contribute to position error.

The tracker transforms that point with the current rigid fit and subtracts
the same point's original height. Revising the reference point alone cannot
produce lift on a stationary object. Previous depth-only lift remains
available as depth_lift_mm and is the fallback when geometry or pose is
unavailable. Without accepted observations the result remains unknown.
This is an experimental offline estimator and leaves the live policy alone.

Replay a recorded scene after running the split scorer in the same folder.

```sh
source sim6-env.sh
export OPENBLAS_NUM_THREADS=1
SCENE=results/rgbd/YOUR_RUN_ID/1
"$sim6/bin/python" score_split.py "$SCENE"
"$sim6/bin/python" score_center.py "$SCENE"
"$sim6/bin/python" -m unittest discover
```

[The scorer](score_center.py) writes center/tracks.json before reading
labels. It verifies identical rotation, independent depth estimates, and
lift availability against the prior split run. It also transforms the
old fixed anchor through the very same pose as a control. Both rigid
methods use independent depth shift on fallback ticks. Only ticks with
a valid center contribute to the 3D distance comparison. Threshold counts
use available ticks and a 100 mm target.

[Nine offline replays](results/center.json) produced 2,016 center estimates,
283 depth fallbacks and 451 unknowns. Across the 2,299 observable ticks,
mean absolute lift error was 9.29 mm with depth only, 9.17 mm with the
fixed anchor and 8.48 mm with the reconstructed center. The mean 3D
distance to Isaac's origin fell from 34.81 to 27.07 mm on the 2,016
paired poses. These means weight ticks equally, so longer runs count more.

The main improvement came from the cars. On the four pose variants, depth
alone still did slightly better (5.16 versus 5.36 mm). The center method
produced 25 premature threshold ticks on scissors versus 24 for depth,
and both missed one seashell threshold tick. These reused recordings
measure tracking only. They do not establish improved autonomous pickup.

### Confidence-aware lift fusion

[FusionTrack](adapter/fusion.py) weights independent depth shift and map
center lift by inverse squared error scales. Depth loses weight when the
height profile changes, cameras disagree or only one camera has support.
Map weight decreases with registration residual and sparse multi-camera
voxel support. Support is read before the current frame updates the map.
These scales are heuristics. The two channels share segmentation errors.

The reported lift stays separate from the 100 mm decision. The margin is
the weighted mean of the two scales plus half the gap between estimates,
with a 3 mm minimum. With depth alone it uses the depth scale and the
same minimum. A confirmation requires lift minus margin to reach 100 mm.
Missing evidence produces an unknown verdict. The margin is uncalibrated
and should not be used as a safety guarantee.

Run after the center scorer on the provisioned Linux host. Outputs are
fusion/tracks.json and fusion/metrics.json in each capture folder.

```sh
source sim6-env.sh
OPENBLAS_NUM_THREADS=1 "$sim6/bin/python" score_fusion.py results/rgbd/YOUR_RUN_ID/1
"$sim6/bin/python" -m unittest discover
```

[Paired results](results/fusion.json) reuse four pose variants and five
original recordings. The scorer checks rotation, input estimates and
availability on each tick. Mean absolute lift errors in mm are weighted
by observed ticks. All methods use depth alone on the 283 ticks without
a center estimate and abstain on the same 451 unknown ticks.

| Recordings | Observed | Depth | Center | Weighted | Equal |
| --- | ---: | ---: | ---: | ---: | ---: |
| Pose variants | 559 | 5.16 | 5.36 | 5.36 | 5.24 |
| Original layouts | 1,740 | 10.61 | 9.48 | 8.85 | 8.29 |
| Combined | 2,299 | 9.29 | 8.48 | 8.00 | 7.55 |

Both blends crossed early on 24 ticks in one scissors episode. Applying
the margin to the weighted estimate removed all 24. A follow-up comparison
applied that same margin to the equal blend with identical verdict counts.
Only two ticks actually reached the target. Both guarded methods confirmed
the scissors and missed the seashell, just as both raw blends did on those
two ticks. Test the equal blend and margin on new pickups before relying
on them. No live policy behavior changed.

### Fresh pickup validation with an equal blend

[EqualFusionTrack](adapter/fusion.py) gives depth shift and reconstructed
center lift equal weight when both are available. It keeps the previous
uncertainty margin, including the disagreement penalty. On depth-only
frames it uses that single estimate. An unknown estimate never confirms.
The decision rule is estimated rise minus margin at least 100 mm. The
margin is a heuristic. Shared bias can affect both inputs at once.

On the provisioned Linux host, use a new simulator run and set RUN to the
parent of the numbered RGBD_CAPTURE directories.

```sh
bash rgbd.sh validate
source sim6-env.sh
RUN=results/rgbd/YOUR_RUN_ID
for i in 0 1 2 3 4; do "$sim6/bin/python" score_pickups.py "$RUN/$i" || exit 1; done
"$sim6/bin/python" -m unittest discover
```

[Five new variants](fresh_layouts.py) use known assets and commands with
new starting translations and yaw. The third skips the final close. The
simulator runs the tracker inline, and a scripted policy ignores the hints.
To retain the final 20 hold ticks, only the temporary simulator copy raises
the automatic success threshold to 500 mm. Ignore its task pass flags.
[The evaluator](score_pickups.py) replays the RGB-D frames, checks predictions
against the inline hints, then measures actual object-origin rise from the
mark frame using Isaac labels and the original 100 mm criterion. A false
high is a confirmation below that threshold. A miss is an observed tick
above or at threshold without a confirmation. Unknowns are reported
separately. Consecutive ticks from one attempt are correlated.

For the separate follow-up controls, use `bash rgbd.sh extend` and score
folders 0 and 1 of its new run. These repeat validation attempts 0 and 3
with an extra 40 mm upward command scheduled 32 ticks after the preceding
command's scheduled start. They use the same estimator and margin. Keep
them separate because the cases were selected after seeing the initial
attempts. Neither batch measures autonomous Skydive task success.

[Validation results](results/pickups.json) cover 927 observed ticks of 995
across the five attempts. Equal blending averaged 6.13 mm absolute error,
compared with 6.00 mm for depth and 6.24 mm for confidence weighting.
Raw and guarded decisions both detected all 21 positive ticks in the one
successful lift. The margin reduced false highs from 44 ticks to 22.
It blocked all 21 on the shovel. In the first scissors run, however,
the final estimate was 123.49 mm with a 6.92 mm margin against an actual
82.08 mm. All 20 hold ticks were false confirmations. The other premature
confirmation came one tick before the successful scissors crossing.

The extended scissors command failed without a further rise. The extended
seashell reached 129.93 mm and all 22 positive ticks were confirmed with
no early calls. The controller reported the last upward command as failed
for both extended runs and all three initial scissors runs. A partial
motion can still raise an object. Use measured heights to evaluate the
estimator, and keep this verdict advisory.

### Live Skydive with spatial memory only

The Mac launcher mode `memory-six` uses live account quota. It runs the six
seed-zero general_pickup layouts with the direct action profile. Stage
memory-six.sh, batch-eagle.sh and the adapter on the simulator host first.
The Mac needs the existing local client and authorized login. The following
live command is separate from all offline tests.

```sh
.mac/.venv/bin/python mac-client.py memory-six > .mac/memory-run.log 2>&1
python3 collect-six.py .mac/memory-run.log .mac/memory-run
```

The simulator uses a temporary depth-enabled tree. The [landmark](adapter/landmark.py)
binds the first valid move_xy to the corresponding buffered head frame.
If initialization fails, the previous click remains a pixel hint until a
later valid mark. Accepted marks use three calibrated RGB-D views for
surface tracking on Eagle. The Mac receives RGB, arm state, and a compact
text state describing the patch's world XYZ in mm. Movement means more than
15 mm from the initial point. After loss, the last estimate is labeled with
age in simulator ticks. The status is limited to 120 characters. No lift
estimate, grasp or success verdict, accumulated object map, or reward labels
are supplied. A visible patch is not evidence of correct target identity.
The launcher stops before the next session if a policy dispatches no action.

[Official score](evidence/memory-001/_result.json) · [Episodes](evidence/memory-001/episodes.csv) · [Summary](evidence/memory-001/summary.json)

The first memory batch passed 1/6. Scissors reached 100.18 mm. The shovel,
white car and clock exhausted the reconnect allowance. Skydive requested
finish at 86.16 mm on the conch. The blue car exhausted 80 policy actions.
The tracker marked all six scenes and reported a visible patch on 1,319 of
1,617 post-mark observations. The journal recorded 11 expired sources and
eight successful reconnects. The 73 model cancellation events include 67 on
the shovel and are distinct from seven cancelled dispatched motions.

The earlier 2/6 batch had a different camera stride and lease check. This
run also uses depth to derive memory and reformats the arm status. One trial
per scene cannot isolate a causal effect of the memory text. The policy
received no object-lift or task-completion estimate. Episode wall time
totaled 499 seconds excluding setup. This does not measure account billing.

## Offline connection recovery

The first memory run's 11 timeout events all say `expired source`. The
client received text acknowledgements, then closed each stream when the
source image reached 1.8 seconds. The logs cannot tell us how many replies
would have arrived later or how often the service went silent.

Run `bash mac-setup.sh` to apply [the policy patch](rua-recovery.patch) to
the pinned Mac checkout. Only `memory-six` and `offline-recovery` opt in.
The stock timing and live baseline modes retain immediate expiry resets.

- Keep one outstanding invitation. At 1.8 seconds the motion proposal expires.
  Keep streaming for up to one additional second to consume and discard a
  late reply before asking again. A cancel can still revoke active motion.
  A silent stream or lost request boundary forces a reset. The two-reconnect
  cap and four consecutive stale reply limit remain in force.
- Reset after eight idle cancels without an intervening accepted decision.
  Motion cancellations are excluded. These thresholds are initial choices.
- Stop the memory batch before another model session after a connection,
  idle or stale reply limit, or zero dispatches. Replaying the six archived
  journals flagged the three connection-limited sessions.
- This assumes one distinct response per invitation. RUA assigns tickets
  locally. The test cannot rule out an additional distinct unsolicited
  command from the real service after a fresh invitation.

From this directory, run `.mac/.venv/bin/python check-recovery.py` for local
policy tests. Run `.mac/.venv/bin/python mac-client.py offline-recovery`
with the timing probe's Eagle setup to exercise the SSH bridge and Isaac Sim.
It uses a scripted backend and no model credentials. Monitor Eagle with
`tmux ls` and the printed log under `~/projects/duplex-robot-harness/logs/`.
The Mac journal is under `.mac/runs/<session>/events.jsonl`.

The test sends four 1.9-second +40 mm commands interleaved with fresh
±10 mm moves, drops one reply and sends eight idle cancels. It requires
all four late commands to be discarded, no ticket reassignment, exactly
two resets (silence and idle cancels), and completed receipts for arm
selection, four moves and finish. This tests recovery on a simulated arm.
It cannot establish live reply latency, quota savings or pickup success.

On December 26, 2026, both offline runs on Eagle layout 0 completed the
script (82 and 80 simulation ticks). Both journals passed the checks above.
Four local policy regressions and 49 Eagle adapter tests passed as well.

## Single live shovel recovery probe

After staging the updated batch-eagle.sh and memory-six.sh on Eagle,
`.mac/.venv/bin/python mac-client.py memory-one` uses live Skydive quota.
It restricts the temporary simulator seed queue to layout 1, checks for
a shovel instruction before policy reset, and accepts one episode.

On December 26, 2026, RoboDojo [scored the attempt as a failure](evidence/shovel-recovery-001/_result.json).
The shovel finished 75.48 mm above its initial height against a 100 mm
target. The policy issued seven upward commands totaling 153 mm after
closing the gripper. Commanded tool travel cannot establish object lift.
Memory had 42 visible observations out of 62 and reported conflicting
views at tick 67. The policy received no measured object lift.

All 15 dispatched actions completed in 22.73 seconds of episode time.
Ticket 16 arrived at a frame age of 2,024 ms and was discarded. Ticket
17 requested finish on the same connection. There were zero reconnects
and zero model cancels. This one trial exercised late reply recovery,
without testing the idle cancel guard or changing the six-layout score.

## Advisory lift verification

The offline shovel probe enables `DUPLEX_LANDMARK=1` and `DUPLEX_LIFT=1`.
Live launchers still default to the original landmark. The advisory changes
only the policy's observation. It never accepts or rejects a command,
controls the gripper, or overrides RoboDojo's score.

[The estimator](adapter/lift.py) uses the first valid head click, its
original frame, and subsequent calibrated RGB-D observations. It combines
the visible height shift and reconstructed center rise with equal weights
when both are available. The margin measures disagreement and fit quality.
It is heuristic and can understate shared bias.

To report `100mm supported`, the estimate minus margin must reach 100 mm
for three consecutive ticks. Each tick needs at least two accepted views,
a center estimate, and relative tilt at most 40 degrees from vertical.
Yaw is unrestricted. The tilt and persistence cutoffs were chosen after
inspecting previous failures. Single-view, missing-pose or large-tilt
estimates are uncertain. If tracking disappears, the policy sees
`lift unknown; verify 100mm before done` and an age instead of stale height.
The advisory takes priority over patch XYZ when space is tight. Both arm
poses and finger positions remain in the 120-character policy status.

To reproduce on Eagle, stage the updated adapter, fixtures, scorer and
rgbd.sh. Run these commands from the baseline project directory.

```sh
bash rgbd.sh shovel
source sim6-env.sh
# Use the directory printed after RGBD_CAPTURE
OPENBLAS_NUM_THREADS=1 "$sim6/bin/python" score_lift.py results/rgbd/YOUR_RUN_ID
"$sim6/bin/python" -m unittest discover
```

[The scorer](score_lift.py) also accepts numbered validation and extension
folders as additional arguments. It reruns the landmark on recorded RGB-D,
binds the click at dispatch, then reads simulator labels for scoring.
For the shovel it also checks dispatch timing, completed receipts, inline
estimates and the actual policy input. The recorded script ignores hints.

[Offline results](results/lift-advice.json) cover five previous validation
captures, two selected extensions and a new Isaac replay of the live shovel
commands. Across 1,641 post-dispatch ticks, the advisory supported 40 of
43 ticks at or above 100 mm, with no false confirmations. Both successful
lifts were supported by the final tick. These are correlated observations
from familiar cases, not independent trials of autonomous task success.

The shovel replay reproduced 75.48 mm final rise. At tick 65 it estimated
83 mm with an 8 mm margin against about 56 mm actual. The last 21 ticks
had no current measurement. The policy saw an unknown lift and a request
to verify before finishing. This exposes the uncertainty but cannot establish
whether Skydive would seek a better view or continue the pickup.

## Live shovel pickup with lift advice

With the updated batch-eagle.sh on Eagle, `DUPLEX_LIFT=1 .mac/.venv/bin/python mac-client.py memory-one`
uses Skydive quota for one shovel episode. The default memory-one mode
still omits lift advice. The Mac logs the outgoing lift hint by ticket.

The December 26 [official result](evidence/shovel-lift-001/_result.json)
was a failure at 97.08 mm of object rise, 2.92 mm short. The episode lasted
72.77 seconds with 35 dispatches, 33 completed actions, two failed actions
and one timeout requiring one reconnect. The bridge sent 38 lift hints
among 42 invitations. After another grasp, ticket 42 reported
`lift ~136mm margin 13; 100mm uncertain` and Skydive requested finish.
The numeric estimate exceeded the threshold even though the verdict
withheld confirmation. One episode cannot isolate how the hint affected
the decision. Keep this separate from the six-layout score.

## Withholding uncertain lift readings

For lift-enabled runs, the policy sees an estimated rise only for a clear
below-target reading or a supported lift. If below, the hint asks for more
lift only if the object is held. If uncertain, unconfirmed or unknown, the
hint withholds the estimate, margin and patch Z and asks for verification
before `done`. The 100 mm number is the task goal. Tool coordinates stay
visible. This changes the wording only. The estimator, action interface,
permission to finish and official scoring are unchanged.

Run `bash rgbd.sh shovel-lift` on Eagle for an offline Isaac replay of
[the second shovel trace](fixtures/shovel-lift.json). It unsets live access
and the Mac socket. Use `source sim6-env.sh` and then
`OPENBLAS_NUM_THREADS=1 "$sim6/bin/python" score_lift.py results/rgbd/YOUR_RUN_ID`
with the directory printed after RGBD_CAPTURE. The scorer verifies all 35
recorded dispatches, including two expected failures, and checks the
policy messages against a second pass over the recorded camera frames.
The important input is the source frame of the final decision (232),
four ticks before dispatch. Numeric estimates remain in the diagnostics.

[Replay results](results/shovel-hint.json) show 97.08 mm final lift and
50 withheld readings in 212 post-click ticks. The replay estimated about
132 mm at the finish input, versus 136 mm in the live journal. Both
estimates were uncertain. The revised input read
`lift uncertain; verify 100mm before done`. The replay follows recorded
commands, so it cannot tell us whether a model would change its decision.

## Live shovel pickup with uncertain readings withheld

On December 26, 2026, [RoboDojo scored one success](evidence/shovel-hint-001/_result.json)
on layout 1, seed 0. The shovel rose 100.15 mm in 47.76 seconds of
episode time. The bridge sent 27 lift hints and recorded zero timeouts
and zero reconnects. Of 28 dispatches, 27 completed before the simulator
ended the episode during the final upward move.

After an uncertain hint on ticket 13, the policy opened the gripper and
later grasped again. Ticket 30 reported approximately 74 mm and requested
a 40 mm rise. The simulator reached the goal during that move. A further
10 mm proposal on ticket 31 never dispatched. The policy never called
done. This single pickup does not establish the effect of the wording
or update the six-layout benchmark.

## Six live pickups with revised lift advice

On December 26, the [six first attempts](evidence/lift-six-001/episodes.csv)
passed 3/6 across two RoboDojo runs. The [first score file](evidence/lift-six-001/part-1.json)
covers scissors. Two failed moves and one cancelled motion invalidated
pending forecasts, exhausting the reconnect budget. The guard stopped the
batch before opening another model session. Scissors counts as a failure.

Before the [remaining five layouts](evidence/lift-six-001/part-2.json),
we changed the bridge to consume and discard a reply to an invalidated
forecast before inviting a fresh decision. The 1.8-second motion freshness
limit, two reconnects, advice and 80-action budget stayed unchanged.
The five episodes discarded 12 such forecasts. The shovel, conch and blue
car passed. The white car exhausted its action budget. The alarm clock
ended 748 mm below its starting height and the policy stopped at the
stale reply limit. Neither stopped layout was retried. This combined
score cannot isolate the effect of lift wording or bridge recovery.

For a new batch, install the current Mac patch with mac-setup.sh and
stage batch-eagle.sh and memory-six.sh on Eagle. The live command
`DUPLEX_LIFT=1 .mac/.venv/bin/python mac-client.py memory-six` consumes
Skydive quota. To resume only untouched layouts after investigating a
stop, set DUPLEX_START_LAYOUT to the next index (1 through 5). Both
launchers skip earlier layouts. Keep each run's score file separately
and match entries by layout_id, since episode numbering restarts.

## Offline grasp planning and recovery

[The planner](adapter/grasp.py) takes an arm, an image pixel and a calibrated
head depth image. It segments the connected surface near that pixel,
estimates its two principal horizontal axes and ranks local cross-sections
by finger clearance, distance to the mark and distance to the center.
The candidate specifies a world-frame grasp point, jaw heading and width.
The existing RoboParty driver checks reachability through hover, descent,
close, a 25 mm test lift and a final lift to 135 mm above the grasp.
Approximate dry-run endpoints outside 9 mm or 4.5 degrees of vertical
are rejected. A lower hover is considered when the surface allows it.

The driver checks finger feedback after closing and throughout the lift.
After an empty attempt it opens, retreats, returns home, projects the
original 3D mark into the current camera, and excludes near-duplicate
grasps. It stops after three attempts, a blocked retreat, a missing
surface, a large shift, or an ambiguous payload. Gripper feedback alone
does not establish task success. The planner never gets the target pose,
reward, asset name, or a simulator segmentation mask.

[The offline harness](adapter/grasp_probe.py) uses the first dispatched
head click and arm from [the previous six attempts](fixtures/grasp-marks.json)
on fresh instances of the same six seed-0 layouts. It samples depth at
the start of the episode, not at the original decision time. It bypasses
model reasoning and streaming, and replaces jog actions with planned
controller movements. These experiments measure the planner given a
mark, not autonomous model performance. Neither mode launches a model
client. Live commands are unchanged.

On the provisioned Eagle host, stage the adapter, fixture, rgbd.sh,
score_grasp.py and tests. Use a separate run directory for each mode.

```sh
bash rgbd.sh grasp
bash rgbd.sh grasp-miss
source sim6-env.sh
"$sim6/bin/python" -m unittest discover
# Use each GRASP_PROBE output directory with the matching mode.
"$sim6/bin/python" score_grasp.py results/grasp/NORMAL_RUN_ID
"$sim6/bin/python" score_grasp.py results/grasp/MISS_RUN_ID --miss
```

The second mode substitutes an open command for the first executed close
in each layout. Planning and subsequent feedback remain unchanged. A pass
requires RoboDojo's normal success verdict after a different grasp.
[The scorer](score_grasp.py) checks every layout against the simulator's
separate score file, the retry cap and whether the injected miss was seen.

### Offline findings and limits

The initial development pass succeeded on four layouts. The conch's
approach stopped outside the wrist tolerance, and the clock blocked the
descent. After adding the pose check, a lower hover option and more palm
clearance, [the next pass](results/grasp.json) succeeded on five of six.
The conch slipped during the lift, then succeeded after a new observation
and a change of grasp point and yaw. The clock's observed surface required
about 178 mm of hover, above the fixed 175 mm limit, so the planner stopped
before moving.

In the [forced miss pass](results/grasp-miss.json) the robot recovered on
scissors, shovel and both cars. After a missed close on the conch, it
slipped on the second lift and the original mark no longer located a
surface. The clock never reached close, so this pass tested five injected
misses. The fixed marks and repeated layouts limit generalization. A
nearby surface can be mistaken for the original object, and the planner
does not search the entire table after losing the mark.

The planner now raises the first hover to at least 30 mm above the
highest segmented point. The [separate clock check](results/grasp-clock.json)
succeeded at 112.83 mm. To repeat only that layout, run
`bash rgbd.sh grasp-clock` or `bash rgbd.sh grasp-clock-miss` and pass
`--clock` to the scorer, adding `--miss` for the second mode.

The [clock miss follow-up](results/grasp-clock-miss.json) recovered at
112.86 mm on attempt two. Across the five earlier injections and this
separate follow-up, five of six deliberate misses recovered. The clock
used the adjusted hover rule, so this is a pooled diagnostic.

The [final run](results/grasp-final.json) used that adjusted rule on all
six layouts in one simulator batch. [RoboDojo scored 6/6](results/grasp-official.json).
Five succeeded on the first grasp and the conch on the second. This is
an in-sample result with known marks, a calibrated depth camera and a
local controller. The live Skydive result remains 3/6.

## One-command grasp over the Mac bridge

The opt-in white car probe exposes arm selection, `grasp`, `cancel` and
`done`. Select the arm first. The next READY accepts an object such as
`{"action":"grasp","x":X,"y":Y}` with integer source head-camera pixels.
The live prompt supplies no fixture coordinates. The planner checks the
selected depth surface against the current frame and rejects an expired
frame or a shift above 15 mm. The local driver handles approach, closure,
test lift, recovery and lift while publishing observations. Each controller
step checks the motion lease. The profile keeps the 1.8 s freshness limit
for starting motion and allows up to 45 s for execution with retries. It
caps model actions at eight. Existing jog profiles retain their commands.

Install the updated policy patch with mac-setup.sh. Stage batch-eagle.sh,
memory-six.sh and the adapter on Eagle. From this directory on the Mac,
run `.mac/.venv/bin/python check-grasp.py` for the command contract and
`.mac/.venv/bin/python mac-client.py offline-grasp` for the fixture-driven
bridge test. The latter uses the scripted right arm and pixel (479, 229)
and requires a simulator pass with exactly two dispatches. It reached
106.61 mm. Only `.mac/.venv/bin/python mac-client.py live-grasp` in this
pair uses Skydive quota. Both modes restrict the simulator to layout 3
and check for the white toy car instruction before starting the policy.

[Official score](evidence/grasp-one-001/_result.json) · [Episode](evidence/grasp-one-001/episode.json)

The first live white car episode passed at 106.73 mm in 13.14 seconds of
episode time. Skydive issued `right` and then `grasp(479,229)`. It selected
the same point as in the earlier jog run. Only the offline path reads
the saved mark. The controller used a single grasp attempt. RoboDojo
ended the episode during the lift, before a separate grasp receipt or
finish command. No timeouts or reconnects occurred. This is a single
live result with a different action interface from the six-layout run.

## Live six-layout grasp run

After staging the updated launcher and adapter, run
`.mac/.venv/bin/python mac-client.py live-grasp-six` from this directory
to use six live Skydive sessions. The launcher checks the goal before
each connection. The model selects both arm and pixel on each layout.
The eight-action budget, grasp planner, lift messages and motion checks
match the single white car test. No saved clicks are passed to the model.

[RoboDojo scored 5/6](evidence/grasp-six-001/_result.json) in one fresh
seed-0 batch. [Each success](evidence/grasp-six-001/episodes.csv) took one
arm selection and one grasp command. The simulator ended each successful
pickup during the lift, explaining the five unfinished action receipts
in the [summary](evidence/grasp-six-001/summary.json). Median episode
time was 12.58 seconds excluding simulator startup and layout changes.

On the conch, observations expired during planning before any of the six
grasp commands started motion. The controller cancelled all six. The
episode ended at the eight-action limit and included one reconnect for
idle cancels. The summary's timeout counter measures expired model requests,
which are separate from observation timeouts. The earlier 3/6 run used
a different interface, action budget and bridge configuration. These
single attempts on familiar layouts cannot isolate the planner's effect.

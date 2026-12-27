# Duplex robot harness

How much of a pickup should a streaming model control? We tested two ways to use Skydive in simulation. In direct mode, the model guides the arm through individual moves and gripper commands. In grasp mode, **Skydive chooses an arm and points at the object. A local controller plans and executes the pickup while the camera stream continues.**

**Grasp mode passed 5 of 6 RoboDojo pickups.** Our direct baseline passed 2 of 6 on the original bridge and 1 of 6 on the current bridge. All five successful grasp episodes took just two model commands apiece. These are single trials on familiar simulated layouts. We haven't tested a physical robot or measured generalization to unseen objects.

[Results](#results) · [How it works](#how-a-grasp-works) · [Experiment setup](#experiment-setup) · [Reproduction](#inspect-or-run-the-experiment) · [Local browser demo](#single-camera-lab)

## Results

Each row links to the episode records. Each object gets one attempt per row. A pass requires RoboDojo to register a **100 mm lift** of the requested object. Connection failures and early stops count as misses.

| Live Skydive run | Passed | Median time | Scissors | Shovel | Conch | White car | Blue car | Clock |
|---|---:|---:|:---:|:---:|:---:|:---:|:---:|:---:|
| [Direct, original bridge](baseline/evidence/six-001/episodes.csv) | 2/6 | 99.14 s | ✓ | – | – | – | ✓ | – |
| [Direct, current bridge](baseline/evidence/six-003/episodes.csv) | 1/6 | 34.38 s | – | ✓ | – | – | – | – |
| [Direct + spatial memory](baseline/evidence/memory-001/episodes.csv) | 1/6 | 79.11 s | ✓ | – | – | – | – | – |
| [Direct + memory + lift advice](baseline/evidence/lift-six-001/episodes.csv) | 3/6 | 78.28 s | – | ✓ | ✓ | – | ✓ | – |
| **[Grasp + memory + lift advice](baseline/evidence/grasp-six-001/episodes.csv)** | **5/6** | **12.58 s** | ✓ | ✓ | – | ✓ | ✓ | ✓ |

✓ = pass · – = miss. Median wall time includes all six episodes, including failures, and excludes simulator startup and layout changes. Early stops can shorten the median. The lift-advice row uses the rounded times in its CSV.

### What happened on the misses?

- **Direct rerun.** Skydive signaled completion at 98.96 mm for the scissors, 93.12 mm for the conch and 70.60 mm for the white car. The blue car and clock each exhausted both reconnects. Only the shovel passed. [Run report](baseline/evidence/six-003/README.md)
- **Grasp mode.** On the conch, the selected observations expired during planning. The controller cancelled six grasp commands before any grasp motion began. The episode ran out of model actions. On the other five layouts, RoboDojo recorded success during the lift, before the controller returned a final receipt. [Scorer output](baseline/evidence/grasp-six-001/_result.json) · [Timing and action counts](baseline/evidence/grasp-six-001/summary.json)

The strongest result here is for the **combined system**. Memory alone passed 1/6. The grasp interface also changes who controls motion, how much depth information is available locally and how model actions are budgeted. These trials cannot tell us how much each change contributed. A useful next test would repeat both interfaces on new layouts with the bridge fixed and report connection failures alongside pickup outcomes.

## How a grasp works

For the white car, Skydive selected the right arm, then sent this command in head-camera pixel coordinates.

```json
{"action":"grasp","x":479,"y":229}
```

1. **Bind the click to a frame.** The [bridge](baseline/adapter/deploy.py) retrieves the depth image paired with the selected RGB frame. It rejects missing frames and checks the surface against the latest view. A shift over 15 mm blocks the grasp.
2. **Remember the selected surface.** The [landmark tracker](baseline/adapter/landmark.py) stores a 3D mark and follows it across calibrated head and wrist views. A short status message tells the model what is visible or how old a lost observation is. This memory lasts for one episode.
3. **Plan locally.** The [grasp planner](baseline/adapter/grasp.py) segments the surface around the pixel, ranks candidate finger placements and checks reachability. It uses camera geometry and robot feedback without simulator object poses, segmentation labels, rewards or saved clicks.
4. **Execute and recover.** The controller approaches, closes the gripper, tests a 25 mm lift and aims for a 135 mm rise. It checks motion authorization on each step. An empty grasp can trigger retreat and replanning, with at most three attempts per command. An uncertain payload or blocked retreat stops recovery.
5. **Check the outcome.** The [lift estimator](baseline/adapter/lift.py) combines surface height change and reconstructed center motion. It withholds uncertain estimates. The model sees advisory feedback. RoboDojo independently decides whether the target cleared 100 mm.

The [offline geometry experiments](baseline/README.md#persistent-multi-view-geometry) also explore persistent object maps and rotation estimation. The live result above uses the selected surface, lift feedback and local planner. It does not establish that the model maintains a complete 3D scene.

## Experiment setup

| Component | Configuration |
|---|---|
| Task | [RoboDojo](https://github.com/RoboDojo-Benchmark/RoboDojo) `general_pickup`, layouts 0–5, seed 0, dual ARX X5 arms in Isaac Sim 6.0 |
| Model client | A fresh live Skydive session on the Mac for each layout, using [RoboParty's experimental client](https://github.com/Roboparty/skydive-RUA) |
| Observation | Head, left wrist and right wrist RGB streams plus arm status. The spatial modes use calibrated depth on the Linux simulator host and send compact text feedback to the model. |
| Motion | Linux GPU host connected over SSH to the Mac. Camera updates continue while the local controller moves. |
| Limits | 1.8 s maximum source age to start motion, two reconnects, 1,500 simulator steps. Direct modes allow 80 model actions. Grasp mode allows eight, with up to 45 s for a grasp including retries. |

We reconstructed the direct JSON baseline because RoboParty's original executor was unavailable. Our executor uses [SkyRUA](https://github.com/HexaFuture/SkyRUA) kinematics and motion primitives. The table reports **our runs**. [Upstream episode records](https://github.com/Roboparty/skydive-RUA/tree/31199fc2e7154d96ed7731cc0c96e826104120c1/docs/robodojo) are separate. See [pinned revisions](baseline/results/revisions.txt) and [asset provenance](baseline/README.md#provenance).

Two implementation changes matter when reading the table. The original bridge forwarded every fourth camera observation and could cancel ongoing motion when its source frame aged out. The rerun forwards every observation and checks source freshness at motion start, then monitors current feedback. The [lift-advice series](baseline/README.md#six-live-pickups-with-revised-lift-advice) spans two batches because reply handling changed after the first layout. We kept each layout's first attempt. Standalone pilots and the [interrupted five-layout batch](baseline/evidence/six-002/_result.json) are excluded.

## Inspect or run the experiment

**Offline, no model or GPU required.** From the repository root, verify the direct rerun against the saved RoboDojo scores and regenerate its CSV and summary. Open the grasp episode table alongside it. The published grasp records include aggregate and per-layout results. Raw session logs and videos stay local.

```sh
python3 baseline/summarize-six.py baseline/evidence/six-003
cat baseline/evidence/grasp-six-001/episodes.csv
```

**With a simulator.** Follow the [host setup](baseline/README.md#host-configuration) and [bridge instructions](baseline/README.md#one-command-grasp-over-the-mac-bridge) first. The launcher expects a configured Mac client, a Linux GPU host with Isaac Sim, the staged dependencies and benchmark assets. From `baseline/`, run the scripted white car check without opening a model session.

```sh
.mac/.venv/bin/python mac-client.py offline-grasp
```

**Live runs use account quota** and send simulated images and task text to an undocumented external service. They require authorized access. Each command below requests a separate six-layout run. The current direct launcher uses the updated bridge.

```sh
.mac/.venv/bin/python mac-client.py live-six
.mac/.venv/bin/python mac-client.py live-grasp-six
```

See the [experiment log](baseline/README.md) for offline checks, connection diagnostics, intermediate runs and detailed failure analysis.

## Single-camera lab

The browser lab is a separate, model-free simulation for exploring spatial memory with one RGB camera. The RoboDojo scores above come from the three-camera setup.


Run `npm ci` and `npm start` with Node 18+ and a WebGL 2 browser. Open [Camera lab](http://127.0.0.1:4173/). The local server binds only to loopback. Each tab is a separate simulation. Keep the tab visible and reload to start over.

### Try an off-camera change

1. In **Spatial**, select the red cube in the centre view. Name its location “start”, click **Mark**, then **Mark as seen**.
2. Pan **Right**. The hollow red marker is the last measurement. Pickup is disabled. **Shift selected cube** simulates an external disturbance and gives no position feedback.
3. Return to **Centre**. Look for a displacement in Changes. The saved cross stays put. **Hover** revisits that old location. A fresh **Pick up** uses the new measurement.
4. Try **Run transfer** to the back bin. Choose the front bin and **Redirect** during transport. Stop or Escape discards pending motion. Clearing stop requires a new command.
5. Reset and compare **Live only**. The same detector supplies current object choices but drops lost tracks. It hides overlays, marks, map and history. Changing modes clears observation history and saved marks. This is a memory ablation, not an unprocessed video baseline.

### What information reaches the workspace?

- One simulated 800 × 450 perspective RGB camera pans on a fixed mount. It has no depth channel. The browser reads the rendered frame before adding labels. A connected-component detector segments one red, one blue and one amber cube. Identity is colour, so identical objects, varied lighting or occlusion can defeat it.
- Known calibration, the table plane and cube height turn image centres into estimated X/Z coordinates. The map shows measured positions and nominal camera coverage, not occlusion or free space. Held objects are excluded from plane estimation. The gripper supplies held ID, tool pose and task phase. Bins are pre-taught robot targets.
- Each observation records time, viewpoint and revision. The detector rejects clipped and small fragments. Two consecutive observations within 5.5 cm and a latest sample no older than 450 ms of simulation time are required to start a pick. These are heuristic thresholds. The controller aims at the measured location. A visible shift over 8 cm cancels the approach. Loss of sight during a committed approach does not stop it because the gripper itself can occlude the cube. A missed grasp terminates the task without automatic ground-truth retargeting.
- Simulator truth drives rendering, contact checks and bin occupancy limits. The camera UI consumes RGB, calibration and controller feedback through [bench.mjs](bench.mjs). This is a software separation within one browser, not a security boundary. These kinematics do not model contact forces or guarantee safety. No real camera, hardware or model connection is included.
- **Export** downloads the most recent 3,000 sets of detections and controller observations plus marks, the acknowledged snapshot and change log. No images or hidden cube coordinates are exported. **Reset** clears the episode while preserving a stop latch.

For a screen-agent trial, use an isolated desktop showing only the camera lab. Ask the agent to remember the red cube's starting place, look right, then return to centre and report what changed. Trigger the shift while it looks away. The Skydive trials in this repository use the separate RoboDojo setup.

### Browser tests

`npm test` runs simulator and perception tests. With the server running and Chrome installed, `npm run smoke` exercises both workspaces. Set `SHOTS=1` to save local screenshots under ignored traces. The original [exploration](EXPLORATION.md) describes longer-term evaluation goals.

### Developer workspace

[Oracle view](http://127.0.0.1:4173/oracle.html) retains the original multi-view ground-truth simulator in a separate episode. The following controls apply to that page only.

1. **Redirect a transfer.** Leave Red cube and Bin A selected. Click **Run transfer**. After pickup, choose Bin B and press **Redirect** before release. Check World changes for the new goal and verified placement. Selecting a different bin alone does not change a running command. Each bin holds one cube.
2. **Recall a location.** Reset. Mark the red cube, give the location a name and save it. Click **Mark as seen**, then **Shift object**. The summary shows displacement since acknowledgement. Select the saved mark and click **Hover** to revisit the original location. Selecting the cube instead follows its current location. You can also mark any point on the table.
3. **Disturb a pick.** Click **Pick up** and shift the selected cube before the fingers close. Look for the stale target warning and the new approach. Use **Place** to choose the destination after pickup.
4. **Interrupt.** Press **Stop** or Escape. Motion freezes immediately and pending actions are discarded. A held cube stays held. **Clear stop** permits a fresh command. **Cancel** abandons the current task without latching a stop. **Reset** clears the episode, including marks and history, and preserves the stop latch.

Drag to orbit, scroll to zoom, or switch to fixed top and front views. The tag icon hides overlays. The next button restores the current camera. The download button exports session JSON with commands, outcomes, marks, last acknowledged state, recent events and approximately ten minutes of recent position samples. Coordinates are in metres relative to the centre of the table, with Y up. Times are simulated seconds. Reloading starts over.

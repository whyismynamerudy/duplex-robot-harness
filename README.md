# Duplex robot harness

We built a spatial memory and grasp controller for [RoboParty’s Skydive-RUA](https://github.com/Roboparty/skydive-RUA). Skydive watches the live camera feeds, chooses an arm and points at the object. The harness tracks that point in 3D, plans a grasp and handles the lift while Skydive keeps watching.

**The full harness passed 5 of 6 simulated pickups, compared with 1 of 6 for our reconstruction of the direct Skydive baseline.** Each successful pickup took two model commands, one to select the arm and one to grasp.

[Results](#results) · [How it works](#how-a-grasp-works) · [Experiment setup](#experiment-setup) · [Reproduction](#inspect-or-run-the-experiment) · [Local browser demo](#single-camera-lab)

## What the harness adds

In RoboParty’s direct JSON setup, Skydive sees camera images and arm status. It issues separate commands to position the arm, adjust the wrist, close the gripper and lift. We used [RoboParty’s client and policy](https://github.com/Roboparty/skydive-RUA/tree/31199fc2e7154d96ed7731cc0c96e826104120c1) and rebuilt the missing motion executor with [SkyRUA](https://github.com/HexaFuture/SkyRUA) primitives. [RoboParty’s published episodes](https://github.com/Roboparty/skydive-RUA/tree/31199fc2e7154d96ed7731cc0c96e826104120c1/docs/robodojo) are available separately.

We added three capabilities to that control loop.

- **Spatial memory** tracks the selected surface across head and wrist cameras and tells Skydive where it was last seen.
- **Lift verification** estimates how far the object has risen and tells Skydive when the evidence is uncertain. RoboDojo makes the final scoring decision.
- **Grasp planning and recovery** turns a target pixel into an approach, grip and lift. The controller can retreat and try a different grip if the fingers close on empty space.

## Results

We ran each configuration once on each of six [RoboDojo](https://github.com/RoboDojo-Benchmark/RoboDojo) layouts. A pass requires lifting the requested object **100 mm**. Each row adds to the previous configuration and links to our episode records.

| Configuration | Pickups passed | Median episode time |
|---|---:|---:|
| [Skydive baseline](baseline/evidence/six-003/episodes.csv) | 1/6 | 34.38 s |
| [+ Spatial memory](baseline/evidence/memory-001/episodes.csv) | 1/6 | 79.11 s |
| [+ Lift verification](baseline/evidence/lift-six-001/episodes.csv) | 3/6 | 78.28 s |
| **[+ Grasp planning and recovery](baseline/evidence/grasp-six-001/episodes.csv)** | **5/6** | **12.58 s** |

The baseline picked up the shovel. It stopped below the threshold on the scissors, conch and white car. The blue car and clock hit the connection limit. The full harness picked up every object except the conch, where the selected frames expired before grasp motion could start. [Baseline report](baseline/evidence/six-003/README.md) · [Grasp scores](baseline/evidence/grasp-six-001/_result.json) · [Action counts](baseline/evidence/grasp-six-001/summary.json)

**How to read these numbers.** Times include failed episodes and exclude simulator setup. Early stops can shorten the median. We tested familiar layouts in simulation. The action budget and control interface changed in grasp mode, and [connection handling changed during the lift trials](baseline/README.md#six-live-pickups-with-revised-lift-advice). These runs show how the combined system performed. They cannot isolate each component’s contribution or predict performance on a physical robot.

## How a grasp works

On the white car, the baseline used 24 model actions and stopped at **70.60 mm**. With the harness, Skydive selected the right arm and sent the following head-camera pixel. The car reached **106.73 mm** and passed.

```json
{"action":"grasp","x":479,"y":230}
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

[Pinned revisions](baseline/results/revisions.txt) · [Asset provenance](baseline/README.md#provenance) · [Full experiment history](baseline/README.md#six-layout-baseline-dec-26-2026)

## Inspect or run the experiment

**Offline, no model or GPU required.** From the repository root, verify the baseline against the saved RoboDojo scores and regenerate its CSV and summary. Open the grasp episode table alongside it. The published grasp records include aggregate and per-layout results. Raw session logs and videos stay local.

```sh
python3 baseline/summarize-six.py baseline/evidence/six-003
cat baseline/evidence/grasp-six-001/episodes.csv
```

**With a simulator.** Follow the [host setup](baseline/README.md#host-configuration) and [bridge instructions](baseline/README.md#one-command-grasp-over-the-mac-bridge) first. The launcher expects a configured Mac client, a Linux GPU host with Isaac Sim, the staged dependencies and benchmark assets. From `baseline/`, run the scripted white car check without opening a model session.

```sh
.mac/.venv/bin/python mac-client.py offline-grasp
```

**Live runs use account quota** and send simulated images and task text to an undocumented external service. They require authorized access. Each command below requests a separate six-layout run.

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

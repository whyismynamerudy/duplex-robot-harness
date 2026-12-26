# Duplex robot harness

A browser lab for testing spatial memory from a single camera, plus a separate [RoboDojo benchmark](baseline/README.md) for evaluating streamed robot commands in Isaac Sim. The lab runs locally without a model or robot. The benchmark uses three simulated cameras and a Mac policy client. Spatial memory is disabled for baseline runs.

## Single-camera lab

Run `npm ci` and `npm start` with Node 18+ and a WebGL 2 browser. Open [Camera lab](http://127.0.0.1:4173/). The local server binds only to loopback. Each tab is a separate simulation. Keep the tab visible and reload to start over.

## Try an off-camera change

1. In **Spatial**, select the red cube in the centre view. Name its location “start”, click **Mark**, then **Mark as seen**.
2. Pan **Right**. The hollow red marker is the last measurement. Pickup is disabled. **Shift selected cube** simulates an external disturbance and gives no position feedback.
3. Return to **Centre**. Look for a displacement in Changes. The saved cross stays put. **Hover** revisits that old location. A fresh **Pick up** uses the new measurement.
4. Try **Run transfer** to the back bin. Choose the front bin and **Redirect** during transport. Stop or Escape discards pending motion. Clearing stop requires a new command.
5. Reset and compare **Live only**. The same detector supplies current object choices but drops lost tracks. It hides overlays, marks, map and history. Changing modes clears observation history and saved marks. This is a memory ablation, not an unprocessed video baseline.

## What information reaches the workspace?

- One simulated 800 × 450 perspective RGB camera pans on a fixed mount. It has no depth channel. The browser reads the rendered frame before adding labels. A connected-component detector segments one red, one blue and one amber cube. Identity is colour, so identical objects, varied lighting or occlusion can defeat it.
- Known calibration, the table plane and cube height turn image centres into estimated X/Z coordinates. The map shows measured positions and nominal camera coverage, not occlusion or free space. Held objects are excluded from plane estimation. The gripper supplies held ID, tool pose and task phase. Bins are pre-taught robot targets.
- Each observation records time, viewpoint and revision. The detector rejects clipped and small fragments. Two consecutive observations within 5.5 cm and a latest sample no older than 450 ms of simulation time are required to start a pick. These are heuristic thresholds. The controller aims at the measured location. A visible shift over 8 cm cancels the approach. Loss of sight during a committed approach does not stop it because the gripper itself can occlude the cube. A missed grasp terminates the task without automatic ground-truth retargeting.
- Simulator truth drives rendering, contact checks and bin occupancy limits. The camera UI consumes RGB, calibration and controller feedback through [bench.mjs](bench.mjs). This is a software separation within one browser, not a security boundary. These kinematics do not model contact forces or guarantee safety. No real camera, hardware or model connection is included.
- **Export** downloads the most recent 3,000 sets of detections and controller observations plus marks, the acknowledged snapshot and change log. No images or hidden cube coordinates are exported. **Reset** clears the episode while preserving a stop latch.

For a screen-agent trial, use an isolated desktop showing only the camera lab. Ask the agent to remember the red cube's starting place, look right, then return to centre and report what changed. Trigger the shift while it looks away. The Skydive trials in this repository use the separate RoboDojo setup.

## Tests

`npm test` runs simulator and perception tests. With the server running and Chrome installed, `npm run smoke` exercises both workspaces. Set `SHOTS=1` to save local screenshots under ignored traces. The original [exploration](EXPLORATION.md) describes longer-term evaluation goals.

## Developer workspace

[Oracle view](http://127.0.0.1:4173/oracle.html) retains the original multi-view ground-truth simulator in a separate episode. The following controls apply to that page only.

1. **Redirect a transfer.** Leave Red cube and Bin A selected. Click **Run transfer**. After pickup, choose Bin B and press **Redirect** before release. Check World changes for the new goal and verified placement. Selecting a different bin alone does not change a running command. Each bin holds one cube.
2. **Recall a location.** Reset. Mark the red cube, give the location a name and save it. Click **Mark as seen**, then **Shift object**. The summary shows displacement since acknowledgement. Select the saved mark and click **Hover** to revisit the original location. Selecting the cube instead follows its current location. You can also mark any point on the table.
3. **Disturb a pick.** Click **Pick up** and shift the selected cube before the fingers close. Look for the stale target warning and the new approach. Use **Place** to choose the destination after pickup.
4. **Interrupt.** Press **Stop** or Escape. Motion freezes immediately and pending actions are discarded. A held cube stays held. **Clear stop** permits a fresh command. **Cancel** abandons the current task without latching a stop. **Reset** clears the episode, including marks and history, and preserves the stop latch.

Drag to orbit, scroll to zoom, or switch to fixed top and front views. The tag icon hides overlays. The next button restores the current camera. The download button exports session JSON with commands, outcomes, marks, last acknowledged state, recent events and approximately ten minutes of recent position samples. Coordinates are in metres relative to the centre of the table, with Y up. Times are simulated seconds. Reloading starts over.

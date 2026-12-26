# Can a robot change course while the model is still watching?

Scoping memo · 22 December 2026 · No experiments run

## 1. Decision and scope

**Proposal.** Start with one test. A simulated gripper is carrying a puck to bin A when the operator redirects it to B. An old command to release at A is already in flight. Can the harness prevent that release, tell the model what changed and finish at B without waiting for the first move to end?

**Hypothesis.** Continuous observation will help most when the model can replace a whole move and see which parts have already happened. A fast stream of small nudges may still finish slowly. Test these effects separately before investing in model integration.

Scope direct control to selecting spatial targets and gripper intent. The model decides where to go. A local controller owns the trajectory and feedback loop. Exclude training, learned manipulation policies, torque generation, real hardware, contact dynamics and claims about physical safety.

## 2. Evidence and access

**Confirmed from public documentation, checked 22 December 2026.** These facts concern published interfaces. No product was tested.

- [OpenAI's Skydive announcement](https://openai.com/index/meet-skydive/) describes desktop computer use on macOS and Windows, live screen video during actions, streamed voice and mid-task redirection. The [Terra system card addendum](https://deploymentsafety.openai.com/gpt-6-1-terra) identifies GPT-6.1 Terra in the Skydive harness. Here *duplex* describes overlapping observation and action. It makes no assumption about internal scheduling.
- I found no Skydive entry in the [OpenAI model catalog](https://developers.openai.com/api/docs/models) or documented Skydive endpoint in a public developer-site search. [OpenAI separately documents GPT-Live-1.2](https://openai.com/index/introducing-gpt-live-1-2/) with full-duplex video in the API. That establishes an audiovisual interface. It does not establish access to Skydive's action stream or a robot command channel.

**Reported claims.** [Humanoids Daily](https://www.humanoidsdaily.com/news/openai-skydive-robots-tuesday-labs-voxel-sharpa) says there is no Skydive API and the demos it covered used the Mac app. The categorical absence of an API remains unverified. Do not depend on one. Neither click rates nor edited demos establish a robot control frequency.

Three precedents inform the design. Treat the findings as author claims, without independent replication.

| Precedent | Lesson to test |
| --- | --- |
| [SuperServo](https://arxiv.org/abs/2612.28275) reports that controller quality affects task time under Skydive. | Hold the controller fixed when comparing interfaces. |
| [StreamRUA](https://arxiv.org/abs/2612.26902) describes queued commands aging during motion. | Recheck each command when it is about to start. |
| [Nav-RUA](https://arxiv.org/abs/2612.20497) studies scene knowledge across sessions. | Begin with memory within one episode and test recall after occlusion before adding persistence. |

**Proposed access paths.** The first test requires only a local simulator, synthetic observations and a scripted event consumer. A later desktop trial requires an eligible account with Skydive enabled, a supported desktop, permission to share an isolated simulator display and deliver input, and local logging of what was rendered and clicked. Check current availability and usage limits before scheduling. A later API trial requires documented concurrent input and output, credentials and budget approval, observable message ordering, a way to interrupt generation and complete, parseable action messages. Verify those capabilities per provider. Audio/video support alone is insufficient. No account, API or compute provisioning is part of this scope.

## 3. What changes with duplex?

**Proposed comparison.** In both conditions the scene keeps moving and the local stop remains live. A turn-based agent gets a snapshot, submits a move and waits for a terminal result before observing again. A duplex agent can receive a changed goal or pose during that move, cancel it and propose a replacement. Streaming pictures while deferring every decision until completion is the turn-based baseline.

Overlap can remove waiting for the current move to finish. It also creates races between observations, decisions and execution. It cannot recover missing depth, guarantee a model noticed a change, undo a release, or bound inference delay. Measure the delay from observation to decision separately from the time the controller needs to brake.

**Design status.** Sections 4–8 are proposals and open questions. All example values are illustrative simulation settings or proposed acceptance criteria, with no measured performance implied.

## 4. Proposed harness

```text
 camera + pose ──> perception workers ──> versioned world + event log
      ^                                     |              ^
      |                               views + deltas       | marks
      |                                     v              |
 simulated robot <── controller       GUI or stream adapter <──> model
      |                  ^                   |
      |                  |             move / cancel
      |                  +── commit gate <── bounded queue
      |                          ^             ^
      +──> independent monitor ──+             | goal revision
                   |                        operator
                   +──> verdicts + alerts ──> world
 operator stop / watchdog ──> local stop latch ──> controller

 Every boundary emits timestamped records to a replay log.
```

### Spatial state and attention

Workers ingest images and synchronized poses independently of model calls. A tracker publishes observed objects, a pose worker maintains transforms, and a change detector emits motion, disappearance and confidence changes. A single writer orders updates by revision. Keep capture time as well as arrival order so a delayed detection cannot overwrite a newer pose. The model can mark a place, associate a name with an object or save a waypoint. Store annotations separately from measurements. A remembered location never authorizes a grasp on its own.

Illustrative records use metres, radians and milliseconds from episode start.

```yaml
entry:
  id: puck-7
  kind: object                  # object | place | waypoint
  label: red puck
  frame: table
  pose_xy_yaw: [0.32, 0.18, 0]
  captured_ms: 1200
  written_ms: 1240
  source_view: cam0-36
  transform_id: cam0-to-table-9
  source: tracker               # tracker | operator | model
  confidence: 0.93
  valid_until_ms: 1450
  revision: 81
  status: observed              # observed | marked | uncertain | lost
```

A mark on an image references the displayed view, its capture pose and calibration. Project through that saved transform onto the known tabletop. Reject missing transforms or ambiguous depth. Keep the original view for audit. When an object disappears, retain its last known position with age and a lost flag. Require fresh evidence before interacting.

Each adapter tracks the last acknowledged world revision. On the next observation send changes through a named revision, including old and new values, lost tracks, goal changes and action outcomes. For example, “Since 81, bin A moved 8 cm east, goal changed to B, release 17 cancelled, puck still held.” Coalesce routine motion by object. Preserve stops and cancellations until acknowledged. Resend a snapshot if history has expired. A GUI render proves only delivery to the display. Use an explicit acknowledgement or a view-bound action as a proxy and record which one. Never infer attention from elapsed time.

### Motion, cancellation and independent checks

```yaml
action:
  id: move-18
  episode: e1
  goal_epoch: 4
  based_on: {view: cam0-36, revision: 81, captured_ms: 1200}
  issued_ms: 1280
  start_by_ms: 1430
  frame: table
  type: carry_to
  target: {ref: bin-B, xy_m: [0.65, 0.30], tolerance_m: 0.01}
  requires: {holding: puck-7, bin_revision: 78}
  replaces: move-16
```

One target requests a complete reach or carry. Grasp and release are explicit, separately checked effects. For an optional timed path, replace the target with ordered offsets from controller acceptance and poses in the same frame. Reject infeasible times. Replan only the unexecuted suffix from measured position, velocity and acceleration. If continuity is infeasible, brake and request a new plan.

1. **Admit.** Validate the complete message, deduplicate by episode and ID, and return a receipt. Bound the queue to one active move and one pending move initially. Reject overflow explicitly. Never execute partial output.
2. **Commit.** Immediately before dispatch, atomically check the stop latch, current goal epoch, cancellation list, start deadline, observation age, relevant object revisions, grasp state, workspace, swept path and motion limits. Unrelated world updates should not invalidate the move. Reject with a reason and current evidence. Recheck any release at the actual release tick.
3. **Interrupt.** A redirect increments the goal epoch locally, invalidates queued work and brakes the old motion while maintaining grip. Late packets retain their original epoch. Model cancellation by ID also preempts active motion. A blocked path, lost target or failed grasp signals the model through an urgent overlay or event. The local monitor can hold immediately without waiting for acknowledgement.
4. **Stop.** Operator stop, lost heartbeat or a limit violation latches a controller-side stop, clears pending motion and inhibits new starts. Apply simulated braking, verify rest and require explicit operator reset plus a fresh goal. Stop wins over a same-tick dispatch. Model output cannot clear the latch.
5. **Verify.** An independent evaluator checks simulator truth against the current goal. For placement require the correct puck inside B, released and stationary for a dwell interval. Record success, failure or unknown with time, pose and evidence IDs. Controller arrival alone cannot close the task. Keep evaluator truth out of policy observations.

### Clocks and replay

Use one monotonic simulation clock. Proposed initial rates are 100 Hz control, 20 Hz image capture and asynchronous tracking and decisions. Advance physics during all delays. Process stop and goal changes before dispatch on the same tick. Log source sequence, capture, receipt, publication, render, acknowledgement, decision, dispatch, first motion, braking and rest timestamps. An action's start deadline limits queueing, while live tracking and watchdog checks continue throughout execution.

Log the seed, configuration, frames, transforms, revisions, adapter inputs and outputs, queue transitions, controller samples and verdicts. Replay recorded commands and event ordering without querying a model. Compare each tick and first divergent revision. For external streams retain device time plus local receipt time, estimate clock offset and uncertainty, and hold if uncertainty exceeds the freshness budget. Report desktop timing from render to received click separately from simulated event latency.

### Two adapters, one command contract

- **Desktop.** Render an overhead scene with selectable objects, named marks, intended path, active goal, pose age and a persistent interrupt banner. One click on a named bin requests a carry. Bind controls to their displayed goal epoch and view. Freeze a selected snapshot for precise pixel marks while the live inset continues. Invalidate old controls on redirection. A delayed click on a reused screen location can be ambiguous. Require renewed selection for ambiguous or irreversible effects. Keep stop outside the GUI.
- **Streaming API.** Send timestamped frames, deltas and controller feedback while receiving proposals. Correlate complete messages with observation IDs and epochs. Prioritize cancellation over ordinary traffic and discard late output from superseded generations. Return receipts, rejections and terminal outcomes. If the service serializes requests, classify that run as turn-based.

## 5. First prototype without Skydive

**Proposed stand-in.** Use a deterministic 2D tabletop with a speed- and acceleration-limited gripper, a puck, two bins and a movable obstacle. Approximate grasp by attachment within a radius. Render top-down frames and derive detections from visible colored regions, with seeded delay, occlusion and noise. A scripted policy reads only the adapter's observations. It marks the pickup site, grasps, carries and releases. Schedule decision delivery after an injected delay, even if the goal has since changed. Keep consuming observations during pending decisions in streaming mode.

Start with a clean transfer. Then redirect mid-carry, move a bin after planning, hide the puck and interrupt the connection. Force one late release to arrive after the redirect. The expected trace is a goal revision, local hold, rejected obsolete release, fresh carry and verified placement in B. Also test a redirect just after release. Log the irreversible effect and require a new pickup rather than claiming cancellation succeeded.

Replace the scripted consumer later with a desktop or streaming adapter using the same observation, action and verdict records. Replay the same disturbances and compare what each adapter could actually see. This experiment tests scheduling and command validity. It cannot establish whether a real model understands the display or uses memory effectively.

## 6. Evaluation that isolates the harness

Run a paired 2 × 2 × 2 comparison with identical seeds, controller, safety checks, observation noise, goal schedule and decision-delay draws. Cross turn-based versus streaming, current observations alone versus shared history with marks and deltas, and fixed-distance jogs versus targets. Use one decision rule and translate its desired endpoint into one jog or one target per output. Keep live validation and stop logic enabled in every arm. The memory-off policy still sees the current goal and visible scene. Add a marks-only condition if history helps, to separate recall from change summaries.

Use the same simulated time limit for each trial, with redirects scheduled both at fixed times and, in a separate set, at matched carry progress. Record trials that never reach the trigger. Sweep injected delays, for example 50, 250 and 1,000 ms. Report paired differences by disturbance and delay, medians and p95s with sample counts, and timeouts separately. Do not drop failures from success denominators.

| Metric | Measurement |
| --- | --- |
| Event to reaction | From injected change to first correct revised proposal and to first matching controller motion. Split at observation delivery. Count missed reactions. |
| Stale action rate | Unique stale submissions divided by unique submissions, plus stale starts divided by all starts. Audit against truth at dispatch and count obsolete releases separately. |
| Interrupt to stop | From local stop receipt to measured speed below a declared threshold for a fixed dwell. Also log event-to-receipt delay and braking distance. Test with a silent model. |
| Task success | Fraction of all trials meeting the independent final-goal verdict before timeout without violations. Report completion time alongside it. |
| Meaningful moves per task | Count completed semantic moves such as pickup, carry and release using the same state transitions in both interfaces. Also count proposals, starts and jogs per completed move, including wasted work on failed trials. |
| Redirection recovery | Fraction of triggered trials completing the new goal, time to new-goal completion and old-goal effects after redirect. Split before and after irreversible release. |

**Decision rule.** Require zero observed stale starts and obsolete releases after invalidation in the test suite. Investigate every miss before comparing speed. Favor streaming only if paired recovery improves without a loss in success or stop performance. If targets explain the gain, keep the target interface and defer model integration. If memory does not help on occlusion and revisit trials, simplify it.

## 7. Risks and open questions

- **Attribution.** A local brake may account for the entire apparent reaction advantage. Report the model's revised plan separately. Does it arrive before the original move would have finished?
- **Spatial ambiguity.** Can the model distinguish a remembered location from a live observation when two similar objects exchange places? Measure wrong-object selections and abstentions.
- **Interface load.** Do overlays hide the very change they announce? Compare minimal and annotated views, measuring render lag and missed alerts.
- **Access and privacy.** Desktop capture can expose unrelated content. Limit any later trial to a dedicated simulator desktop with synthetic data. If view attribution cannot be established, restrict the GUI to reversible simulation actions.
- **Transfer.** Attachment physics omits slip, force and collisions during grasp. A clean simulation run provides no hardware safety assurance. Physical work would need its own scope and independent review.

## 8. Proposed stages and exit criteria

| Stage | Exit criterion |
| --- | --- |
| 1. Record a baseline | A clean transfer and a failed transfer replay with identical event order, controller samples and independent verdicts. |
| 2. Break the queue | Late, duplicate, expired and wrong-epoch commands are rejected. Same-tick stop wins. With the model disconnected, rest occurs within the simulated braking bound derived from initial speed, deceleration, tick and dwell. Reset never resumes old work. |
| 3. Compare designs | All eight conditions have paired traces, failure counts and metric summaries. Explain which changes improve recovery and which increase errors. Decide whether to proceed. |
| 4. Optional adapter trial | Only after separate authorization and verified access, show a mid-motion observation and revised command in one aligned trace. If unavailable, retain the simulator as the deliverable and leave model behavior unresolved. |

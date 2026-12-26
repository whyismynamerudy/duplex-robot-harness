# Skydive direct JSON baseline

RoboDojo general_pickup, seed 0, dual ARX X5, Isaac Sim 6.0.0.0 on Eagle with the Mac WebRTC client. One fresh trial per layout with spatial memory off. Both earlier scissors pilots are excluded. The same 100 mm lift target, 1.8 s observation age, two allowed reconnects, 80 policy actions and 1,500 simulator steps applied throughout.

| Layout | Object | Final lift (mm) | Wall (s) | End |
|---|---|---:|---:|---|
| 0 | Scissors | 101.05 | 58.5 | Pass |
| 1 | Shovel | 68.14 | 22.0 | Model requested finish |
| 2 | Conch | 84.85 | 84.5 | Model requested finish |
| 3 | White toy car | 0.00 | 128.6 | Action budget |
| 4 | Blue race car | 100.98 | 113.8 | Pass |
| 5 | Alarm clock | −30.28 | 130.6 | Action budget |

RoboDojo scored 2/6 (33.3%). Median final lift was 76.50 mm. Negative lift means the target ended below its initial height. Median episode wall time was 99.14 s. Total episode time was 538 s excluding scene setup. Decision delay was 467 ms median and 878 ms p90 over 350 policy decisions. Frame to first execution was 1,009 ms median and 1,529 ms p90 over 265 timestamped commands. This includes transport and waiting. Replays play at 25 fps in simulator time.

RoboParty’s [direct JSON results](https://github.com/Roboparty/skydive-RUA/tree/31199fc2e7154d96ed7731cc0c96e826104120c1/docs/robodojo) also passed 2/6, on the race car and alarm clock, with median lift 98.47 mm. Equal pass counts on six trials do not establish equivalent performance. Our replacement executor, simulator version and Mac bridge differ. The bridge applies the source-frame expiry during execution in addition to checking policy validity. Of 295 dispatched actions, 101 were cancelled with expired leases, 177 completed, 16 failed, and one had no receipt when the episode ended. Ten reconnects succeeded. PhysX kinematic stage and USD stage close errors recurred during setup and teardown. Their impact is unknown. Keep these settings fixed for a paired memory comparison or rerun the baseline after transport changes.

[Official scores](_result.json) · [Episodes](episodes.csv) · [Aggregate metrics](summary.json). Each run ID identifies the subdirectory with episode.json and events.jsonl. All 18 local MP4s decoded successfully. Video files are ignored by Git. Eagle’s project is ~/projects/duplex-robot-harness. The log is logs/duplex-ba2d8962ed17d67a021921b2.log. Original scores and videos are under dojo6/eval_result/RoboDojo/general_pickup/RUARepro/arx_x5/0_baseline/baseline_20261226T175220Z_20204. Per-run metrics are under results/live/<run_id>.

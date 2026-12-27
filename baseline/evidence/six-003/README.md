# Direct Skydive rerun on the current bridge

RoboDojo scored **1/6** on December 26, 2026 (ET). The shovel passed at 101.17 mm. The model signaled completion below the 100 mm threshold for the scissors (98.96 mm), conch (93.12 mm) and white car (70.60 mm). The blue car and clock each timed out three times, exhausting both reconnects. Both count as failures. No trials were replaced.

[Official scores](_result.json) · [Episode table](episodes.csv) · [Timing and action totals](summary.json)

## Protocol

We ran the unmodified live-six command at commit 3fb976b with a fresh direct JSON policy per layout on Eagle (Isaac Sim 6.0, RoboDojo general_pickup, dual ARX X5, seed 0, Mac Skydive client). Spatial memory, lift advice and the grasp action were disabled. Limits were 1.8 seconds for observation age, two reconnects, 80 policy actions and 1,500 simulator steps per layout.

The [original baseline](../six-001/README.md) passed the scissors and blue car. The current bridge forwards every camera observation instead of every fourth and uses the corrected motion expiry check. These changes, connection failures and one trial per object limit what we can infer about the difference. The [grasp run](../grasp-six-001/episodes.csv) scored 5/6 with a different action interface and budget. The comparison cannot isolate spatial memory's contribution.

From the baseline directory, run `python3 summarize-six.py evidence/six-003` to verify the six scores and regenerate the table and summary offline. The published metrics omit raw session journals and video.

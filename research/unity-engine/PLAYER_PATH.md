# Read the trajectory of a native player from a fresh save

The growth ledger spans two invocations with the same controller and objective. The second invocation sees the game's independently reopened checkpoint as its only progress input. The earlier action log is never fed to the player. Researchers can verify session linkage, ordering, progress and costs offline.

```powershell
python -B -S -m unittest test_campaign_progress
python -B -S campaign_progress.py matched-results/blank-chain27.json
python -B -S progress_report.py matched-results/blank-chain27.json local-growth.html
```

The published sample covers one account, six departures, five defeats and one final ordinary-mode victory. All four rescues remain present on the final read. The 360-control snapshots are suitable for viewing the progression. A game can reset cumulative counters between the tutorial and the castle. Independent event-level receipts are needed to identify the exact instant of an injury or rescue.

There are no game binaries, artwork, credentials, saves or policy weights in this dataset. Transferring the accounting requires the game adapter to supply the terminal event, next real save, read-back observations and objective-specific flags. The progression is evidence of a reachable path. Reliability on arbitrary held-out saves remains unestablished.

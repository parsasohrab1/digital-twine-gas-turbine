# Offline recording mode

The dashboard has an optional read-only localhost demonstration mode; it is not a plant connection.

1. Keep the normal Vite frontend listening on port 5192.
2. In the repository root run `python scripts/offline_replay.py --port 15003`.
3. Visit `http://localhost:5192/dashboard?offline=1`. Use `?offline=0` to return to the normal backend.
4. Optional: launch with `--capture` while the normal backend is available to save existing read-only model/operations evidence locally. The capture is ignored by Git.

The Python standard-library server replays up to 7200 original synthetic dataset rows in order, every two seconds, and reports original sample timestamp separately from playback timestamp. DVR checks use the existing pointwise and rate-of-change thresholds only; no statistical checks are inferred. RUL, vibration and RTO holdout artifacts are explicitly labeled as benchmark evidence, not a current SGT400 prognosis/advisory. Missing independent sensor mappings stay unavailable. Runtime service observations are not invented. Offline mode rejects writes and avoids live WebSocket and auth requests.

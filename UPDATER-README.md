# Start or update Wynn Companion

Linux / PrismLauncher, Python 3.10+ required. No install of Git or Node needed.

1. Stop the old dashboard (Ctrl+C), but leave Minecraft open.
2. Extract these files into your current dashboard directory, beside
   `server.py` and `completion_tracker.py` (if present).
3. First time only (replace OWNER with the release repository owner):

   ```bash
   bash run-wynn.sh --repo OWNER/wynn-companion
   ```

4. Each future time you are told there's a new update:

   ```bash
   bash run-wynn.sh
   ```

The launcher checks GitHub, verifies the release, installs if needed and
starts the dashboard. It retains the original directory, state, mod,
stack sizes and media configuration. It starts the currently installed
version instead if a download fails. Open the dashboard at
http://127.0.0.1:8765 (or your usual custom port). Ctrl+C stops the server.

If you were using custom `--state`, `--port` or `--instance` args, keep
passing the same ones. Do not run an old dashboard launcher at the same time.

For a private repo, get read access from the owner and store a fine-grained
GitHub Contents: Read-only token with `bash run-wynn.sh --set-token`
(hidden prompt). Do not paste a token into chat or commit it. This is not
your Wynncraft API token.

Recovery:
- `bash run-wynn.sh --offline` — no update check.
- `bash run-wynn.sh --rollback` — previous release and hold automatic checks.
- `bash run-wynn.sh --resume` — check for releases again.
- `bash run-wynn.sh --check-only` — update without starting the dashboard.

The mod JAR is unchanged. Updates occur only when you run the script.
The bootstrap itself is stable and does not automatically replace itself.

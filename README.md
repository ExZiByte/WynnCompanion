# Wynn Companion

Local browser dashboard for Wynncraft crafting, materials, account planning and
character completion. The existing Minecraft companion bridge is unchanged.

Current version: see [VERSION](VERSION).

## Jersey: one command

For Linux/PrismLauncher, Python 3.10+ and Bash are sufficient. You do not
need Git, Node.js, Java development tools, GitHub CLI, or a Python package
installer on the dashboard computer.

1. Stop the old dashboard with Ctrl+C. Leave Minecraft running.
2. Extract the separate **Updater Bootstrap ZIP** into the current dashboard
   directory, beside `server.py` and `completion_tracker.py`. Merge, don't
   delete or replace the old installation or its configuration.
3. Once the owner publishes a release, run:

   ```bash
   bash run-wynn.sh --repo OWNER/wynn-companion
   ```

   Substitute the actual GitHub owner/repository. For every future update,
   simply run:

   ```bash
   bash run-wynn.sh
   ```

4. Visit the existing browser dashboard (default http://127.0.0.1:8765).
   Hard refresh if necessary. Ctrl+C stops the dashboard.

Preserve any custom `--port 8765`, `--state /path/to/state.json` or
`--instance /path/to/instance` options each time you run the script. The
standard state file, shopping plans, character progress and game connector
remain in their existing locations. The two local settings files
`stack-sizes.json` and `background-media.json` remain in the original
dashboard directory, separate from the released code.

The launcher checks at startup only. No background updater, no automatic
restarts, and no Minecraft restart. The game mod is not auto-installed or
replaced. Wynncraft API authentication is optional and can be configured in Settings.

### Private repository (optional)

The repository owner must give the user read access. Create a fine-grained
GitHub personal access token restricted to this repository with Contents:
Read-only. Save it using a hidden prompt, not as a CLI argument:

```bash
bash run-wynn.sh --repo OWNER/wynn-companion --set-token
```

The token is stored with mode 0600 inside the local updater directory, never
in browser code or the published release. Or set `WYNN_GITHUB_TOKEN` in the
local shell environment. This is a GitHub token, **not** the Wynncraft API
credential. Public repositories need no GitHub token.

### Recovery commands

```bash
bash run-wynn.sh --offline       # no remote check; start installed version
bash run-wynn.sh --check-only    # check and install, but don't start server
bash run-wynn.sh --rollback      # switch to prior version, hold updates, start
bash run-wynn.sh --resume        # clear rollback hold, check, start
bash run-wynn.sh --clear-token   # erase locally saved GitHub token
```

The launcher downloads only stable, published releases from the configured
GitHub repository; checks the ZIP against its SHA-256 asset and, when present,
GitHub's reported asset digest; validates archive paths and version; and checks
that the new dashboard can import and initialize its CLI. Only then does it
switch the active version pointer. Previous releases remain available. If
GitHub is down or a download fails, the installed version starts instead.
A newly activated release that exits with an error in its first eight seconds
triggers a rollback to the previous working version if available. If the
old version has no installed predecessor, the original legacy dashboard is
the rollback target.

The existing dashboard state is backed up before activation (when present).
For a custom state location, pass the same `--state` option. The updater
does not automatically restore an old **data** backup, because that could
erase newer progress. Future changes must preserve state compatibility or
provide an explicit migration. Backups, releases, saved repository config,
and the update pointer are in `.wynn-updater/`. Do not publish that folder.
A local process lock prevents two sessions launched through the same updater.

The SHA-256 file protects against corrupt/incomplete downloads. It is not
an independent signature. Only configure a repository you trust to publish
executable code. The stable launcher itself is not overwritten by a dashboard
release; replacement of the bootstrap is needed if its update protocol changes.

## Repository owner: initial setup

1. Create an empty GitHub repository (for example `wynn-companion`). Public
   makes downloads easiest; private is supported as above. Do not upload
   anyone's existing installed dashboard folder, credentials, state or configs.
2. Extract the **Repository ZIP**. The directory shown here should be the
   repository root: `VERSION`, `server.py`, `web/`, `tests/`,
   `scripts/` and **`.github/workflows/ci-release.yml`**.
3. Ensure GitHub Actions is enabled under **Settings → Actions → General**.
   The workflow gives only the release job `contents: write` permission;
   organization/repository policy must permit that release job to publish.
4. From the extracted repository root, using Git with your authenticated
   GitHub account, run:

   ```bash
   git init -b main
   git add .
   git commit -m "Wynn Companion update pipeline"
   git remote add origin https://github.com/OWNER/wynn-companion.git
   git push -u origin main
   ```

   Replace OWNER and repository name. The repository must be empty for this
   exact sequence. With GitHub Desktop, publish the repository and use a
   local terminal to create/push the same tag. Ensure hidden `.github/`
   and `.gitignore` are included.

5. In GitHub, open **Actions → Wynn Companion CI and release → Run workflow**.
   Select the `main` branch, check **publish**, and click **Run workflow**.
   The workflow tests the code, packages it, creates the version tag and
   publishes the GitHub Release matching `VERSION`. Alternatively, publish from a terminal
   with `git tag "v$(cat VERSION)" && git push origin "v$(cat VERSION)"`.
   A failed test prevents publication.
6. Verify the Release contains the dashboard ZIP, matching SHA-256 file and
   updater bootstrap ZIP. Tell Jersey the repository name and give him
   the small bootstrap ZIP once (or have him download it from the release).

### Publishing a future update

Work in this consolidated source tree—not in an old patch ZIP. Preserve
the active entry point `completion_tracker.py`, config directory behavior,
existing state compatibility, and release package format.

- Add features/tests.
- Change `VERSION` to the new number (for example `0.3.2`).
- Commit/push on main; CI tests the changes.
- Use the **Run workflow → publish** button on main, or tag the tested
  commit and push the tag:

  ```bash
  git add .
  git commit -m "Add new feature"
  git push
  git tag v0.3.2
  git push origin v0.3.2
  ```

- Verify that the tagged workflow succeeds and the release lists both
  assets. Never edit an already published version; make a new version.
- Tell Jersey to close the old terminal and run `bash run-wynn.sh`.

Branch pushes run CI but **do not deploy**. A manual publish run on main or
a pushed version tag matching VERSION requests publication of a stable release. The runner does not
need a personal token; its job-scoped GitHub token handles publication.
The releases are intended for use on demand rather than silent updates
during a game.

## 0.3.2 features

- Character completion opens on **Outstanding**. Choose Completed to see
  your previous clear history. The Wiki quest catalog is retrieved
  without credentials and compared to the names in the Wynncraft API.
  There is no per-character official unfinished quest list; the comparison
  is a reference, not a prerequisite/eligibility calculation. If Wiki
  retrieval is unavailable, save the official Quest page as HTML and use
  **Import saved Wiki HTML** in the dashboard. Only parsed titles and level
  metadata are stored locally. Raids and time trials use live API catalogs;
  dungeon names use a documented reference list. Discovery, cave and
  world event/lootrun completion numbers do not have named API records.
- **World events** shows upcoming API-visible starts, countdowns,
  level, difficulty, requirements, rewards and event coordinates. Copy
  coordinates or place a beacon via the existing Minecraft bridge. The
  endpoint exposes only starts in its next 15-minute visibility window;
  a null or elapsed start is not proof that an event is active. The shared
  event catalog is cached by Wynncraft for two minutes. Choose a 2–60 minute
  sync interval on the World events screen.
- **Settings → Wynncraft API authentication**: generate your own API token
  in the Wynncraft developer dashboard. Enter it in the password field,
  choose **Test and save**, and inspect the six rate-limit buckets. Only
  observed header values are shown. The local Python server saves the token
  to `api-token.json` in the persistent dashboard configuration directory
  with mode 0600. The token is never included in API state reports, the
  source repository, release packages, or logged URLs. It is sent only as
  an Authorization bearer header to the official HTTPS Wynncraft API.
  Removing the token returns to guest mode. Keep your GitHub repository
  download token separate from your Wynncraft token. The existing profile
  refresh interval is unchanged.

## 0.3.4 – Favorite World Event alerts and ingredient finder

- In **World events**, select **All events** to see the complete event list,
  then click the star beside events to follow. **Favorites only** displays
  those events even when they have no visible schedule.
- Choose notification delivery: **Linux desktop** uses the local desktop
  notification service via `notify-send` (usually libnotify); it works
  while the local dashboard server is running in a graphical user session,
  including when the browser is closed. **Browser notification** requests
  browser permission and works across dashboard views while the tab is open;
  browser background throttling, Do Not Disturb and OS permissions may apply.
  **Off** disables automatic notifications. The **Send test** button is an
  explicit diagnostic, not an event alert.
- Select how long before a scheduled start to alert (0–15 minutes). Only
  favorites are notified, once per event ID and scheduled occurrence,
  including across tabs/restarts. The server follows the user's existing
  World Event sync interval while notifications are enabled and favorites
  exist. The API only exposes a short schedule window and does not confirm
  live event status; long refresh intervals or stale/error data may miss
  events. A two-minute interval is recommended.
- **Ingredient finder** loads the full official item database on first visit,
  extracts ingredients independently of any leveling plan, and caches the
  catalog locally in server memory for an hour. Search by item or profession,
  filter by tier, level, profession and reported coordinates; sort results.
  Choose **Find locations** to use the existing best / closest / exact beacon
  dialog. Best is ranked by density of distinct recorded positions (ties
  use proximity if known), not real mob count or drop rates. Unknown metadata
  and items with no verified drop coordinates stay searchable; use the Wiki
  or manual coordinates when available. The current Minecraft bridge is
  unchanged.
- The 0.3.3 gathering-contract UI, market API and Wynnventory settings are
  removed. Existing contract data and unused key files are not deleted, in
  case a rollback is needed. If desired, manually remove/revoke the separate
  unused `wynnventory-key.json` credential. Wynncraft API auth stays intact.
- When merging this developer ZIP over 0.3.3, delete these obsolete source
  files from your Git repository (a ZIP merge cannot delete files):
  `market_tracker.py`, `web/market-tracker.js`, `web/market-tracker.css`,
  `tests/test_market_tracker.py`, `tests/test_market_ui.js`.
  The release builder also explicitly excludes legacy market code/assets.
  The existing updater installs into a clean version directory; Jersey
  does not need to remove files himself.

Ingredient API reference: https://docs.wynncraft.com/modules/item-recipe/list-items

## Developer tests and packaging

From the repository root:

```bash
python3 -m unittest discover -s tests -v
for test in tests/*.js; do node "$test"; done
python3 scripts/build_release.py --tag "v$(cat VERSION)"
(cd dist && sha256sum -c *.sha256)
```

The release consists only of dashboard code and bundled plan/static data.
The developer repository includes tests, pipeline, and the bootstrap
source. The game bridge can be versioned in a separate future release
pipeline, since Java/Fabric updates require a Minecraft restart.

For a developer local run without contacting GitHub:

```bash
python3 completion_tracker.py --no-browser
```

### Account overview (0.3.5)

Open **Account overview** in the sidebar. It displays every character on the
synced Wynncraft profile, regardless of the selected profession tracker, with
combat level, available crafting/gathering levels and completion counters.
There are no additional external API requests: it reuses the existing sync.

**Capture tracked storage:** join a Wynncraft world with the intended character.
Wait for the API to show that character as active and for a fresh bridge poll.
Check the confirmation box and click **Capture storage**. Repeat on each character.
This is deliberately explicit because the old bridge cannot verify the character
UUID locally. The game account must match the synced profile. Cached inventories
remain available when the game is closed. They are stored locally beside the
dashboard state in `<state-stem>-account-storage.json`, isolated by player UUID
and Minecraft instance. If the bridge has a bank cache, the shared and unassigned
character-bank caches are replaced once, rather than added to each character.
If no bank cache is available, the previous bank snapshot remains visible with
its original capture date.

**Tracked item finder:** search stock across the confirmed snapshots or choose
the current bridge (unassigned) to view live exported counts. Zero and unknown
are different. This is an overview of **tracked materials and ingredients**,
not every equipment/item slot in Minecraft. The old bridge does not expose bank
page numbers or character-bank ownership, and WynnExtras' cached pages may be
incomplete; those counts are not assigned to individual characters. Do not sum
stock from separate capture dates into a verified live total.

No mod update is required for this release. The existing launcher/updater
continues to work. A future full-bank feature will need a verified WynnExtras
cache interface and a companion bridge update.

### Material finder (0.3.6)

Open **Material finder** in the sidebar, next to the existing Ingredient finder.
Search by material name (including wood/plank aliases), gathering profession,
crafting use, material type, level, or quality tier. It starts with 112 known
material outputs from the four gathering professions' Wiki reference tables
([Mining](https://wynncraft.wiki.gg/wiki/Mining),
[Woodcutting](https://wynncraft.wiki.gg/wiki/Woodcutting),
[Farming](https://wynncraft.wiki.gg/wiki/Farming),
[Fishing](https://wynncraft.wiki.gg/wiki/Fishing)) and adds material entries
returned by the shared official Wynncraft item database.
The three quality tiers use the same gathering spots and are grouped together.

The official [gathering map](https://docs.wynncraft.com/modules/map/list-gathering-nodes)
supplies exact coordinates. **Find locations** opens the existing best-density,
closest, or exact-position beacon dialog. Density is not a measure of gather
speed or expected yield. Generic shared resource names (notably Dernic and
Molten) can refer to more than one profession; when the map does not distinguish
them, the app shows candidate nodes with a warning and does not automatically
recommend a best or closest node. Map placement type does not identify profession.
A material with no verified positions remains searchable, with Wiki and manual
coordinate options.

The item catalog is shared with Ingredient finder, and the gathering-map
cache is loaded lazily for materials and refreshed at most hourly on success.
The bundled material reference remains searchable if an API request fails.
No in-game bridge changes or new launcher are required.

### Ingredient optimizer (0.3.7)

Open **Ingredient optimizer**, or click **Change ingredient / compare alternatives**
in Crafting tracker. Comparison alone does not change your shopping requirements
or craft ledger; use the explicit substitution preview and Apply button below. Choose a bracket and enter
the lower level of the actual selected recipe range. The list conservatively
includes only catalog ingredients usable in that profession and with required
level no higher than the entered recipe level.

The guide audit shows whether each specified ingredient uniquely matches the
catalog and is eligible. Rank alternatives by known tracked stock (reserving
current-cart requirements for other brackets), higher tier then higher level,
recorded drop locations, or measured XP/hour. Missing stock or recipe metadata
is not zero, and cached bank stock can be incomplete. Location counts are not
drop rates. Use the existing location/beacon dialog to investigate.

For the measured ranking use **Measure** on an ingredient. Test a small batch
with six identical ingredients, the same recipe range, Tier 1 materials and
no XP/speed bombs or changing XP bonuses. Enter total crafting XP, sample craft
count, actual collected units and elapsed farming time, mean crafting seconds
per craft, and mean material acquisition seconds per craft (0 if already
stocked). The app calculates:

- XP/craft = total XP / test crafts.
- Ingredients/min = collected units / farm minutes.
- Sustained seconds/craft = crafting seconds + material acquisition seconds +
  6 × 60 / ingredients/min.
- Measured XP/hour = XP/craft × 3600 / sustained seconds/craft.

If you enter target XP, the app estimates crafts (rounded up), required six-slot
ingredients, recipe material units, and total sustained acquisition/craft time
from each measured sample, assuming repeatable yields. Measurements are stored
in this browser's local storage, separated by synced account, selected
character, bracket, exact recipe level and ingredient. Measurements do not follow you
to another browser; applying a substitution saves the selected estimate in the server state. Verify the in-game active
character and recipe before testing. Small samples and changed locations or XP
bonuses can produce misleading rates.

Higher tier and ingredient level can improve XP, but no verified universal
current XP formula or farm-yield model is assumed. Keep the existing leveling
guide as a fallback until you have measured a better route. The page reuses
the official ingredient catalog cache and existing navigator. No Fabric
rebuild needed.


### Smart ingredient substitution (0.3.8)

The optimizer now supports replacing the outstanding portion of one bracket
at a time. Keep the original 1–117 or 1–103 bundled cart in **Independent
plan** mode (Settings). Custom or already-reduced carts and following the
WynnExtras GUI cart remain comparison-only. The immutable bundled guide
and existing craft history are retained.

1. Select the bracket in Crafting tracker and click **Change ingredient /
   compare alternatives**.
2. Use Easy farming (default), fastest leveling (measured XP/hour), existing
   stock, minimum materials (measured XP/craft), original guide first, or the
   existing tier/location sort modes. Easy farming prioritizes a fully
   covered batch, then measured acquisition time, available stock and
   recorded drops. Unmeasured rates stay unverified; location count is
   only a convenience proxy. The blacklist and selected sorting mode
   persist in this browser per account/character.
3. Click **Change ingredient** on a compatible candidate. Enter an estimated
   number of remaining crafts (1–6 copies of the same ingredient per craft),
   or save a six-copy XP sample and enter the remaining XP target. The measured
   mode rounds remaining XP / measured XP per craft upward. The starting
   bracket recipe's Tier 1 material quantities are used; a higher recipe
   level requires API-confirmed unlocking and manual confirmation of
   identical material quantities.
4. **Preview shopping list** shows before/after crafts, ingredients, refined
   materials and affected aggregate shopping-list deficits (unknown stock
   conservatively counts as unacquired). **Apply substitution** persists
   the choice only after the server revalidates the preview and ingredient.
   If the ledger/stock/recipe changed, refresh the preview before applying.
5. Crafting tracker selects the substituted ingredient and slot count. Record
   crafts normally; the remaining inputs decrease, and undoing logs restores
   them. Closing a bracket manually or through the profession level API
   retires its outstanding requirements. Changing a recipe stops the old
   inventory-based detector and dismisses its stale suggestions; reenable
   it from Crafting tracker as needed.
6. The current substitution can be locked/unlocked, restored to the original
   guide or undone one plan change at a time. Restoring the guide credits
   crafts already recorded with replacement ingredients; it does not change
   their historical consumption. Plans are scoped to the bound character
   UUID (or the local unbound plan) and remain stored while incompatible
   carts are active. Bind the intended character before applying substitutions.
   The account planner uses the active substitutions for the primary
   character; other characters use their original guide plans.

**Live stock:** existing independent bridge 0.1.4 reads
`config/wynncompanion/tracked_items.json` on its normal polling interval.
If the observed bridge is using that standard local file, a new ingredient
is appended once as a nonzero counting entry (not a shopping requirement).
The original file is backed up to `tracked_items.before-optimizer.json`.
Neither the WynnExtras GUI cart nor the original dashboard cart is modified.
The new entry can remain tracked even if a substitution is undone. If the file
is absent, non-standard, or the game is not connected, click **Refresh live
tracking** after connecting or set an on-hand count manually. Hidden bank
pages remain unverified. The next bridge snapshot supplies counts; no
additional Wynncraft requests, mod rebuild or polling-frequency increase
is required.

**Estimate limitations:** the original guide is not an exact XP formula and
crafting XP varies by recipe and other factors. See the
[official crafting documentation](https://wynncraft.wiki.gg/wiki/Crafting).
Within-bracket API XP percentages are not converted into absolute XP by
this release; update the remaining XP estimate when necessary. Confirmed
bracket completion and recorded craft counts recalculate requirements
automatically. Mixed ingredients within one craft, a verified universal XP
formula, configurable multi-factor weights, user-defined stock reserves,
consolidated farming routes and multi-character optimization are subsequent
work, not claims of this release.

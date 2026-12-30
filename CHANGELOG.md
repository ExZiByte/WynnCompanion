# Changelog

## 0.3.5
- Account overview with all API-visible characters, combat and profession levels, completion counters, and local tracked-stock captures.
- One confirmed inventory snapshot per character, one shared-bank cache per account and Minecraft instance, and an explicitly unassigned character-bank cache.
- Search captured crafting stock by item and location. No extra API calls, bank scans, or Fabric changes. Full arbitrary-item bank contents and page attribution require a future bridge update.

## 0.3.4
- Remove gathering contracts and Wynnventory market integration; keep unrelated local data and credentials.
- Favorite-only scheduled World Event alerts with native Linux or browser notification delivery, configurable lead time, and persistent occurrence deduplication.
- Standalone full ingredient catalog, local filters and existing best/closest/exact beacon dialog.
- No Fabric mod rebuild or updater replacement.

## 0.3.3
- Local gathering contract board with expiry, assigned stock, partial delivery, confirmed earnings, and estimated E/hour.
- Wynnventory v2 crowdsourced sale listing search with separately stored read-only API key.
- Existing best/closest/exact beacon dialog and tier-specific tracked stock.
- No public buy-offer API verified; manually entered contracts only. No automated trades.

## 0.3.2
- Outstanding-first quest, dungeon, raid and trial reference checklists.
- World event schedules, countdowns, coordinates, levels, rewards and beacon placement.
- Optional local Wynncraft API token, authentication test, guest mode, observed per-bucket rate limits and shared cooldown.
- No Fabric mod or updater replacement is needed.

## 0.3.1
- Consolidated dashboard from the 0.3.0 release and all previous patches.
- Added repeatable GitHub Actions tests and stable versioned releases.
- Added manual one-command update/start launcher with checksums, rollback and offline fallback.
- Local profile media, stack-size settings and dashboard data remain outside release directories.
- No Minecraft bridge change, no new in-game functionality, and no Wynncraft authentication change yet.

## 0.3.0
- Character Completion Tracker.

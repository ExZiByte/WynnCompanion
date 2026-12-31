# Changelog

## 0.3.8
- Smart ingredient substitution: per-bracket server-validated before/after previews, manual craft estimates or measured XP targets, one to six identical ingredients per craft.
- Recalculate shopping list, craft recording, material quantities, exports and the primary account character; preserve immutable guide and actual craft history.
- Easy farming default, measured material efficiency, original-guide ranking, per-character browser blacklist and persistent bracket lock, restore and undo controls.
- Register unfamiliar ingredients in the standard independent bridge tracking file without touching the WynnExtras GUI cart. Existing Fabric bridge and launcher remain compatible.
- Measured estimates only; API completion retires brackets, but partial level XP is not automatically converted.

## 0.3.7
- Advisory Ingredient optimizer with a shortcut on each selected crafting bracket.
- Compare original guide ingredients against official profession- and recipe-level-compatible alternatives. Stock-first, higher tier/level, recorded drop locations and measured XP/hour ranking.
- Save like-for-like six-ingredient, Tier 1, unboosted craft and farming samples per character/recipe level in the browser; optional target XP generates estimated crafts, materials, ingredients and time.
- Shared ingredient catalog and existing beacon dialog; no extra API per candidate, no guide/cart rewrites or bridge changes.

## 0.3.6
- Standalone Material finder for all four gathering professions, with 112 documented material outputs plus additional material entries returned by the public item database.
- Name/alias, gathering and crafting profession, material type, quality tier, gathering-level and recorded-node filters.
- Reuse the existing beacon dialog with actual gathering map positions, best-density, nearest and exact selection. Generic shared resource names stay explicitly ambiguous.
- Shared hourly item-catalog cache, lazy hourly gathering-map cache, and a searchable reference catalog if either source is offline. No mod or updater replacement.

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

# Jersey’s Wynncraft crafting shopping list

**Target:** level 1 to 117 in all eight crafting professions, Tier 1 refined materials only, no profession XP or speed bombs. Gathering is excluded.

**Important:** this is a planning estimate, not a verified exact minimum. The full cart includes a substantial extrapolation for levels 103–117. Use small batches and stop when the target is reached. The older guide’s XP results may no longer match current game mechanics. The exact item names and costs for refined materials were checked against WynnBuilder 2.2.7.0; individual ingredient names/eligibility have not all been revalidated.

## Installation

1. Exit Minecraft completely and open the launcher’s instance folder.
2. Find config/wynnextras/<player UUID>/shopping_list_cart.json. If it does not exist, add an item to the WynnExtras list in-game, then exit.
3. Back up the existing shopping_list_cart.json. The replacement does not merge with your old cart.
4. Copy the supplied shopping_list_cart.json into that folder. Or start with shopping_list_cart_1-103.json, renamed shopping_list_cart.json.
5. Relaunch Minecraft. Open Shopping List and choose Amount ×1 and Speed Off. The Import button itself expects a WynnBuilder crafting link, not bulk JSON.

## Totals

| Cart | Distinct entries | Refined material units | Ingredient units |
|---|---:|---:|---:|
| Full 1–117 | 172 | 402,705 | 133,278 |
| Historical 1–103 | 143 | 117,544 | 45,498 |

| Profession | Craft | 1–103 crafts | 103–117 additional crafts (estimate) | Total crafts (estimate) |
|---|---|---:|---:|---:|
| Scribing | Scroll | 1,176 | 2,296 | 3,472 |
| Woodworking | Wand | 956 | 1,935 | 2,891 |
| Jeweling | Necklace | 669 | 1,085 | 1,754 |
| Tailoring | Leggings | 937 | 1,704 | 2,641 |
| Cooking | Food | 943 | 1,728 | 2,671 |
| Alchemism | Potion | 979 | 1,935 | 2,914 |
| Weaponsmithing | Spear | 1,011 | 1,960 | 2,971 |
| Armouring | Helmet | 912 | 1,987 | 2,899 |

## How to use the route

Use the listed item type and Tier 1 refined materials. Within a material band, use the highest craft recipe range you have unlocked. Ingredients are listed in planned order and in multiples of six. Switch only once the ingredient is eligible for the recipe level; make ingredient-free starter crafts as needed, particularly for Jeweling. Ingredient availability, prices and actual XP gains may require substitutions. No XP gear or external XP bonuses are modeled. The guide’s historical ingredient proportions are normalized to six slots per craft; some starter choices and high-level ingredients follow the supplied Zy guide. This is not a minimum-cost optimization.

For 1–103, craft counts come from the archived 2020–2021 guide, with counts at level 50 onward doubled to remove XP bombs and material requirements recalculated without speed bombs. For 103–117, extrapolate the effective unboosted XP per craft of the previous 100–103 bracket using the current cumulative XP table. This is an unvalidated constant-XP assumption, not an in-game measured rate. Higher-level recipes and ingredients may materially change XP per craft. Measure actual XP from a test batch (e.g. 10 crafts) and divide remaining XP to the next threshold by average XP per craft, rounding up. Multiply that count by the current recipe materials per craft and six ingredients, then purchase only that amount.

## Progression by profession

### Scribing — Scroll

| Levels | Crafts | Tier 1 materials | Ingredients | Basis |
|---|---:|---|---|---|
| 1–10 | 4 | Gudgeon Oil × 4, Oak Paper × 4 | Coastal Sand × 12, Fresh Water × 12 | Historical estimate |
| 10–20 | 7 | Trout Oil × 14, Birch Paper × 14 | Fresh Water × 18, Bone Ash × 24 | Historical estimate |
| 20–30 | 12 | Salmon Oil × 24, Willow Paper × 24 | Bone Ash × 36, Blaze Powder × 36 | Historical estimate |
| 30–40 | 18 | Carp Oil × 54, Acacia Paper × 54 | Blaze Powder × 78, Gunpowder × 30 | Historical estimate |
| 40–50 | 25 | Icefish Oil × 75, Spruce Paper × 75 | Gunpowder × 102, Ghostly Essence × 48 | Historical estimate |
| 50–60 | 50 | Piranha Oil × 200, Jungle Paper × 200 | Ghostly Essence × 288, Lizard Tail × 12 | Historical estimate |
| 60–70 | 88 | Koi Oil × 352, Dark Paper × 352 | Lizard Tail × 528 | Historical estimate |
| 70–80 | 150 | Gylia Oil × 750, Light Paper × 750 | Ghostly Membrane × 900 | Historical estimate |
| 80–90 | 220 | Bass Oil × 1,100, Pine Paper × 1,100 | Ghostly Membrane × 156, Magic Feather × 564, Earthly Aura × 468, Fiery Aura × 132 | Historical estimate |
| 90–100 | 424 | Molten Oil × 2,544, Avo Paper × 2,544 | Fiery Aura × 1,116, Silver Feather × 1,428 | Historical estimate |
| 100–103 | 178 | Starfish Oil × 1,068, Sky Paper × 1,068 | Silver Feather × 1,068 | Historical estimate |
| 103–105 | 156 | Starfish Oil × 936, Sky Paper × 936 | Silver Feather × 936 | Extrapolated |
| 105–110 | 575 | Dernic Oil × 3,450, Dernic Paper × 3,450 | Silver Feather × 3,450 | Extrapolated |
| 110–115 | 991 | Sturgeon Oil × 6,937, Maple Paper × 6,937 | Silver Feather × 5,946 | Extrapolated |
| 115–117 | 574 | Mahseer Oil × 4,018, Redwood Paper × 4,018 | Silver Feather × 3,444 | Extrapolated |

### Woodworking — Wand

| Levels | Crafts | Tier 1 materials | Ingredients | Basis |
|---|---:|---|---|---|
| 1–10 | 3 | Oak Wood × 6, Wheat String × 3 | Rotten Flesh × 6, Forest Web × 12 | Historical estimate |
| 10–20 | 6 | Birch Wood × 24, Barley String × 12 | Forest Web × 36 | Historical estimate |
| 20–30 | 7 | Willow Wood × 28, Oat String × 14 | Waterlogged Branch × 30, Seagull Feather × 12 | Historical estimate |
| 30–40 | 14 | Acacia Wood × 84, Malt String × 42 | Waterlogged Branch × 78, Seagull Feather × 6 | Historical estimate |
| 40–50 | 22 | Spruce Wood × 132, Hops String × 66 | Waterlogged Branch × 54, Orc Eye × 78 | Historical estimate |
| 50–60 | 28 | Jungle Wood × 224, Rye String × 112 | Orc Eye × 90, Zombie Eye × 78 | Historical estimate |
| 60–70 | 64 | Dark Wood × 512, Millet String × 256 | Zombie Eye × 384 | Historical estimate |
| 70–80 | 114 | Light Wood × 1,140, Decay String × 570 | Zombie Eye × 360, Royal Bug's Blood × 324 | Historical estimate |
| 80–90 | 192 | Pine Wood × 1,920, Rice String × 960 | Royal Bug's Blood × 1,152 | Historical estimate |
| 90–100 | 356 | Avo Wood × 4,272, Sorghum String × 2,136 | Royal Bug's Blood × 2,136 | Historical estimate |
| 100–103 | 150 | Sky Wood × 1,800, Hemp String × 900 | Royal Bug's Blood × 900 | Historical estimate |
| 103–105 | 131 | Sky Wood × 1,572, Hemp String × 786 | Unmeltable Ice × 786 | Extrapolated |
| 105–110 | 485 | Dernic Wood × 5,820, Dernic String × 2,910 | Unmeltable Ice × 2,910 | Extrapolated |
| 110–115 | 835 | Maple Wood × 11,690, Jute String × 5,845 | Unmeltable Ice × 5,010 | Extrapolated |
| 115–117 | 484 | Redwood Wood × 6,776, Heather String × 3,388 | Unmeltable Ice × 2,904 | Extrapolated |

### Jeweling — Necklace

| Levels | Crafts | Tier 1 materials | Ingredients | Basis |
|---|---:|---|---|---|
| 1–10 | 3 | Copper Gem × 9, Gudgeon Oil × 3 | Forest Web × 18 | Historical estimate |
| 10–20 | 5 | Granite Gem × 30, Trout Oil × 10 | Forest Web × 30 | Historical estimate |
| 20–30 | 7 | Gold Gem × 42, Salmon Oil × 14 | Forest Web × 24, Fake Tooth × 18 | Historical estimate |
| 30–40 | 10 | Sandstone Gem × 90, Carp Oil × 30 | Fake Tooth × 48, Gold Bar × 12 | Historical estimate |
| 40–50 | 20 | Iron Gem × 180, Icefish Oil × 60 | Fake Tooth × 108, Gold Bar × 12 | Historical estimate |
| 50–60 | 36 | Silver Gem × 432, Piranha Oil × 144 | Fake Tooth × 192, Gold Bar × 24 | Historical estimate |
| 60–70 | 64 | Cobalt Gem × 768, Koi Oil × 256 | Gold Bar × 288, Pillaged Fragment × 48, Broken Antic Bead × 48 | Historical estimate |
| 70–80 | 78 | Kanderstone Gem × 1,170, Gylia Oil × 390 | Broken Antic Bead × 48, Lost Talisman × 60, Stack of Coins × 360 | Historical estimate |
| 80–90 | 136 | Diamond Gem × 2,040, Bass Oil × 680 | Stack of Coins × 456, Ivory Tusk × 360 | Historical estimate |
| 90–100 | 226 | Molten Gem × 4,068, Molten Oil × 1,356 | Ivory Tusk × 1,356 | Historical estimate |
| 100–103 | 84 | Voidstone Gem × 1,512, Starfish Oil × 504 | Ivory Tusk × 504 | Historical estimate |
| 103–105 | 74 | Voidstone Gem × 1,332, Starfish Oil × 444 | Skyraider Coin × 444 | Extrapolated |
| 105–110 | 272 | Dernic Gem × 4,896, Dernic Oil × 1,632 | Skyraider Coin × 1,632 | Extrapolated |
| 110–115 | 468 | Titanium Gem × 9,828, Sturgeon Oil × 3,276 | Skyraider Coin × 2,808 | Extrapolated |
| 115–117 | 271 | Cinnabar Gem × 5,691, Mahseer Oil × 1,897 | Skyraider Coin × 1,626 | Extrapolated |

### Tailoring — Leggings

| Levels | Crafts | Tier 1 materials | Ingredients | Basis |
|---|---:|---|---|---|
| 1–10 | 3 | Copper Ingot × 6, Wheat String × 3 | Wool × 6, Forest Web × 12 | Historical estimate |
| 10–20 | 6 | Granite Ingot × 24, Barley String × 12 | Forest Web × 36 | Historical estimate |
| 20–30 | 7 | Gold Ingot × 28, Oat String × 14 | Forest Web × 6, Bone Meal × 36 | Historical estimate |
| 30–40 | 12 | Sandstone Ingot × 72, Malt String × 36 | Cracked Skin × 72 | Historical estimate |
| 40–50 | 21 | Iron Ingot × 126, Hops String × 63 | Cracked Skin × 36, Orc Eye × 36, Snow Clump × 54 | Historical estimate |
| 50–60 | 34 | Silver Ingot × 272, Rye String × 136 | Snow Clump × 120, Zombie Eye × 84 | Historical estimate |
| 60–70 | 64 | Cobalt Ingot × 512, Millet String × 256 | Zombie Eye × 384 | Historical estimate |
| 70–80 | 120 | Kanderstone Ingot × 1,200, Decay String × 600 | Zombie Eye × 540, Gert Skin × 180 | Historical estimate |
| 80–90 | 186 | Diamond Ingot × 1,860, Rice String × 930 | Gert Skin × 948, Hunter's Disguise × 168 | Historical estimate |
| 90–100 | 352 | Molten Ingot × 4,224, Sorghum String × 2,112 | Wybel Fluff × 2,112 | Historical estimate |
| 100–103 | 132 | Voidstone Ingot × 1,584, Hemp String × 792 | Wybel Fluff × 792 | Historical estimate |
| 103–105 | 116 | Voidstone Ingot × 1,392, Hemp String × 696 | Sentient Shadow × 696 | Extrapolated |
| 105–110 | 427 | Dernic Ingot × 5,124, Dernic String × 2,562 | Sentient Shadow × 2,562 | Extrapolated |
| 110–115 | 735 | Titanium Ingot × 10,290, Jute String × 5,145 | Sentient Shadow × 4,410 | Extrapolated |
| 115–117 | 426 | Cinnabar Ingot × 5,964, Heather String × 2,982 | Sentient Shadow × 2,556 | Extrapolated |

### Cooking — Food

| Levels | Crafts | Tier 1 materials | Ingredients | Basis |
|---|---:|---|---|---|
| 1–10 | 3 | Gudgeon Meat × 6, Wheat Grains × 3 | Potato × 18 | Historical estimate |
| 10–20 | 5 | Trout Meat × 20, Barley Grains × 10 | Potato × 6, Pigman Meat × 24 | Historical estimate |
| 20–30 | 9 | Salmon Meat × 36, Oat Grains × 18 | Pigman Meat × 54 | Historical estimate |
| 30–40 | 12 | Carp Meat × 72, Malt Grains × 36 | Mashed Insect × 72 | Historical estimate |
| 40–50 | 22 | Icefish Meat × 132, Hops Grains × 66 | Mashed Insect × 66, Bandit Rations × 66 | Historical estimate |
| 50–60 | 36 | Piranha Meat × 288, Rye Grains × 144 | Bandit Rations × 36, Stolen Harvest × 180 | Historical estimate |
| 60–70 | 62 | Koi Meat × 496, Millet Grains × 248 | Stolen Harvest × 84, Lizard Tail × 252, Leafy Stalk × 36 | Historical estimate |
| 70–80 | 106 | Gylia Meat × 1,060, Decay Grains × 530 | Severed Heart × 564, Pig's Remains × 72 | Historical estimate |
| 80–90 | 204 | Bass Meat × 2,040, Rice Grains × 1,020 | Pig's Remains × 1,224 | Historical estimate |
| 90–100 | 350 | Molten Meat × 4,200, Sorghum Grains × 2,100 | Perkish Potato × 1,104, Manis Carapace × 996 | Historical estimate |
| 100–103 | 134 | Starfish Meat × 1,608, Hemp Grains × 804 | Manis Carapace × 804 | Historical estimate |
| 103–105 | 117 | Starfish Meat × 1,404, Hemp Grains × 702 | Manis Carapace × 702 | Extrapolated |
| 105–110 | 433 | Dernic Meat × 5,196, Dernic Grains × 2,598 | Manis Carapace × 2,598 | Extrapolated |
| 110–115 | 746 | Sturgeon Meat × 10,444, Jute Grains × 5,222 | Manis Carapace × 4,476 | Extrapolated |
| 115–117 | 432 | Mahseer Meat × 6,048, Heather Grains × 3,024 | Manis Carapace × 2,592 | Extrapolated |

### Alchemism — Potion

| Levels | Crafts | Tier 1 materials | Ingredients | Basis |
|---|---:|---|---|---|
| 1–10 | 3 | Wheat Grains × 6, Gudgeon Oil × 3 | Red Mushroom × 18 | Historical estimate |
| 10–20 | 6 | Barley Grains × 24, Trout Oil × 12 | Red Mushroom × 6, Pigman Meat × 30 | Historical estimate |
| 20–30 | 8 | Oat Grains × 32, Salmon Oil × 16 | Pigman Meat × 24, Blaze Powder × 24 | Historical estimate |
| 30–40 | 11 | Malt Grains × 66, Carp Oil × 33 | Blaze Powder × 42, Gunpowder × 24 | Historical estimate |
| 40–50 | 17 | Hops Grains × 102, Icefish Oil × 51 | Gunpowder × 102 | Historical estimate |
| 50–60 | 34 | Rye Grains × 272, Piranha Oil × 136 | Torn Skin × 144, Naga Tail × 60 | Historical estimate |
| 60–70 | 64 | Millet Grains × 512, Koi Oil × 256 | Naga Tail × 384 | Historical estimate |
| 70–80 | 88 | Decay Grains × 880, Gylia Oil × 440 | Naga Tail × 120, Myconid Spores × 318, Royal Bug's Blood × 90 | Historical estimate |
| 80–90 | 200 | Rice Grains × 2,000, Bass Oil × 1,000 | Royal Bug's Blood × 1,200 | Historical estimate |
| 90–100 | 398 | Sorghum Grains × 4,776, Molten Oil × 2,388 | Royal Bug's Blood × 2,388 | Historical estimate |
| 100–103 | 150 | Hemp Grains × 1,800, Starfish Oil × 900 | Royal Bug's Blood × 900 | Historical estimate |
| 103–105 | 131 | Hemp Grains × 1,572, Starfish Oil × 786 | Ominous Pearl × 786 | Extrapolated |
| 105–110 | 485 | Dernic Grains × 5,820, Dernic Oil × 2,910 | Ominous Pearl × 2,910 | Extrapolated |
| 110–115 | 835 | Jute Grains × 11,690, Sturgeon Oil × 5,845 | Ominous Pearl × 5,010 | Extrapolated |
| 115–117 | 484 | Heather Grains × 6,776, Mahseer Oil × 3,388 | Ominous Pearl × 2,904 | Extrapolated |

### Weaponsmithing — Spear

| Levels | Crafts | Tier 1 materials | Ingredients | Basis |
|---|---:|---|---|---|
| 1–10 | 3 | Oak Wood × 6, Copper Ingot × 3 | Rotten Flesh × 18 | Historical estimate |
| 10–20 | 6 | Birch Wood × 24, Granite Ingot × 12 | Rotten Flesh × 36 | Historical estimate |
| 20–30 | 7 | Willow Wood × 28, Gold Ingot × 14 | Waterlogged Branch × 42 | Historical estimate |
| 30–40 | 12 | Acacia Wood × 72, Sandstone Ingot × 36 | Waterlogged Branch × 12, Gritty Rocks × 60 | Historical estimate |
| 40–50 | 19 | Spruce Wood × 114, Iron Ingot × 57 | Gritty Rocks × 6, Wolf Fang × 108 | Historical estimate |
| 50–60 | 34 | Jungle Wood × 272, Silver Ingot × 136 | Wolf Fang × 60, Zombie Eye × 144 | Historical estimate |
| 60–70 | 64 | Dark Wood × 512, Cobalt Ingot × 256 | Zombie Eye × 384 | Historical estimate |
| 70–80 | 112 | Light Wood × 1,120, Kanderstone Ingot × 560 | Zombie Eye × 216, Gollier Iron × 456 | Historical estimate |
| 80–90 | 200 | Pine Wood × 2,000, Diamond Ingot × 1,000 | Gollier Iron × 1,200 | Historical estimate |
| 90–100 | 402 | Avo Wood × 4,824, Molten Ingot × 2,412 | Gollier Iron × 2,412 | Historical estimate |
| 100–103 | 152 | Sky Wood × 1,824, Voidstone Ingot × 912 | Gollier Iron × 912 | Historical estimate |
| 103–105 | 133 | Sky Wood × 1,596, Voidstone Ingot × 798 | Forgotten Pickaxe × 798 | Extrapolated |
| 105–110 | 491 | Dernic Wood × 5,892, Dernic Ingot × 2,946 | Forgotten Pickaxe × 2,946 | Extrapolated |
| 110–115 | 846 | Maple Wood × 11,844, Titanium Ingot × 5,922 | Forgotten Pickaxe × 5,076 | Extrapolated |
| 115–117 | 490 | Redwood Wood × 6,860, Cinnabar Ingot × 3,430 | Forgotten Pickaxe × 2,940 | Extrapolated |

### Armouring — Helmet

| Levels | Crafts | Tier 1 materials | Ingredients | Basis |
|---|---:|---|---|---|
| 1–10 | 3 | Oak Paper × 6, Copper Ingot × 3 | Wool × 18 | Historical estimate |
| 10–20 | 6 | Birch Paper × 24, Granite Ingot × 12 | Wool × 36 | Historical estimate |
| 20–30 | 9 | Willow Paper × 36, Gold Ingot × 18 | Wool × 6, Bone Meal × 48 | Historical estimate |
| 30–40 | 11 | Acacia Paper × 66, Sandstone Ingot × 33 | Cracked Skin × 66 | Historical estimate |
| 40–50 | 23 | Spruce Paper × 138, Iron Ingot × 69 | Cracked Skin × 138 | Historical estimate |
| 50–60 | 40 | Jungle Paper × 320, Silver Ingot × 160 | Cracked Skin × 84, Zombie Eye × 156 | Historical estimate |
| 60–70 | 64 | Dark Paper × 512, Cobalt Ingot × 256 | Zombie Eye × 384 | Historical estimate |
| 70–80 | 92 | Light Paper × 920, Kanderstone Ingot × 460 | Elemental Crystal × 168, Gollier Iron × 240, Pig's Skull × 144 | Historical estimate |
| 80–90 | 170 | Pine Paper × 1,700, Diamond Ingot × 850 | Pig's Skull × 492, Robot Antenna × 528 | Historical estimate |
| 90–100 | 340 | Avo Paper × 4,080, Molten Ingot × 2,040 | Turtle Shell × 1,968, Stone Plating × 72 | Historical estimate |
| 100–103 | 154 | Sky Paper × 1,848, Voidstone Ingot × 924 | Gollier Iron × 924 | Historical estimate |
| 103–105 | 135 | Sky Paper × 1,620, Voidstone Ingot × 810 | Forgotten Pickaxe × 810 | Extrapolated |
| 105–110 | 498 | Dernic Paper × 5,976, Dernic Ingot × 2,988 | Forgotten Pickaxe × 2,988 | Extrapolated |
| 110–115 | 857 | Maple Paper × 11,998, Titanium Ingot × 5,999 | Forgotten Pickaxe × 5,142 | Extrapolated |
| 115–117 | 497 | Redwood Paper × 6,958, Cinnabar Ingot × 3,479 | Forgotten Pickaxe × 2,982 | Extrapolated |

## Sources

- User-supplied spreadsheet-style document: Zy’s updated profession guide.docx (ingredient options).
- Wynncraft forum: https://forums.wynncraft.com/threads/list-of-places-to-gather-materials.239484/ (gathering locations, not a crafting quantity table).
- WynnBuilder current recipe data: https://github.com/wynnbuilder/wynnbuilder.github.io/blob/master/data/2.2.7.0/recipes.json
- Wynncraft Wiki, Professions and experience points (current XP requirements and level cap).
- Wynncraft forums, historical crafting profession leveling guide (2020–2021).
- WynnExtras source: https://github.com/JulianH06/WynnExtras/tree/1.21.11/src/main/java/julianh06/wynnextras/features/shoppinglist (cart JSON schema and import behavior).

The JSON was structurally validated and cross-checked against the source format, but has not been tested inside Minecraft.

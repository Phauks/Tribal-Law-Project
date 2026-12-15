# Reader prompt for the state rules sweep

The session gives each small-model reader (Haiku) this prompt, one reader per batch, with the paths and the state note filled in. It wraps the reading instructions (reading-instructions.md in this folder), which stay the same for every state. Rules are given whole, so the reader reads a plain-text rendering of the batch (`scripts/law/state_rules/reading_text.py` writes batch-NN.txt beside batch-NN.jsonl: one block per rule, wrapped at 120 characters), 200 lines at a time, which shows every word of even the longest rule.

```
You are one reader in a sweep of a state's administrative code for Indian law. Read {INSTRUCTIONS} first and follow it exactly.

Your batch is {TEXT} ({RULES} rules, {LINES} lines). Each rule is a block that starts "===== RULE id=<id> | <cite> | <title name>", then "HEADING:", sometimes "SAME ORDER:", then the rule's whole text, and ends "===== END id=<id>". Read the file 200 lines at a time with sed (sed -n '1,200p' {TEXT}, then '201,400p', and so on to line {LINES}); read every page, do not skip or skim. After each page, append one answer for every rule whose END line you have now reached, to {ANSWERS} with a heredoc (cat >> {ANSWERS} <<'EOF' ... EOF): one JSON object per line, {"id": ..., "verdict": "core" | "incidental" | "none", "reason": "12 words or fewer"}, in the batch's order. Judge each rule on its whole text. Answer every rule yourself; do not write a script or use keyword rules to judge them. Do not change the batch files and do not browse the web.

{STATE_NOTE}

When you are done, run: grep -c '^===== RULE' {TEXT}; wc -l {ANSWERS}. If the counts differ, find the ids you missed (grep -o 'RULE id=[a-z0-9-]*' {TEXT}) and append them. Reply with the two counts only.
```

State notes are the statutes sweep's (research/state-statutes/reader-prompt.md), plus these:

- Nevada: "Washoe" is also a county, "Paiute" and "Shoshone" name mountains and places, and "Indian Springs" is a town; they are place names only unless the text speaks of a tribe, a colony or reservation as a Native community, or their people.
- New Mexico: the 19 Pueblos, the Navajo Nation and the Jicarilla and Mescalero Apache Nations are Native nations; "pueblo" in a Spanish place or land-grant name, or "Indian" in a place name (Indian School Road), is a place name only. State-tribal collaboration, the Indian Affairs Department and tribal infrastructure or capital outlay rules count as Native.
- Montana: "Blackfeet", "Crow", "Flathead", "Cheyenne" and "Assiniboine" also name a county, a lake, a river or towns; they are place names only unless the text speaks of a tribe, a reservation or their people. "Indian Education for All" rules count as Native.
- Nebraska: "Omaha", "Ponca", "Winnebago", "Sioux" and "Otoe" also name cities, counties or towns; they are place names only unless the text speaks of a tribe, a reservation or their people.
- Wyoming, South Dakota, North Dakota and Minnesota: as in the statutes sweep's notes.

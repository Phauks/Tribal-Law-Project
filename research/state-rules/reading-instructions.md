# Reading instructions: is this state administrative rule Indian law?

These are the instructions the small-model readers follow in the state rules sweep (scripts/law/state_rules/). They are the state statutes sweep's instructions (research/state-statutes/reading-instructions.md) with rules in place of statutes. Each rule is given whole: nothing is cut for the reader.

You will read one batch file of a state administrative code's sections (JSON lines). Each line has `id`, `cite` (the rule's number), `title_name` (the title, agency, chapter or part it sits in), `heading`, `same_law_headings` (headings of up to three other rules adopted by the same rule-making order, for context only), and `text` (the rule's whole text).

For every line, decide one verdict:

- `core`: the rule's subject is Native nations or Native people as such. Examples: rules carrying out a state Indian child welfare act or the federal Indian Child Welfare Act (including their definitions and notice rules), tribal-state gaming compact rules, rules on tribal fishing, hunting or gathering rights, taxation of tribal members, tribal businesses or Indian country, tribal motor vehicle plates, recognition of tribal court orders, a state Indian affairs office or commission, government-to-government consultation with tribes, Native cultural resources, burial sites and repatriation, Native language or education programs, tribal health programs (Indian Health Service, tribal clinics) as such.
- `incidental`: the rule is about something else but gives a Native nation, tribal government, tribal court, tribal agency, tribal member or Indian land a specific legal role, right, duty, exemption or mention with legal effect. Examples: a federally recognized tribe listed among eligible grantees or applicants; a notice or copy that must go to tribes; a definition of "local government" or "public agency" that includes tribes; tribal police counted as law enforcement; a tribal ID card accepted as identification; a fee exemption for tribal members; tribal land treated differently in a permit rule.
- `none`: no legal effect on Native nations or Native people. This includes: the word used in another sense (a hotel or campground "reservation", a water or budget "allotment", "native" plants, fish, seed or species, "the nation" meaning the United States, "tribal" or "nation" in an unrelated name); place names only (a county, city, river, lake, road or school district named for a nation); historic names with no rule about Native people; demographic categories listed only for statistics or forms (a list of race categories with "American Indian" among them, with no rule attached to it).

Judge the text, not the other headings. A rule that only defines or cross-references an Indian law act or rule counts as `core` if that act or rule is Indian law. So does a rule of a chapter whose own name (`title_name`) is about Native nations or Native people, such as a definition or procedure rule of a chapter on Indian child welfare or tribal consultation: it is part of that Indian law, even if its own words name no Native term.

Write your answers to the output file named in your task, one JSON object per line, in the same order as the batch, with exactly these keys:

```
{"id": "s123", "verdict": "core", "reason": "Indian child welfare notice rule for tribes"}
```

Keep each reason to 12 words or fewer. Answer every line; do not skip any. Do not browse the web. Do not change the batch file.

# Treaty readings

`2026-12-23-readings.jsonl` holds one line for each of 695 treaties and agreements in the project. On December 23, 2026, AI readers read the whole text of each one, with its supplements and signatures as far as the copy holds them, and wrote down:

- `signed` and `place`: when and where it was signed, as the text gives them.
- `parties`: each party the text names, with the nations it is part of today, how sure the reader is and why. `historical` is true when the party is a band or nation that is now part of one or more nations.
- `not_linked`: peoples the text names that weren't parties, or that match no one nation today, with the reason.
- `issues`: each place where the record, its title or its stored text differs from the treaty.
- `profile_links`: whether the nation profiles that list the treaty agree with the reading.
- `summary`: a draft. No person has checked it, and the site doesn't show it.

`scripts/law/apply_treaty_readings.py` puts part of this into the records:

- Full signing dates.
- 9 treaties taken off nation profiles because the text shows the nation's people weren't a party.
- 11 treaties added where the text names the nation or band.
- 85 treaties added on January 1, 2027, where the reading and the Oklahoma State University database's successor list both match the nation to a party. 52 went in at medium confidence and 33, where the reader was less sure, at low. Four more matches stay out because the reader's own words speak against them (`DOUBTED` in the script).
- The Nooksack and Samish links to the Treaty of Point Elliott now say that the treaty doesn't name either people, and what the courts and the Indian Claims Commission decided.

The readings disagree with other links and suggest more. Those turn on which nations descend from a historic one, such as which Potawatomi nations descend from a single Indiana band. The treaties don't settle that. The database's own list also names about 500 more pairs, mostly every Chippewa nation for a treaty that one Chippewa group signed, and the readings don't support those. They wait for a person to decide.

Many stored copies end before the last page of the treaty. The `issues` with `stored text`, `file` or `text` in `field` name the missing pages.

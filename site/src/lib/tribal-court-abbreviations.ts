/**
 * Tribal courts' names as a citation's parenthetical shortens them, such as
 * "Navajo Nation Sup. Ct." and "Fort Peck Ct. App." (Indigo Book R10.1.3),
 * for the list of Tribal court opinions that cite a case
 * (src/lib/server/cited-by-tribal-courts.ts). The table in
 * court-abbreviations.ts has no Tribal courts.
 *
 * A nation's long name is cut to the part readers know it by, and goes
 * before the court: "Court of Appeals of the Confederated Tribes of the
 * Grand Ronde Community" becomes "Grand Ronde Ct. App.".
 */

/** Names that put the nation after the court, or hold more of the nation's name than a citation needs. The first that matches is used. */
const nationNames: [RegExp, string][] = [
	[/^(.+) of the Confederated Tribes of the Grand Ronde Community$/, 'Grand Ronde $1'],
	[/^(.+) of the Confederated Salish and Kootenai Tribes$/, 'Confederated Salish & Kootenai $1'],
	[/^(.+) of the Hopi Tribe$/, 'Hopi $1'],
	[/^(.+) of the Mohegan Tribe$/, 'Mohegan $1'],
	[/^(.+) of the Little Traverse (?:Bay )?Bands of Odawa Indians$/, 'Little Traverse Bay Bands $1'],
	[/^Little Traverse Bay Bands of Odawa Indians (.+)$/, 'Little Traverse Bay Bands $1'],
	[/^Grand Traverse Band of Ottawa and Chippewa Indians (.+)$/, 'Grand Traverse Band $1'],
	[/^Little River Band of Ottawa Indians (.+)$/, 'Little River Band $1'],
	[/^Leech Lake Band of Ojibwe (.+)$/, 'Leech Lake Band $1'],
	[/^White Earth Band of Chippewa (.+)$/, 'White Earth Band $1'],
	[/^Eastern Band of Cherokee Indians (?:Cherokee )?(.+)$/, 'E. Band of Cherokee $1'],
	[/^Oneida Tribal Judicial System, (.+)$/, 'Oneida $1'],
	[/^Shoshone and Arapaho (.+)$/, 'Shoshone & Arapaho $1']
];

const courtWords: [RegExp, string][] = [
	[/\bCourt of Appeals\b/, 'Ct. App.'],
	[/\bAppellate Court\b/, 'App. Ct.'],
	[/\bSupreme Court\b/, 'Sup. Ct.'],
	[/\bDistrict Court\b/, 'Dist. Ct.'],
	[/\bFamily Court\b/, 'Fam. Ct.'],
	[/\bChildren[’']s Court\b/, 'Child. Ct.'],
	[/\bJudicial Appeals Tribunal\b/, 'Jud. App. Trib.'],
	[/\bCourt, Appellate Division\b/, 'Ct. App. Div.'],
	[/\bCourt\b/, 'Ct.']
];

export function abbreviatedTribalCourt(name: string): string {
	let short = name.trim();
	const nation = nationNames.find(([pattern]) => pattern.test(short));
	if (nation) short = short.replace(...nation);
	for (const [pattern, abbreviation] of courtWords) short = short.replace(pattern, abbreviation);
	return short;
}

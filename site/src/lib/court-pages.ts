/**
 * Each court's page address, from the name a record or an opinion gives it
 * (Trevor, Nov. 24, 2026: pages for the courts the site names, design
 * /mnt/project-files/design/stub-pages/). One court can be named several
 * ways ("9th Cir.", "U.S. Court of Appeals for the Ninth Circuit"), so a
 * name is first put in one form, and the page's address is made from that.
 *
 * Shared by the build, which makes the pages (src/lib/server/courts.ts), and
 * the pages that link a court's name to its page.
 */

import { stateAbbreviations } from './court-abbreviations.ts';

const ordinalWords: Record<string, string> = {
	'1st': 'First',
	'2d': 'Second',
	'2nd': 'Second',
	'3d': 'Third',
	'3rd': 'Third',
	'4th': 'Fourth',
	'5th': 'Fifth',
	'6th': 'Sixth',
	'7th': 'Seventh',
	'8th': 'Eighth',
	'9th': 'Ninth',
	'10th': 'Tenth',
	'11th': 'Eleventh',
	'd.c.': 'District of Columbia',
	'fed.': 'Federal'
};

const districtParts: Record<string, string> = { N: 'Northern', S: 'Southern', E: 'Eastern', W: 'Western', C: 'Central', M: 'Middle' };

/** "Okla." to "Oklahoma", as the Indigo Book abbreviates the states in a court's name (src/lib/court-abbreviations.ts). */
const stateNamed: Record<string, string> = Object.fromEntries(Object.entries(stateAbbreviations).map(([name, short]) => [short, name]));

const supremeCourt = /^(?:Supreme Court of the United States|U\.S\. Supreme Court)$/;

/** A court's name in one form: "9th Cir." and "U.S. Court of Appeals for the Ninth Circuit" are both "United States Court of Appeals for the Ninth Circuit". */
export function courtName(name: string): string {
	// Two courts' names were recorded with a part cut off.
	const text = name
		.trim()
		.replace(/\s+/g, ' ')
		.replace(/^nited States /, 'United States ')
		.replace(/^(United States Court of Appeals for the (?:First|Second|Third|Fourth|Fifth|Sixth|Seventh|Eighth|Ninth|Tenth|Eleventh|Federal|District of Columbia))$/, '$1 Circuit');
	const circuit = /^(\d{1,2}(?:st|d|nd|rd|th)|D\.C\.|Fed\.) Cir\.$/i.exec(text);
	if (circuit) {
		const word = ordinalWords[circuit[1].toLowerCase()];
		if (word) return `United States Court of Appeals for the ${word} Circuit`;
	}
	const appeals = /^(?:United States|U\.S\.) Court of Appeals for the (.+?) Circuit$/i.exec(text);
	if (appeals) {
		const word = ordinalWords[appeals[1].toLowerCase()] ?? appeals[1];
		return `United States Court of Appeals for the ${word} Circuit`;
	}
	if (text === 'Fed. Cl.') return 'United States Court of Federal Claims';
	const shortDistrict = /^([NSEWCM])\.D\. ([A-Z][A-Za-z. ]+)$/.exec(text);
	const shortState = shortDistrict ? stateNamed[shortDistrict[2]] : undefined;
	if (shortDistrict && shortState) return `United States District Court for the ${districtParts[shortDistrict[1]]} District of ${shortState}`;
	const district = /^U\.S\. District Court, ([NSEWCM])\.D\. (.+)$/.exec(text);
	if (district) return `United States District Court for the ${districtParts[district[1]]} District of ${district[2]}`;
	// A state's courts are named two ways round; the site calls them "Supreme Court of Alaska" and "Alaska Court of Appeals".
	const stateCourt = /^(.+) Supreme Court$/.exec(text) ?? /^Supreme Court of the State of (.+)$/.exec(text);
	if (stateCourt && Object.hasOwn(stateAbbreviations, stateCourt[1])) return `Supreme Court of ${stateCourt[1]}`;
	const appealsCourt = /^Court of Appeals of ([A-Z][A-Za-z ]+)$/.exec(text);
	if (appealsCourt && Object.hasOwn(stateAbbreviations, appealsCourt[1])) return `${appealsCourt[1]} Court of Appeals`;
	if (text === 'New York State Court of Claims') return 'New York Court of Claims';
	return text;
}

/** The part of a court's address after /courts/. */
export function courtKey(name: string): string {
	return plainCourtKey(courtName(name));
}

/** The same made from a name as it is written, for addresses used before the name was put in one form. */
export function plainCourtKey(name: string): string {
	return name
		.normalize('NFD')
		.replace(/[̀-ͯ]/g, '')
		.toLowerCase()
		.replace(/&/g, ' and ')
		.replace(/[^a-z0-9]+/g, '-')
		.replace(/^-+|-+$/g, '');
}

/**
 * The page for a court the site names: the Supreme Court's own pages for the
 * Supreme Court of the United States, else /courts/<key>. Every court a case
 * record or a Tribal court opinion names has a page, so the address is
 * always one the site has.
 */
export function courtPagePath(name: string | undefined): string | undefined {
	if (!name?.trim()) return undefined;
	if (supremeCourt.test(name.trim())) return '/supreme-court';
	const key = courtKey(name);
	return key ? `/courts/${key}` : undefined;
}

/**
 * A court's value in the Court filter of /cases/federal-courts and
 * /cases/state-courts, such as "ninth-circuit", made as those lists make it
 * (src/lib/server/browse-collections.ts, shortCourt).
 */
export function courtFilterValue(name: string): string {
	const short = courtName(name)
		.replace(/^United States Court of Appeals for the /, '')
		.replace(/^United States District Court for the /, '')
		.replace(/^United States /, 'U.S. ');
	return plainCourtKey(short);
}

/** Whether a name is the Supreme Court of the United States, which has its own pages. */
export function isSupremeCourt(name: string): boolean {
	return supremeCourt.test(name.trim());
}

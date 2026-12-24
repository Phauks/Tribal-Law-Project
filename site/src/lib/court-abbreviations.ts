/**
 * Courts' names as the Indigo Book abbreviates them in a citation's
 * parenthetical (Indigo Book R10.1.3 and Table T1), such as "9th Cir." and
 * "Okla. Crim. App.". A source record keeps the court's full name; the
 * citation prints the abbreviation.
 *
 * Shared by the website (src/lib/server/case-citations.ts,
 * record-citations.ts) and the book (pdf/pipeline/citations.mjs), so both
 * cite a case alike. It imports nothing, so Node.js can load it as it is.
 */

const ordinals: Record<string, string> = {
	first: '1st',
	second: '2d',
	third: '3d',
	fourth: '4th',
	fifth: '5th',
	sixth: '6th',
	seventh: '7th',
	eighth: '8th',
	ninth: '9th',
	tenth: '10th',
	eleventh: '11th',
	federal: 'Fed.',
	'district of columbia': 'D.C.',
	'd.c.': 'D.C.'
};

/** Each state and territory as Table T1 abbreviates it. */
export const stateAbbreviations: Record<string, string> = {
	Alabama: 'Ala.',
	Alaska: 'Alaska',
	Arizona: 'Ariz.',
	Arkansas: 'Ark.',
	California: 'Cal.',
	Colorado: 'Colo.',
	Connecticut: 'Conn.',
	Delaware: 'Del.',
	Florida: 'Fla.',
	Georgia: 'Ga.',
	Guam: 'Guam',
	Hawaii: 'Haw.',
	Idaho: 'Idaho',
	Illinois: 'Ill.',
	Indiana: 'Ind.',
	Iowa: 'Iowa',
	Kansas: 'Kan.',
	Kentucky: 'Ky.',
	Louisiana: 'La.',
	Maine: 'Me.',
	Maryland: 'Md.',
	Massachusetts: 'Mass.',
	Michigan: 'Mich.',
	Minnesota: 'Minn.',
	Mississippi: 'Miss.',
	Missouri: 'Mo.',
	Montana: 'Mont.',
	Nebraska: 'Neb.',
	Nevada: 'Nev.',
	'New Hampshire': 'N.H.',
	'New Jersey': 'N.J.',
	'New Mexico': 'N.M.',
	'New York': 'N.Y.',
	'North Carolina': 'N.C.',
	'North Dakota': 'N.D.',
	Ohio: 'Ohio',
	Oklahoma: 'Okla.',
	Oregon: 'Or.',
	Pennsylvania: 'Pa.',
	'Puerto Rico': 'P.R.',
	'Rhode Island': 'R.I.',
	'South Carolina': 'S.C.',
	'South Dakota': 'S.D.',
	Tennessee: 'Tenn.',
	Texas: 'Tex.',
	Utah: 'Utah',
	Vermont: 'Vt.',
	Virginia: 'Va.',
	Washington: 'Wash.',
	'West Virginia': 'W. Va.',
	Wisconsin: 'Wis.',
	Wyoming: 'Wyo.'
};

const stateNames = Object.keys(stateAbbreviations)
	.sort((first, second) => second.length - first.length)
	.join('|');

type Abbreviate = (...parts: string[]) => string | null | undefined;

/**
 * A district court's place: "D. Mont.", or "N.D. Cal." for a part of a state.
 * Single capitals stand together (Indigo Book R10.1.3 and Table T1), so New
 * Mexico's is "D.N.M." and the Southern District of New York's "S.D.N.Y.".
 */
const district = (prefix: string, part: string | undefined, state: string): string | null => {
	const short = stateAbbreviations[state];
	if (!short) return null;
	const space = /^(?:[A-Z]\.)+$/.test(short) ? '' : ' ';
	return `${prefix}${part ? `${part[0]}.` : ''}D.${space}${short}`;
};

/** A court named "Court of Appeals of X" or "X Court of Appeals". New York's and Maryland's are the state's highest court. */
const courtOfAppeals = (state: string): string => {
	const short = stateAbbreviations[state];
	return state === 'New York' || state === 'Maryland' ? short : `${short} Ct. App.`;
};

const highestCourt = (state: string): string => (state === 'New York' ? 'N.Y. Sup. Ct.' : stateAbbreviations[state]);

const state = (pattern: string) => new RegExp(pattern.replaceAll('<state>', `(${stateNames})`));

const courts: [RegExp, Abbreviate][] = [
	[/^Supreme Court of the United States$/, () => ''],
	[
		/^(?:United States|U\.S\.) (?:Circuit )?Court of Appeals for the (.+?)(?: Circuit)?$/i,
		(name) => {
			const ordinal = ordinals[name.toLowerCase()];
			return ordinal ? `${ordinal} Cir.` : null;
		}
	],
	[/^(\d{1,2}(?:st|d|nd|rd|th)|D\.C\.|Fed\.) Cir\.$/, (circuit) => `${circuit.replace('nd', 'd').replace('rd', 'd')} Cir.`],
	// The appeals court of the District before 1934, cited as its successor is.
	[/^Court of Appeals of the District of Columbia$/, () => 'D.C. Cir.'],
	[/^District of Columbia Court of Appeals$/, () => 'D.C.'],
	[/^United States Court of Federal Claims$/, () => 'Fed. Cl.'],
	[/^United States Claims Court$/, () => 'Cl. Ct.'],
	[/^United States Court of Claims$/, () => 'Ct. Cl.'],
	[/^United States Court of Customs and Patent Appeals$/, () => 'C.C.P.A.'],
	[/^United States Customs Court$/, () => 'Cust. Ct.'],
	[/^United States Judicial Panel on Multidistrict Litigation$/, () => 'J.P.M.L.'],
	[/^(?:United States|U\.S\.) District Court for the District of Columbia$/, () => 'D.D.C.'],
	[/^(?:United States|U\.S\.) District Court for the (?:(Northern|Southern|Eastern|Western|Central|Middle) )?District of (.+)$/, (part, place) => district('', part, place)],
	[/^U\.S\. District Court, ([NSEWCM])\.D\. (.+)$/, (part, place) => district('', part, place)],
	[/^United States Circuit Court (?:of|for) the District of Columbia$/, () => 'C.C.D.C.'],
	[/^United States Circuit Court for the (?:(Northern|Southern|Eastern|Western|Central|Middle) )?District of (.+)$/, (part, place) => district('C.C.', part, place)],
	[/^Supreme Court of the Commonwealth of the Northern Mariana Islands$/, () => 'N. Mar. I.'],
	[/^District Court for the Northern Mariana Islands$/, () => 'D. N. Mar. I.'],
	[/^Supreme Court of the Virgin Islands$/, () => 'V.I.'],
	[/^District Court of the Virgin Islands$/, () => 'D.V.I.'],
	[/^Court of Appeals of Indian Territory$/, () => 'Indian Terr.'],
	[/^Supreme Court of Dakota$/, () => 'Dakota'],
	[/^New York Supreme Court, Appellate Division$/, () => 'N.Y. App. Div.'],
	[/^New York Supreme Court, General Term$/, () => 'N.Y. Gen. Term'],
	[/^New York (?:State )?Court of Claims$/, () => 'N.Y. Ct. Cl.'],
	[/^Oklahoma Court of Criminal Appeals$/, () => 'Okla. Crim. App.'],
	[/^Oklahoma Court of Civil Appeals$/, () => 'Okla. Civ. App.'],
	[/^Texas Courts? of Appeals$/, () => 'Tex. App.'],
	[/^Texas Courts? of Civil Appeals$/, () => 'Tex. Civ. App.'],
	[/^Texas Court of Criminal Appeals$/, () => 'Tex. Crim. App.'],
	[/^(?:District )?Court of Appeal of the State of California$/, () => 'Cal. Ct. App.'],
	[/^Court of Appeal, .+ District, California$/, () => 'Cal. Ct. App.'],
	[/^California Court of Appeal(?:,.*)?$/, () => 'Cal. Ct. App.'],
	[/^Appellate Division of the Superior Court of the State of California$/, () => "Cal. App. Dep't Super. Ct."],
	[/^Florida District Court of Appeal$/, () => 'Fla. Dist. Ct. App.'],
	[/^Louisiana Court of Appeal$/, () => 'La. Ct. App.'],
	[/^Connecticut Appellate Court$/, () => 'Conn. App. Ct.'],
	[/^Illinois Appellate Court$/, () => 'Ill. App. Ct.'],
	[/^Appellate Court of Indiana$/, () => 'Ind. App.'],
	[/^Massachusetts Appeals Court$/, () => 'Mass. App. Ct.'],
	[/^Massachusetts Superior Court$/, () => 'Mass. Super. Ct.'],
	[/^Hawaii Intermediate Court of Appeals$/, () => 'Haw. Ct. App.'],
	[/^New Jersey Superior Court, Appellate Division$/, () => 'N.J. Super. Ct. App. Div.'],
	[/^New Jersey Superior Court, Law Division$/, () => 'N.J. Super. Ct. Law Div.'],
	[/^Court of Special Appeals of Maryland$/, () => 'Md. Ct. Spec. App.'],
	[/^Commonwealth Court of Pennsylvania$/, () => 'Pa. Commw. Ct.'],
	[/^Superior Court of Pennsylvania$/, () => 'Pa. Super. Ct.'],
	[/^Oregon Tax Court$/, () => 'Or. T.C.'],
	[/^High Court of Errors and Appeals of Mississippi$/, () => 'Miss.'],
	[/^Supreme Court of Appeals of (Virginia|West Virginia)$/, (place) => stateAbbreviations[place]],
	[/^(Maine|Massachusetts) Supreme Judicial Court$/, (place) => stateAbbreviations[place]],
	[/^Supreme Court of the (?:State|Republic|Kingdom|Territory) of Hawaii$/, () => 'Haw.'],
	[state('^Supreme Court of <state>$'), highestCourt],
	[state('^<state> Supreme Court$'), highestCourt],
	[state('^Court of Appeals of <state>(?:, Division \\d)?$'), courtOfAppeals],
	[state('^<state> Court of Appeals(?:,.*)?$'), courtOfAppeals]
];

/** The Indigo Book abbreviation of a court's name: "" for the Supreme Court of the United States, undefined when there is no rule for the court. */
export function abbreviatedCourt(name: string): string | undefined {
	for (const [pattern, abbreviate] of courts) {
		const match = pattern.exec(name.trim());
		if (!match) continue;
		const short = abbreviate(...match.slice(1));
		if (short !== null && short !== undefined) return short;
	}
	return undefined;
}

const letters = (text: string) => text.replace(/[^a-z]/gi, '').toLowerCase();

/**
 * The court as a case's parenthetical gives it after its reporter. What the
 * reporter's own name already says is left out (Indigo Book R10.1.3): a case
 * in "Okla." needs no court, one in "N.M." from the state's court of appeals
 * needs only "Ct. App.", and one in "P.3d" needs "Okla." or "N.M. Ct. App.".
 */
export function courtAfterReporter(short: string, reporter: string | undefined): string {
	if (!short || !reporter) return short;
	const inReporter = letters(reporter.replace(/\s*\d+(?:d|th|st)$/i, ''));
	if (inReporter === letters(short)) return '';
	const place = Object.values(stateAbbreviations).find((abbreviation) => short === abbreviation || short.startsWith(`${abbreviation} `));
	if (!place) return short;
	const [first] = reporter.split(/\s(?=[A-Z\d])/);
	const named = letters(reporter).startsWith(letters(place)) && (letters(first) === letters(place) || place.includes(' '));
	if (!named) return short;
	const rest = short.slice(place.length).trim();
	// A reporter of appeals decisions, such as "Wash. App.", names the court as well as the state.
	return /\bApp\./.test(reporter) && /App\./.test(rest) ? '' : rest;
}

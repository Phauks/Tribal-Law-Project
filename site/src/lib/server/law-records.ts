/**
 * What to call a law, treaty, case or order in a list or a heading, and its
 * page on this site: a court case at /cases/<key>, a law, treaty or order at
 * /laws/<key> (law-pages.ts).
 */
import { lawNames } from '../law-names.ts';
import { sources, type SourceRecord } from './content.ts';

/** The record kinds that get a page at /laws/<key>: federal laws, treaties and orders, federal agencies' own documents (opinions, enforcement actions, bulletins), Congress's own documents (hearings, reports, prints and Congressional Research Service products), state statute sections, state rules and state agencies' own documents such as attorney general opinions (Trevor, Nov. 26 and 27, 2026). */
const lawKinds = new Set(['federal-statute', 'federal-regulation', 'federal-register-notice', 'federal-agency-document', 'congressional-document', 'executive-order', 'state-statute', 'state-regulation', 'state-agency-document']);

export function isLawRecord(record: SourceRecord): boolean {
	const type = (record.citation as { type?: string }).type;
	return lawKinds.has(record.kind) || (record.kind === 'intergovernmental-agreement' && type === 'treaty');
}

export function isCaseRecord(record: SourceRecord): boolean {
	return (record.citation as { type?: string }).type === 'legal_case' && Boolean(record.citation.title);
}

/**
 * The section of Title 25 of the Code a record of a single section is about
 * ("5304" for 25 U.S.C. § 5304, "5329" for § 5329(c)), or nothing for any
 * other record. Every Title 25 section has its own page (code-outline.ts),
 * which takes in these older records.
 */
export function titleTwentyFiveSectionOf(record: SourceRecord): string | undefined {
	const citation = record.citation as SourceRecord['citation'] & { section?: string };
	const number =
		citation['container-title'] === 'United States Code' && String(citation.volume ?? '') === '25' && citation.section
			? String(citation.section)
			: /^25 U\.S\.C\. §\s*(\S+?)(?:\s|$)/.exec(citation.title ?? '')?.[1];
	return number ? /^§*\s*([0-9]+[a-z]?(?:-[0-9]+)?)/i.exec(number.replace(/–/g, '-'))?.[1]?.toLowerCase() : undefined;
}

export function recordPageLink(key: string | undefined): string | undefined {
	const record = key ? sources().get(key) : undefined;
	if (!record) return undefined;
	if (isCaseRecord(record)) return `/cases/${key}`;
	const section = titleTwentyFiveSectionOf(record);
	if (section) return `/laws/usc-25/${section.replace(/[^0-9a-z]+/g, '-')}`;
	if (isLawRecord(record)) return `/laws/${key}`;
	return undefined;
}

function yearOf(record: SourceRecord): number | undefined {
	return record.citation.issued?.['date-parts']?.[0]?.[0];
}

/** A short title that is only an act's date or number, such as "Act of June 10, 1921" or "Pub. L. No. 103-150", which tells a reader nothing of what the act is. */
const dateOrNumberAlone = /^(?:Act of [A-Z][a-z]+\.? \d{1,2}, \d{4}(?:, ch\. \d+)?|Pub\. L\. (?:No\. )?\d+-\d+)$/;

/** Past this many characters an act's official title is too long to head its page. */
const longTitle = 200;

/** A title that is the act's own name, such as "Jicarilla Apache Tribe Water Rights Settlement Act", rather than the sentence saying what it does. */
const actsName = (title: string) => title.length <= 120 && /\bAct(?: of \d{4})?$/.test(title) && !/^(?:An act|A bill|Joint resolution|Public Law|To)\b/i.test(title);

/** The short name a law is known by, when it has one that says more than its date or number. */
export function knownName(record: SourceRecord): string | undefined {
	const citation = record.citation as SourceRecord['citation'] & { 'title-short'?: string };
	if (lawNames[record.key]) return lawNames[record.key];
	const short = citation['title-short'];
	const title = citation.title ?? '';
	// An official title of a paragraph, as an appropriations act has, is no heading; it stands under the date.
	if (!short || !dateOrNumberAlone.test(short) || title.length > longTitle) return short;
	return actsName(title) ? title : undefined;
}

/**
 * A short name: the name the law is known by (src/lib/law-names.ts), else
 * the record's short title where it has one ("Curtis Act"), a
 * treaty's title without its date and citation, with the year ("Treaty with
 * the Cherokee (1835)"), a case's name, else the record's title. A short title
 * that is only a date or a number gives way to the record's title.
 */
export function recordName(key: string): { name: string; italic?: boolean; kind?: string; what: string } {
	const record = sources().get(key);
	if (!record) return { name: key, what: 'Record' };
	const citation = record.citation as SourceRecord['citation'] & { 'title-short'?: string; type?: string };
	if (isCaseRecord(record)) return { name: citation.title ?? key, italic: true, kind: record.kind, what: 'Court case' };
	if (citation.type === 'treaty') {
		const year = yearOf(record);
		const title = citation['title-short'] ?? (citation.title ?? key).replace(/,\s+[A-Z][a-z]{2,4}\.? \d{1,2}, \d{4}.*$/, '');
		return { name: year && !title.includes(String(year)) ? `${title} (${year})` : title, kind: record.kind, what: 'Treaty' };
	}
	// A state statute section is named by its citation ("Okla. Stat. tit. 10, § 40"), which a year after it would misread as the code's edition.
	const year = record.kind === 'state-statute' || record.kind === 'state-regulation' ? undefined : yearOf(record);
	const short = knownName(record);
	return { name: short ? (year && !short.includes(String(year)) ? `${short} (${year})` : short) : (citation.title ?? key), kind: record.kind, what: 'Law' };
}

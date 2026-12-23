/**
 * Court names as the Indigo Book abbreviates them in a citation's
 * parenthetical (Indigo Book R10.1.3 and Table T1), and docket numbers in the
 * form "No. 2017-1620" (R10.1.6). A source record keeps the court's full
 * name; the citation prints the abbreviation. The Supreme Court of the United
 * States is left out when the case is in the United States Reports.
 *
 * The abbreviations are in src/lib/court-abbreviations.ts, which the book uses
 * too (pdf/pipeline/citations.mjs), so the website and the book cite a case
 * alike. Runs at build time.
 */

import { abbreviatedCourt, courtAfterReporter } from '../court-abbreviations.ts';

/** The Indigo Book abbreviation of a court's name, or the name itself when there is no rule for it. */
export function courtAbbreviation(authority: unknown, item: Record<string, unknown> = {}): unknown {
	if (typeof authority !== 'string') return authority;
	const short = abbreviatedCourt(authority);
	if (short === undefined || (short === '' && item['container-title'] !== 'U.S.')) return authority;
	const reporter = item['container-title-short'] ?? item['container-title'];
	return item.volume && typeof reporter === 'string' ? courtAfterReporter(short, reporter) : short;
}

/** A case's citation data as the citation style needs it: the court abbreviated, a docket number with "No.". */
export function caseItem(citation: Record<string, unknown>): Record<string, unknown> {
	if (citation.type !== 'legal_case') return citation;
	const item = { ...citation };
	const authority = courtAbbreviation(item.authority, item);
	if (authority) item.authority = authority;
	else delete item.authority;
	if (typeof item.number === 'string' && /^\d/.test(item.number.trim())) item.number = `No. ${item.number.trim()}`;
	return item;
}

/**
 * A case's or law's citation line and a case's court, from its source record
 * alone, for pages that list cases without building their pages
 * (case-pages.ts, courts.ts).
 */
import { abbreviatedCourt, courtAfterReporter } from '../court-abbreviations.ts';
import type { SourceRecord } from './content.ts';

/** A record's citation after its name: "146 F.3d 599 (9th Cir. 1998)", or "No. 20-cv-1 (W.D. Okla. 2020)" for a case with no reporter. */
export function citationLine(record: SourceRecord): string {
	const { volume, page, number, authority } = record.citation;
	const reporter = [volume, record.citation['container-title'], page].filter(Boolean).join(' ');
	const year = record.citation.issued?.['date-parts']?.[0]?.[0];
	const isCase = (record.citation as { type?: string }).type === 'legal_case';
	const short = isCase && authority ? abbreviatedCourt(authority) : undefined;
	if (reporter && volume && page) {
		const court = short ? courtAfterReporter(short, record.citation['container-title-short'] ?? record.citation['container-title']) : undefined;
		const dated = [court, year].filter(Boolean).join(' ');
		return `${reporter}${dated ? ` (${dated})` : ''}`;
	}
	if (number && short && year) return `${number} (${short} ${year})`;
	// A number that already carries its year in parentheses is the whole citation: "S. Misc. Doc. No. 119, 48th Cong., 1st Sess. (1884)".
	if (number && year && number.endsWith(`(${year})`)) return number;
	return [number, [authority, year].filter(Boolean).join(', ')].filter(Boolean).join(' ').trim() || (year ? String(year) : '');
}

/** The court a case record names: the citation's authority, else its author. */
export function caseCourtName(record: SourceRecord): string | undefined {
	const named = record.citation.authority ?? record.citation.author?.find((author) => author.literal)?.literal;
	return typeof named === 'string' && named.trim() ? named.trim() : undefined;
}

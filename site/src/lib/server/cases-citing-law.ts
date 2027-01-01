/**
 * The cases whose saved opinions cite a law, for "Cases that cite it" on the
 * law's page (Trevor, Dec. 23, 2026, mockup related-desktop.png in
 * design/visitor-review). research/case-opinions/law-citations.csv counts each
 * opinion's citations by key (scripts/caselaw/law_citations.py), and the
 * index that links citations in a document's text (text-link-index.ts) says
 * which page each key is, so the page and the opinions' own links agree.
 */
import { readFileSync } from 'node:fs';
import path from 'node:path';
import { courtName } from '../court-pages.ts';
import { parseCsv } from '../csv.ts';
import { repositoryRoot, sources } from './content.ts';
import { isCaseRecord } from './law-records.ts';
import { caseCourtName, citationLine } from './record-citations.ts';
import { textLinkIndex } from './text-link-index.ts';

const citationsFile = 'research/case-opinions/law-citations.csv';

/** The most cases a page lists; the Indian Reorganization Act's best known sections are cited by hundreds. */
export const casesListed = 100;

export interface CitingCase {
	key: string;
	name: string;
	/** "358 U.S. 217 (1959)". */
	citation: string;
	/** "U.S. Supreme Court". */
	court: string;
}

export interface CitingCases {
	total: number;
	/** The Supreme Court's first, then the cases that cite it most, then the newest; at most `casesListed`. */
	cases: CitingCase[];
}

interface Counted {
	times: number;
	supreme: boolean;
	date: string;
}

const supremeCourt = 'Supreme Court of the United States';
const courtLabel = (court: string) => (court === supremeCourt ? 'U.S. Supreme Court' : court.replace(/^United States /, 'U.S. '));

/** Each page's cases with how often each cites it, from the rows of the file. */
export function casesByPage(rows: Record<string, string>[], pages: Record<string, string>): Map<string, Map<string, number>> {
	const cited = new Map<string, Map<string, number>>();
	for (const { case: key, law, times } of rows) {
		// A regulation's section is a place on its part's page.
		const page = pages[law]?.replace(/#.*$/, '');
		if (!page) continue;
		const cases = cited.get(page) ?? new Map<string, number>();
		cases.set(key, (cases.get(key) ?? 0) + Number(times));
		cited.set(page, cases);
	}
	return cited;
}

let citedPages: Map<string, Map<string, number>> | undefined;

/** The cases that cite the law at an address, such as "/laws/treaty-with-the-navaho-1868", or at any of several, such as a section's number now and its number before it moved. */
export function casesCiting(...addresses: string[]): CitingCases | undefined {
	citedPages ??= casesByPage(parseCsv(readFileSync(path.join(repositoryRoot, citationsFile), 'utf8')), textLinkIndex());
	const found: (CitingCase & Counted)[] = [];
	const counts = new Map<string, number>();
	for (const address of new Set(addresses)) for (const [key, times] of citedPages.get(address) ?? []) counts.set(key, (counts.get(key) ?? 0) + times);
	for (const [key, times] of counts) {
		const record = sources().get(key);
		// Only a case with a page of its own.
		if (!record || !isCaseRecord(record)) continue;
		const court = courtName(caseCourtName(record) ?? '');
		found.push({
			key,
			name: record.citation.title!,
			citation: record.citation.volume || record.citation.number ? citationLine(record) : String(record.citation.issued?.['date-parts']?.[0]?.[0] ?? ''),
			court: courtLabel(court),
			times,
			supreme: court === supremeCourt,
			date: (record.citation.issued?.['date-parts']?.[0] ?? []).map((part) => String(part).padStart(2, '0')).join('-')
		});
	}
	if (found.length === 0) return undefined;
	found.sort((one, other) => Number(other.supreme) - Number(one.supreme) || other.times - one.times || other.date.localeCompare(one.date) || one.name.localeCompare(other.name, 'en-US'));
	return { total: found.length, cases: found.slice(0, casesListed).map(({ key, name, citation, court }) => ({ key, name, citation, court })) };
}

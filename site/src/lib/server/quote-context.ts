/**
 * Quotations in their paragraphs, read from the website's copy of the
 * source library (its sections' databases, src/lib/server/source-library.ts,
 * decision record 0051; the matching itself is src/lib/quote-context.ts).
 *
 * Readers see context only from documents the website already serves in
 * full at /copies/ (U.S. government works, nations' own laws and
 * constitutions, tribal court opinions the site shows, unless the nation has
 * chosen Cite only or Hide; src/lib/server/open-copies.ts): showing a
 * paragraph of a document anyone can open gives nothing away. A quotation whose only
 * copy is private (a Westlaw print, a journal article) gets no context on
 * the public page. The writers' quotation check looks in private copies too,
 * but reports only the few words that differ.
 */
import type { D1Database } from '@cloudflare/workers-types/index.ts';
import {
	locateQuotation,
	paragraphsOf,
	quoteContext,
	type LibraryPassageText,
	type QuoteContext,
	type QuoteDifference,
	type QuoteLocation,
	type SourceParagraph
} from '../quote-context.ts';
import { copyPath } from '../public-copies.ts';
import { inGroupsOf, placeholdersFor } from '#lib/server/database-groups.ts';
import type { LibraryDocumentKeys, OpenCopies } from './open-copies.ts';
import type { SourceLibrary } from './source-library.ts';

/** The longest quotation looked for, in characters, and the largest document read whole. */
export const longestQuotation = 3000;
const largestDocument = 3_000_000;
/** A copy this short of text is probably a summary page, such as a syllabus, not the whole opinion. */
const shortCopy = 12_000;

interface DocumentRow {
	/** The database of the library section that holds it. */
	database: D1Database;
	document_id: number;
	key: string;
	other_keys: string | null;
	served: number;
	format: string | null;
	captured: string | null;
	record_kinds: string | null;
	characters: number | null;
	title: string | null;
}

export interface QuoteSourceDocument {
	key: string;
	title: string | null;
	/** Where the website serves it, with the PDF page when known; null for a private copy. */
	path: string | null;
	captured: string | null;
	format: string | null;
	/** Whether the document is a court opinion, to say "In the opinion". */
	opinion: boolean;
	/** Characters of text in the copy, to tell a summary page from a whole opinion. */
	characters: number | null;
}

/** Asks which library documents readers can open now (src/lib/server/open-copies.ts, openCopies). */
export type OpenCopiesOf = (documents: readonly LibraryDocumentKeys[]) => Promise<OpenCopies>;

export interface FoundQuote {
	document: QuoteSourceDocument;
	context: QuoteContext;
}

export function isSourceKey(key: string): boolean {
	return /^[a-z0-9]+(?:-[a-z0-9]+)*$/.test(key) && key.length <= 200;
}

/** Which of these source records have the text of at least one document readers can open. */
export async function sourcesWithPublicText(library: SourceLibrary, keys: string[], openOf: OpenCopiesOf): Promise<string[]> {
	const wanted = [...new Set(keys.filter(isSourceKey))].slice(0, 300);
	if (wanted.length === 0) return [];
	const documents: ({ record: string } & LibraryDocumentKeys)[] = [];
	// D1 allows 100 bound values in a statement. Every section is asked at once.
	for (const group of inGroupsOf(wanted, 90)) {
		const answers = await Promise.all(
			library.map((section) =>
				section.database
					.prepare(
						`SELECT DISTINCT r.record, d.key, d.other_keys FROM citing_records r JOIN documents d ON d.document_id = r.document_id
						 WHERE d.served = 1 AND d.text_status != 'none' AND r.record IN (${placeholdersFor(group)})`
					)
					.bind(...group)
					.all<{ record: string } & LibraryDocumentKeys>()
			)
		);
		for (const answer of answers) documents.push(...answer.results);
	}
	const open = await openOf(documents);
	const found = new Set(documents.filter((document) => open.isOpen(document)).map((document) => document.record));
	return wanted.filter((key) => found.has(key));
}

/** The documents a source record cites, from every section, served copies first, then the longest. */
async function documentsFor(library: SourceLibrary, source: string, publicOnly: boolean): Promise<DocumentRow[]> {
	const answers = await Promise.all(
		library.map(async (section) => {
			const { results } = await section.database
				.prepare(
					`SELECT d.document_id, d.key, d.other_keys, d.served, d.format, d.captured, d.record_kinds, d.characters, d.title
					 FROM citing_records r JOIN documents d ON d.document_id = r.document_id
					 WHERE r.record = ?1 AND d.text_status != 'none' AND COALESCE(d.characters, 0) <= ?2 ${publicOnly ? 'AND d.served = 1' : ''}
					 ORDER BY d.served DESC, d.characters DESC LIMIT 6`
				)
				.bind(source, largestDocument)
				.all<Omit<DocumentRow, 'database'>>();
			return results.map((row) => ({ ...row, database: section.database }));
		})
	);
	return answers
		.flat()
		.sort((one, other) => other.served - one.served || (other.characters ?? 0) - (one.characters ?? 0))
		.slice(0, 6);
}

/** Paragraphs already read in this request, by document, for a check of many quotations. */
export type ParagraphCache = Map<number, SourceParagraph[]>;

async function paragraphsFor(database: D1Database, documentIdentifier: number, cache?: ParagraphCache): Promise<SourceParagraph[]> {
	const kept = cache?.get(documentIdentifier);
	if (kept) return kept;
	const { results } = await database
		.prepare('SELECT page, label, method, text FROM pages WHERE document_id = ?1 ORDER BY sequence')
		.bind(documentIdentifier)
		.all<LibraryPassageText>();
	const paragraphs = paragraphsOf(results);
	cache?.set(documentIdentifier, paragraphs);
	return paragraphs;
}

function describe(row: DocumentRow, page: number | null): QuoteSourceDocument {
	let path: string | null = null;
	if (row.served === 1) {
		path = copyPath({ key: row.key });
		if (row.format === 'pdf' && page) path += `#page=${page}`;
	}
	return {
		key: row.key,
		title: row.title,
		path,
		captured: row.captured,
		format: row.format,
		// The page also knows a case from its source record (cases/previews.json); this covers tribal court opinions.
		opinion: /case|opinion/.test(row.record_kinds ?? '') || row.key.startsWith('caselaw-access-project/'),
		characters: row.characters
	};
}

/** A text-layer or HTML copy is preferred to OCR at the same score, and a served copy to a private one. */
function better(candidate: { location: QuoteLocation; row: DocumentRow }, best: { location: QuoteLocation; row: DocumentRow } | undefined): boolean {
	if (!best) return true;
	if (candidate.location.score > best.location.score + 1e-9) return candidate.row.served === 1 || best.row.served !== 1;
	if (candidate.location.score >= best.location.score - 0.02 && candidate.row.served === 1 && best.row.served !== 1) return true;
	return false;
}

/**
 * The quotation in its paragraph, from the best-matching document a source
 * record cites. With publicOnly, only documents readers can open are read.
 * `restrictable` says that a nation could restrict one of the documents
 * looked in.
 */
export async function findQuotation(
	library: SourceLibrary,
	source: string,
	quotation: string,
	{ publicOnly, openOf, cache }: { publicOnly: boolean; openOf: OpenCopiesOf; cache?: ParagraphCache }
): Promise<{ found: FoundQuote | null; documents: QuoteSourceDocument[]; restrictable: boolean }> {
	const listed = await documentsFor(library, source, publicOnly);
	const open = await openOf(listed.filter((row) => row.served === 1));
	const restrictable = listed.some((row) => open.isRestrictable(row));
	const rows = listed
		.map((row) => ({ ...row, served: row.served === 1 && open.isOpen(row) ? 1 : 0 }))
		.filter((row) => !publicOnly || row.served === 1);
	let best: { location: QuoteLocation; row: DocumentRow; paragraphs: SourceParagraph[] } | undefined;
	for (const row of rows) {
		const paragraphs = await paragraphsFor(row.database, row.document_id, cache);
		const location = locateQuotation(paragraphs, quotation);
		if (location && better({ location, row }, best)) best = { location, row, paragraphs };
		if (best?.location.match === 'exact' && best.row.served === 1) break;
	}
	const documents = rows.map((row) => describe(row, null));
	if (!best) return { found: null, documents, restrictable };
	const context = quoteContext(best.paragraphs, best.location);
	return { found: { document: describe(best.row, context.page), context }, documents, restrictable };
}

/** What the writers' quotation check says about one quotation. */
export interface QuotationCheck {
	line: number;
	source: string;
	pinpoint: string | null;
	excerpt: string;
	result: 'exact' | 'close' | 'not-found' | 'no-copy';
	/** Whether readers can open the quotation in its paragraph. */
	readersCanOpen: boolean;
	/** The copy it was matched in, or the copies looked in. */
	copy: string | null;
	differences: QuoteDifference[];
	/** The copy looked in may be a summary page rather than the whole document. */
	shortCopy: boolean;
}

export async function checkQuotation(
	library: SourceLibrary,
	quotation: { text: string; source: string; pinpoint: string | null; line: number },
	openOf: OpenCopiesOf,
	cache?: ParagraphCache
): Promise<QuotationCheck> {
	const excerpt = quotation.text.length > 80 ? `${quotation.text.slice(0, 80)}…` : quotation.text;
	const base = { line: quotation.line, source: quotation.source, pinpoint: quotation.pinpoint, excerpt };
	const { found, documents } = await findQuotation(library, quotation.source, quotation.text, { publicOnly: false, openOf, cache });
	if (documents.length === 0) {
		return { ...base, result: 'no-copy', readersCanOpen: false, copy: null, differences: [], shortCopy: false };
	}
	if (!found) {
		const looked = documents[0];
		return {
			...base,
			result: 'not-found',
			readersCanOpen: false,
			copy: looked.title ?? looked.key,
			differences: [],
			shortCopy: documents.every((document) => (document.characters ?? 0) < shortCopy)
		};
	}
	return {
		...base,
		result: found.context.match,
		readersCanOpen: found.document.path !== null,
		copy: found.document.title ?? found.document.key,
		differences: found.context.differences.slice(0, 6),
		shortCopy: false
	};
}

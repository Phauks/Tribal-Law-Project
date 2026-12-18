/**
 * The source library in the workspace (decision record 0051): the text of
 * every document in the private bucket, page by page, searchable by the
 * project's writers. It is loaded from the library that
 * scripts/library/build_library.py builds into D1 databases of its own, one
 * per section of the library (src/lib/source-library-sections.json), since
 * one D1 database holds at most 10 GB and the library's text needs about
 * twice that. A search asks every section at once and merges the answers.
 * Each build writes each section's changes since its last ones as SQL files
 * in the bucket under _library/d1/<section>/, and the hourly run below
 * applies them in order, so the website's copy follows the library without
 * anyone loading it by hand.
 *
 * The library holds text from private copies (journal articles, Westlaw
 * prints, copies taken from the National Indian Law Library), so only the
 * writing team may search it (the search-source-library permission), and an
 * original is downloaded only through the document it belongs to.
 */
import type { D1Database, R2Bucket } from '@cloudflare/workers-types/index.ts';
import { matchEnd, matchStart } from '../source-library-text.ts';
import { isMissingTable } from '../problems.ts';
import sectionFile from '../source-library-sections.json';

/** A section of the library as src/lib/source-library-sections.json lists it. */
export interface LibrarySectionListing {
	name: string;
	label: string;
	binding: string;
	database: string;
}

export const librarySectionListings: readonly LibrarySectionListing[] = sectionFile.sections.map(({ name, label, binding, database }) => ({
	name,
	label,
	binding,
	database
}));

/** One section of the library and its database. */
export interface LibrarySection {
	name: string;
	label: string;
	database: D1Database;
}

/** The library: its sections whose databases the Worker is bound to, in the listed order. */
export type SourceLibrary = readonly LibrarySection[];

/** The sections bound in this Worker's environment (site/wrangler.jsonc). */
export function sourceLibraryOf(environment: WorkerEnvironment | Record<string, unknown>): SourceLibrary {
	const bindings = environment as unknown as Record<string, D1Database | undefined>;
	return librarySectionListings.flatMap((listing) => {
		const database = bindings[listing.binding];
		return database ? [{ name: listing.name, label: listing.label, database }] : [];
	});
}

/** The sections a search asks: those named, or all of them. */
function askedSections(library: SourceLibrary, names?: readonly string[]): SourceLibrary {
	return names ? library.filter((section) => names.includes(section.name)) : library;
}

/** How many documents a search lists, and passages shown for each. */
const resultsPerPage = 20;
const passagesPerDocument = 3;
/** How many passages a document's reading page shows at once. */
export const passagesPerScreen = 30;

export interface LibraryFilters {
	query: string;
	nation?: string;
	topic?: string;
	format?: string;
	/** Only documents the website serves at /copies/. */
	served?: boolean;
	/** 0 for the first page of results. */
	page?: number;
	/** Only these sections of the library (by name), such as those that hold the topic; all when left out. */
	sections?: readonly string[];
}

export interface LibraryPassage {
	passageId: number;
	page: number | null;
	label: string | null;
	part: number;
	excerpt: string;
}

export interface LibraryDocumentSummary {
	documentId: number;
	key: string;
	title: string;
	citation: string | null;
	court: string | null;
	decided: string | null;
	topic: string;
	nations: string[];
	records: string[];
	served: boolean;
	textStatus: string;
	pageCount: number | null;
}

export interface LibraryResult extends LibraryDocumentSummary {
	passages: LibraryPassage[];
}

export interface LibraryDocument extends LibraryDocumentSummary {
	/** The section of the library that holds it. */
	section: string;
	otherKeys: string[];
	format: string | null;
	mediaType: string | null;
	link: string | null;
	captured: string | null;
	obtained: string | null;
	rights: string | null;
	characters: number | null;
	ocrPages: number;
	emptyPages: number;
	passageCount: number;
}

export interface LibraryPage {
	passageId: number;
	sequence: number;
	page: number | null;
	label: string | null;
	part: number;
	method: string | null;
	text: string;
}

export interface LibrarySectionStatus {
	name: string;
	label: string;
	/** The build the section's database holds, or null before its first load. */
	build: string | null;
	/** The newest build in the bucket for this section, when known. */
	newest: string | null;
	documents: number;
	applying: string | null;
}

export interface LibraryStatus {
	/** The oldest build any loaded section holds, or null before any section is loaded. */
	build: string | null;
	/** The newest build in the bucket, when known. */
	newest: string | null;
	documents: number;
	/** Each section on its own. */
	sections: LibrarySectionStatus[];
}

/**
 * A search box's words as an FTS5 query. Text that uses the query language
 * ("phrases", OR, NOT, NEAR(), prefix*) is passed on; anything else becomes
 * quoted words, all required, so punctuation such as "25 U.S.C. § 1302"
 * cannot break the query.
 */
export function plainQuery(text: string): string {
	const words = text.normalize('NFC').match(/[\p{L}\p{N}§.'’-]+/gu) ?? [];
	return words
		.map((word) => word.replace(/^[.'’-]+|[.'’-]+$/g, ''))
		.filter((word) => word.length > 0)
		.map((word) => `"${word.replaceAll('"', '""')}"`)
		.join(' ');
}

function splitList(value: string | null): string[] {
	return (value ?? '').split(';').filter((item) => item !== '');
}

interface DocumentRow {
	document_id: number;
	key: string;
	title: string | null;
	citation: string | null;
	court: string | null;
	decided: string | null;
	topic: string;
	nations: string | null;
	records: string | null;
	served: number;
	text_status: string;
	page_count: number | null;
}

function summary(row: DocumentRow): LibraryDocumentSummary {
	return {
		documentId: row.document_id,
		key: row.key,
		title: row.title ?? row.key,
		citation: row.citation,
		court: row.court,
		decided: row.decided,
		topic: row.topic,
		nations: splitList(row.nations),
		records: splitList(row.records),
		served: row.served === 1,
		textStatus: row.text_status,
		pageCount: row.page_count
	};
}

function filterClauses(filters: LibraryFilters): { sql: string; values: (string | number)[] } {
	const clauses: string[] = [];
	const values: (string | number)[] = [];
	if (filters.nation) {
		clauses.push('d.document_id IN (SELECT document_id FROM document_nations WHERE nation = ?)');
		values.push(filters.nation);
	}
	if (filters.topic) {
		clauses.push('d.topic = ?');
		values.push(filters.topic);
	}
	if (filters.format) {
		clauses.push('d.format = ?');
		values.push(filters.format);
	}
	if (filters.served) clauses.push('d.served = 1');
	return { sql: clauses.map((clause) => ` AND ${clause}`).join(''), values };
}

/** Counting stops here: past it, the page says "more than". */
const countLimit = 5000;

export interface LibraryMatchCount {
	/** Passages that match, up to countLimit. */
	passages: number;
	/** Documents those passages are in. */
	documents: number;
	/** More than countLimit passages match; documents is then a lower bound. */
	more: boolean;
}

/**
 * One section's passages matching the search, best first, a few per
 * document, for its best `documents` documents, with each document's best
 * score (lower is better, as bm25 gives it).
 */
type SearchRow = DocumentRow & { passage_id: number; page: number | null; label: string | null; part: number; excerpt: string; best: number };
type CountRow = { passages: number; documents: number };

function sectionSearch(database: D1Database, filters: LibraryFilters, query: string, documents: number) {
	const { sql: where, values } = filterClauses(filters);
	const found = database
		.prepare(
			`WITH hits AS (
			   SELECT p.passage_id, p.document_id, p.page, p.label, p.part,
			          snippet(pages_search, 0, '${matchStart}', '${matchEnd}', ' … ', 40) AS excerpt,
			          bm25(pages_search) AS score
			   FROM pages_search JOIN pages p ON p.passage_id = pages_search.rowid
			   JOIN documents d ON d.document_id = p.document_id
			   WHERE pages_search MATCH ?${where}
			   ORDER BY score LIMIT 2000
			 ), ranked AS (
			   SELECT hits.*, ROW_NUMBER() OVER (PARTITION BY document_id ORDER BY score) AS place,
			          MIN(score) OVER (PARTITION BY document_id) AS best
			   FROM hits
			 ), chosen AS (
			   SELECT document_id, best FROM ranked WHERE place = 1 ORDER BY best, document_id LIMIT ?
			 )
			 SELECT ranked.passage_id, ranked.page, ranked.label, ranked.part, ranked.excerpt, chosen.best,
			        d.document_id, d.key, d.title, d.citation, d.court, d.decided, d.topic, d.nations, d.records,
			        d.served, d.text_status, d.page_count
			 FROM chosen JOIN ranked ON ranked.document_id = chosen.document_id AND ranked.place <= ?
			 JOIN documents d ON d.document_id = chosen.document_id
			 ORDER BY chosen.best, d.document_id, ranked.place`
		)
		.bind(query, ...values, documents, passagesPerDocument)
		.all<SearchRow>();
	const counted = database
		.prepare(
			`SELECT COUNT(*) AS passages, COUNT(DISTINCT document_id) AS documents FROM (
			   SELECT p.document_id FROM pages_search JOIN pages p ON p.passage_id = pages_search.rowid
			   JOIN documents d ON d.document_id = p.document_id
			   WHERE pages_search MATCH ?${where} LIMIT ${countLimit + 1}
			 )`
		)
		.bind(query, ...values)
		.first<CountRow>();
	return Promise.all([found, counted]);
}

/**
 * Passages matching the search, best first, a few per document, one page of
 * documents at a time. Returns the documents, whether there may be more, and
 * how many passages and documents match in all (counted up to countLimit).
 *
 * Every section is asked at once (or only filters.sections), each for its
 * best documents up to the end of the page asked for, and the answers are
 * merged by score. Each section scores relevance against its own documents,
 * so the order across sections is close to, not exactly, the order one
 * database holding everything would give.
 */
export async function searchLibrary(
	library: SourceLibrary,
	filters: LibraryFilters
): Promise<{ results: LibraryResult[]; more: boolean; readAs: string | null; total: LibraryMatchCount }> {
	const page = Math.max(0, filters.page ?? 0);
	const sections = askedSections(library, filters.sections);
	const wanted = (page + 1) * resultsPerPage + 1;
	const run = (query: string) => Promise.all(sections.map((section) => sectionSearch(section.database, filters, query, wanted)));
	let readAs: string | null = null;
	let answers: [{ results: SearchRow[] }, CountRow | null][];
	try {
		answers = await run(filters.query);
	} catch {
		// expected: not valid in the query language: search the words themselves.
		readAs = plainQuery(filters.query);
		if (readAs === '') return { results: [], more: false, readAs, total: { passages: 0, documents: 0, more: false } };
		answers = await run(readAs);
	}

	let passages = 0;
	let documentCount = 0;
	let anyMore = false;
	const byDocument = new Map<number, LibraryResult & { best: number }>();
	for (const [found, count] of answers) {
		const sectionPassages = Number(count?.passages ?? 0);
		passages += Math.min(sectionPassages, countLimit);
		documentCount += Number(count?.documents ?? 0);
		anyMore ||= sectionPassages > countLimit;
		for (const row of found.results) {
			let result = byDocument.get(row.document_id);
			if (!result) {
				result = { ...summary(row), passages: [], best: row.best };
				byDocument.set(row.document_id, result);
			}
			result.passages.push({
				passageId: row.passage_id,
				page: row.page,
				label: row.label,
				part: row.part,
				excerpt: row.excerpt.replace(/\s+/g, ' ').trim()
			});
		}
	}
	const total: LibraryMatchCount = {
		passages: Math.min(passages, countLimit),
		documents: documentCount,
		more: anyMore || passages > countLimit
	};
	const ordered = [...byDocument.values()].sort((one, other) => one.best - other.best || one.documentId - other.documentId);
	const shown = ordered.slice(page * resultsPerPage, (page + 1) * resultsPerPage).map(({ best: _best, ...result }) => result);
	return { results: shown, more: ordered.length > (page + 1) * resultsPerPage, readAs, total };
}

/** Documents whose title, citation, nations or key match, for "find a document", best first across every section. */
export async function findLibraryDocuments(library: SourceLibrary, query: string, limit = 20): Promise<LibraryDocumentSummary[]> {
	type Row = DocumentRow & { score: number };
	const statement = (database: D1Database, text: string) =>
		database
			.prepare(
				`SELECT d.*, bm25(documents_search) AS score FROM documents_search JOIN documents d ON d.document_id = documents_search.rowid
				 WHERE documents_search MATCH ? ORDER BY score LIMIT ?`
			)
			.bind(text, limit)
			.all<Row>();
	const run = async (text: string) =>
		(await Promise.all(library.map((section) => statement(section.database, text)))).flatMap((answer) => answer.results);
	let rows: Row[];
	try {
		rows = await run(query);
	} catch {
		// expected: not valid in the query language: search the words themselves. A plain search that fails too is thrown.
		const plain = plainQuery(query);
		if (plain === '') return [];
		rows = await run(plain);
	}
	return rows
		.sort((one, other) => one.score - other.score || one.document_id - other.document_id)
		.slice(0, limit)
		.map(summary);
}

/** The first answer of the sections, asked all at once, that is not null, with its section. */
async function firstFound<T>(library: SourceLibrary, ask: (database: D1Database) => Promise<T | null>): Promise<{ section: LibrarySection; found: T } | null> {
	const answers = await Promise.all(library.map(async (section) => ({ section, found: await ask(section.database) })));
	const answer = answers.find((item) => item.found !== null);
	return answer ? { section: answer.section, found: answer.found as T } : null;
}

/** The section that holds a document, or null. */
export async function sectionHolding(library: SourceLibrary, documentIdentifier: number): Promise<LibrarySection | null> {
	const answer = await firstFound(library, (database) =>
		database.prepare('SELECT 1 AS held FROM documents WHERE document_id = ?').bind(documentIdentifier).first<{ held: number }>()
	);
	return answer?.section ?? null;
}

export async function libraryDocument(library: SourceLibrary, documentIdentifier: number): Promise<LibraryDocument | null> {
	const answer = await firstFound(library, (database) =>
		database
			.prepare(
				`SELECT d.*, (SELECT COUNT(*) FROM pages WHERE document_id = d.document_id) AS passage_count
				 FROM documents d WHERE d.document_id = ?`
			)
			.bind(documentIdentifier)
			.first<
				DocumentRow & {
					other_keys: string | null;
					format: string | null;
					media_type: string | null;
					link: string | null;
					captured: string | null;
					obtained: string | null;
					rights: string | null;
					characters: number | null;
					ocr_pages: number;
					empty_pages: number;
					passage_count: number;
				}
			>()
	);
	if (!answer) return null;
	const row = answer.found;
	let otherKeys: string[] = [];
	try {
		otherKeys = row.other_keys ? (JSON.parse(row.other_keys) as string[]) : [];
	} catch {
		// expected: damaged stored keys read as none.
		otherKeys = [];
	}
	return {
		...summary(row),
		section: answer.section.name,
		otherKeys,
		format: row.format,
		mediaType: row.media_type,
		link: row.link,
		captured: row.captured,
		obtained: row.obtained,
		rights: row.rights,
		characters: row.characters,
		ocrPages: row.ocr_pages,
		emptyPages: row.empty_pages,
		passageCount: row.passage_count
	};
}

/** A section's database by name, for reading a document libraryDocument found there. */
export function sectionDatabase(library: SourceLibrary, name: string): D1Database | null {
	return library.find((section) => section.name === name)?.database ?? null;
}

/** A run of a document's passages, from the given place in the document (1 is the first), from the section that holds it. */
export async function libraryPages(
	database: D1Database,
	documentIdentifier: number,
	from: number,
	count = passagesPerScreen
): Promise<LibraryPage[]> {
	const rows = await database
		.prepare(
			`SELECT passage_id, sequence, page, label, part, method, text FROM pages
			 WHERE document_id = ? AND sequence >= ? ORDER BY sequence LIMIT ?`
		)
		.bind(documentIdentifier, Math.max(1, from), count)
		.all<{ passage_id: number; sequence: number; page: number | null; label: string | null; part: number; method: string | null; text: string }>();
	return rows.results.map((row) => ({
		passageId: row.passage_id,
		sequence: row.sequence,
		page: row.page,
		label: row.label,
		part: row.part,
		method: row.method,
		text: row.text
	}));
}

/** Where a passage sits in its document, to open the reading page there. */
export async function passagePlace(library: SourceLibrary, passageIdentifier: number): Promise<{ documentId: number; sequence: number } | null> {
	const answer = await firstFound(library, (database) =>
		database.prepare('SELECT document_id, sequence FROM pages WHERE passage_id = ?').bind(passageIdentifier).first<{ document_id: number; sequence: number }>()
	);
	return answer ? { documentId: answer.found.document_id, sequence: answer.found.sequence } : null;
}

/** The first passage on a PDF page or a printed or star page, in the section that holds the document. */
export async function pagePlace(
	database: D1Database,
	documentIdentifier: number,
	page: { number?: number; label?: string }
): Promise<number | null> {
	const row =
		page.number !== undefined
			? await database
					.prepare('SELECT MIN(sequence) AS sequence FROM pages WHERE document_id = ? AND page = ?')
					.bind(documentIdentifier, page.number)
					.first<{ sequence: number | null }>()
			: await database
					.prepare('SELECT MIN(sequence) AS sequence FROM pages WHERE document_id = ? AND label = ?')
					.bind(documentIdentifier, page.label ?? '')
					.first<{ sequence: number | null }>();
	return row?.sequence ?? null;
}

export interface LibraryTopic {
	topic: string;
	documents: number;
	/** The sections that hold documents of this topic, so a search filtered by it asks only those. */
	sections: string[];
}

/** The topics (bucket folders) with their document counts across every section, for the filter. */
export async function libraryTopics(library: SourceLibrary): Promise<LibraryTopic[]> {
	const answers = await Promise.all(
		library.map(async (section) => {
			try {
				const rows = await section.database
					.prepare('SELECT topic, COUNT(*) AS documents FROM documents GROUP BY topic')
					.all<{ topic: string; documents: number }>();
				return rows.results.map((row) => ({ ...row, section: section.name }));
			} catch (problem) {
				// A section not loaded yet has no tables and holds no topics; any other failure is thrown.
				if (isMissingTable(problem)) return [];
				throw problem;
			}
		})
	);
	const topics = new Map<string, LibraryTopic>();
	for (const row of answers.flat()) {
		const topic = topics.get(row.topic) ?? { topic: row.topic, documents: 0, sections: [] };
		topic.documents += row.documents;
		topic.sections.push(row.section);
		topics.set(row.topic, topic);
	}
	return [...topics.values()].sort((one, other) => other.documents - one.documents || one.topic.localeCompare(other.topic));
}

async function metaValue(database: D1Database, name: string): Promise<string | null> {
	try {
		const row = await database.prepare('SELECT value FROM meta WHERE name = ?').bind(name).first<{ value: string }>();
		return row?.value ?? null;
	} catch (problem) {
		// Before the first load there is no meta table; any other failure is thrown.
		if (isMissingTable(problem)) return null;
		throw problem;
	}
}

async function sectionStatus(section: LibrarySection): Promise<LibrarySectionStatus> {
	const [build, newest, applying] = await Promise.all([
		metaValue(section.database, 'build'),
		metaValue(section.database, 'newest_build'),
		metaValue(section.database, 'applying')
	]);
	let documents = 0;
	if (build) {
		const row = await section.database.prepare('SELECT COUNT(*) AS documents FROM documents').first<{ documents: number }>();
		documents = row?.documents ?? 0;
	}
	return { name: section.name, label: section.label, build, newest, documents, applying };
}

export async function libraryStatus(library: SourceLibrary): Promise<LibraryStatus> {
	const sections = await Promise.all(library.map(sectionStatus));
	const builds = sections.flatMap((section) => (section.build ? [section.build] : [])).sort();
	const newest = sections.flatMap((section) => (section.newest ? [section.newest] : [])).sort();
	return {
		build: builds[0] ?? null,
		newest: newest.at(-1) ?? null,
		documents: sections.reduce((sum, section) => sum + section.documents, 0),
		sections
	};
}

// ------------------------------------------------------------- keeping up to date

/** Where a section's change files are in the bucket. */
export function changesPrefix(section: string): string {
	return `_library/d1/${section}/`;
}

interface ChangeSet {
	from: string;
	to: string;
	parts: string[];
}

interface LatestChanges {
	build: string;
	chain: ChangeSet[];
	load_whole?: boolean;
}

export interface LibraryRunSummary {
	build: string | null;
	newest: string | null;
	partsApplied: number;
	note: string;
}

/**
 * Split a change file into its statements. D1's exec() takes one statement
 * per line, and a change file's statements run over several lines (the
 * table definitions, and page text with line breaks in it), so each part is
 * split here and run as one batch instead. The build writes only
 * single-quoted text (a quote inside is doubled), so a semicolon ends a
 * statement unless it is inside quotes.
 */
export function changeStatements(sql: string): string[] {
	const statements: string[] = [];
	let quoted = false;
	let start = 0;
	for (let index = 0; index < sql.length; index += 1) {
		const character = sql[index];
		if (character === "'") quoted = !quoted;
		else if (character === ';' && !quoted) {
			const statement = sql.slice(start, index + 1).trim();
			if (statement !== ';') statements.push(statement);
			start = index + 1;
		}
	}
	const rest = sql.slice(start).trim();
	if (rest) statements.push(rest);
	return statements;
}

/**
 * The hourly run: apply the next change files from the bucket, in order,
 * until the copy is current or the time is used up. Progress is kept in the
 * meta table (applying = "<build>:<parts done>"), so a run that stops part way
 * picks up where it left off. Each part removes a document before adding it,
 * so a part applied twice leaves the same result.
 */
export async function applyLibraryChanges(
	database: D1Database,
	bucket: R2Bucket,
	section: string,
	budgetMilliseconds = 20_000
): Promise<LibraryRunSummary> {
	const started = Date.now();
	const latestObject = await bucket.get(`${changesPrefix(section)}latest.json`);
	if (!latestObject) return { build: null, newest: null, partsApplied: 0, note: 'No library has been published.' };
	const latest = (await latestObject.json()) as LatestChanges;
	let build = await metaValue(database, 'build');
	let partsApplied = 0;
	if (build) await database.prepare("INSERT OR REPLACE INTO meta VALUES ('newest_build', ?)").bind(latest.build).run();

	while (build !== latest.build) {
		// The newest link from where the copy stands: after a reload from empty
		// there can be more than one link from an empty database.
		const next = latest.chain.findLast((link) => link.from === (build ?? ''));
		if (!next) {
			return {
				build,
				newest: latest.build,
				partsApplied,
				note: build
					? `No change files lead on from build ${build}: empty the section's database and load it again with build_library.py d1-sql --section ${section} (scripts/README.md, "Source library").`
					: `The section has not been loaded yet: load it with build_library.py d1-sql --section ${section} (scripts/README.md, "Source library").`
			};
		}
		const applying = await metaValue(database, 'applying');
		let done = applying?.startsWith(`${next.to}:`) ? Number(applying.slice(next.to.length + 1)) || 0 : 0;
		for (; done < next.parts.length; done += 1) {
			if (Date.now() - started > budgetMilliseconds) {
				return { build, newest: latest.build, partsApplied, note: `Stopped for time at part ${done} of ${next.parts.length}.` };
			}
			const part = await bucket.get(next.parts[done]);
			if (!part) throw new Error(`The library change file ${next.parts[done]} is missing.`);
			// One batch is one transaction, so a part goes in whole or not at all.
			const statements = changeStatements(await part.text());
			await database.batch(statements.map((statement) => database.prepare(statement)));
			partsApplied += 1;
			await database.prepare("INSERT OR REPLACE INTO meta VALUES ('applying', ?)").bind(`${next.to}:${done + 1}`).run();
		}
		await database.prepare("DELETE FROM meta WHERE name = 'applying'").run();
		build = await metaValue(database, 'build');
		if (build !== next.to) throw new Error(`The change files for ${next.to} did not finish with that build.`);
		await database.prepare("INSERT OR REPLACE INTO meta VALUES ('newest_build', ?)").bind(latest.build).run();
	}
	return { build, newest: latest.build, partsApplied, note: partsApplied === 0 ? 'Up to date.' : 'Applied.' };
}

/**
 * The hourly run over every section, one after another, sharing the time:
 * each section gets what the ones before it left. A section that fails is
 * named in the answer with its problem, and the run goes on to the next.
 */
export async function applyAllLibraryChanges(
	library: SourceLibrary,
	bucket: R2Bucket,
	budgetMilliseconds = 20_000
): Promise<{ section: string; summary?: LibraryRunSummary; problem?: string }[]> {
	const started = Date.now();
	const results: { section: string; summary?: LibraryRunSummary; problem?: string }[] = [];
	for (const section of library) {
		const left = budgetMilliseconds - (Date.now() - started);
		if (left <= 0) {
			results.push({ section: section.name, problem: 'No time was left for this section in this run.' });
			continue;
		}
		try {
			results.push({ section: section.name, summary: await applyLibraryChanges(section.database, bucket, section.name, left) });
		} catch (problem) {
			// Kept in the run's answer, which the hourly route reports, so one section's failure does not stop the others.
			results.push({ section: section.name, problem: problem instanceof Error ? problem.message : String(problem) });
		}
	}
	return results;
}

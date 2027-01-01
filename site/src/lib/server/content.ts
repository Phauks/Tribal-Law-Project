/**
 * Reads the plain-text records in the repository (decision record 0004) when
 * the site is built. Every page is prerendered, so this code runs only at
 * build time, in Node, never in the deployed Worker. vite.config.ts also
 * imports it, to list the content co-authors review, so it must not use
 * Vite-only imports such as "?raw" (versions.ts has those).
 *
 * Paths are relative to the repository root, one folder above site/, which is
 * where the scripts run during development and in Cloudflare Workers Builds (root
 * directory: site).
 */
import { existsSync, readdirSync, readFileSync, statSync } from 'node:fs';
import path from 'node:path';
import { parse } from 'yaml';
import type { ReadingLinks } from '../reading-links.ts';
import type { StoryRecord } from '../story-visibility.ts';
import { imageMayBeShown, type OfficialImageRecord, type ServableImage } from '../official-images.ts';
import { parseCsv } from '../csv.ts';
import { readCaptureIndex } from './capture-index.ts';
import { copiesByLink, copyPreference, isOfficeFile, linkForMatching, servedMediaTypes, type OfficeOriginal, type PublicCopy } from '../public-copies.ts';
import { copyTitle } from '../readable-file-names.ts';
import type { RecordBox } from '../essays/record-boxes.ts';
import { applyRecordText, type RecordTextWords } from '../record-text.ts';

export const repositoryRoot = path.resolve(process.cwd(), '..');

function readText(relativePath: string): string {
	return readFileSync(path.join(repositoryRoot, relativePath), 'utf8').normalize('NFC');
}

/** Every row of the capture index (research/capture-index/, a folder of shards), in key order. Empty when the index is missing. Read afresh each time and not kept: the rows take hundreds of megabytes, and each caller keeps only what it needs. */
function captureIndexRows(): Record<string, string>[] {
	return readCaptureIndex(repositoryRoot);
}

function readYaml<Record>(relativePath: string): Record {
	return parse(readText(relativePath)) as Record;
}

/** Every .yaml file under a folder, including first-letter subfolders, sorted by path. */
function yamlFilesUnder(relativeFolder: string): string[] {
	const absoluteFolder = path.join(repositoryRoot, relativeFolder);
	if (!existsSync(absoluteFolder)) return [];
	const found: string[] = [];
	for (const name of readdirSync(absoluteFolder).sort()) {
		const relativePath = path.posix.join(relativeFolder, name);
		if (statSync(path.join(repositoryRoot, relativePath)).isDirectory()) {
			found.push(...yamlFilesUnder(relativePath));
		} else if (name.endsWith('.yaml')) {
			found.push(relativePath);
		}
	}
	return found;
}

/* Changelogs -------------------------------------------------------------- */

export function readChangelog(track: 'content' | 'site' | 'pdf'): string {
	return readText(`${track}/CHANGELOG.md`);
}

/* Front matter ------------------------------------------------------------ */

/** A front matter page in content/front-matter/, such as the acknowledgments, which the book prints too. */
export interface FrontMatterPage {
	id: string;
	title: string;
	sources: string[];
	body: string;
}

export function readFrontMatterPage(id: string): FrontMatterPage {
	const text = readText(`content/front-matter/${id}.md`);
	const match = /^---\n([\s\S]*?)\n---\n/.exec(text);
	if (!match) throw new Error(`content/front-matter/${id}.md has no front matter`);
	const data = parse(match[1]) as { title?: string; sources?: string[] };
	return { id, title: data.title ?? id, sources: data.sources ?? [], body: text.slice(match[0].length) };
}

/* Sources ----------------------------------------------------------------- */

export interface CitationName {
	literal?: string;
	family?: string;
	given?: string;
}

/** The nations a court case names, matched to nation records (schemas/source.schema.json). */
export interface NationsInCase {
	checked: string;
	named: { nation: string; named_as: string; role: 'party' | 'government' | 'subject'; historical?: boolean; note?: string }[];
	not_linked?: { named_as: string; reason: string }[];
}

export interface SourceRecord {
	key: string;
	kind: string;
	citation: {
		title?: string;
		author?: CitationName[];
		'container-title'?: string;
		'container-title-short'?: string;
		/** A case's court, and where it is reported. */
		authority?: string;
		volume?: string;
		page?: string;
		number?: string;
		/** The kind of document, such as "Proposed Finding", "Public comment" or "Petitioner's document". */
		genre?: string;
		issued?: { 'date-parts'?: number[][] };
		URL?: string;
	};
	original_link?: string;
	/** What became of the file at the source's address (schemas/source.schema.json): "removed" when it is no longer there. */
	history?: { status?: string; last_checked?: string };
	/** The nations a source is about, by profile id. */
	tribes?: string[];
	/** Free tags (schemas/source.schema.json), such as "oklahoma-state-tribal-agreement". */
	topics?: string[];
	/** For a court case: each nation it names, how, and in what role (schemas/source.schema.json). */
	nations_in_case?: NationsInCase;
	archives?: { link?: string; url?: string; captured?: string }[];
	/** Other places to read a case or law (src/lib/reading-links.ts). */
	reading_links?: ReadingLinks;
	/** A court case's box: background, question, holding, quotations, treatment and topics (src/lib/essays/record-boxes.ts). */
	case_box?: RecordBox;
	/** A law's box: what it does, quotations and treatment (src/lib/essays/record-boxes.ts). */
	law_box?: RecordBox;
	/** A state statute section's Indian law label and citation (schemas/source.schema.json). */
	state_law?: { relevance: 'core' | 'incidental'; citation: string; act?: string; page?: number };
	/** A congressional document's Congress, committees, bills and the laws it is the history of (schemas/source.schema.json). */
	legislative?: { chamber: string; congress?: number; session?: number; committees?: string[]; bills?: string[]; laws?: string[]; held?: string[]; govinfo_package?: string; crs_status?: string; document_type?: string };
}

let sourceCache: Map<string, SourceRecord> | undefined;
const sourceFileCache = new Map<string, string>();

/**
 * Every source record by key. When the build carries words published from
 * the website for parts of case and law boxes (docs/site-text.md, "Record
 * text"), vite.config.ts names a file of them in PUBLISHED_RECORD_TEXT_FILE
 * and they replace the records' own words here, so every page built from
 * the records shows them.
 */
export function sources(): Map<string, SourceRecord> {
	if (!sourceCache) {
		sourceCache = new Map();
		for (const file of yamlFilesUnder('content/sources')) {
			const record = readYaml<SourceRecord>(file);
			sourceCache.set(record.key, record);
			sourceFileCache.set(record.key, file);
		}
		const published = process.env.PUBLISHED_RECORD_TEXT_FILE;
		if (published) applyRecordText(sourceCache, JSON.parse(readFileSync(published, 'utf8')) as RecordTextWords);
	}
	return sourceCache;
}

let sourcesByNation: { from: Map<string, SourceRecord>; byNation: Map<string, SourceRecord[]> } | undefined;

/**
 * The source records linked to a nation (their `tribes`), in the order
 * sources() holds them. Listed for every nation at once: each of some 950
 * nation pages, and each nation's list of downloads, asks, and going through
 * every record for each took minutes of the build.
 */
export function sourcesOfNation(nationIdentifier: string): SourceRecord[] {
	const all = sources();
	if (sourcesByNation?.from !== all) {
		const byNation = new Map<string, SourceRecord[]>();
		for (const record of all.values()) {
			for (const tribe of new Set(record.tribes ?? [])) {
				const list = byNation.get(tribe);
				if (list) list.push(record);
				else byNation.set(tribe, [record]);
			}
		}
		sourcesByNation = { from: all, byNation };
	}
	return sourcesByNation.byNation.get(nationIdentifier) ?? [];
}

/** A source record's file, relative to the repository root, such as content/sources/i/indian-removal-act-1830.yaml. */
export function sourceFile(key: string): string | undefined {
	sources();
	return sourceFileCache.get(key);
}

/* Glossary ---------------------------------------------------------------- */

export interface GlossaryRecord {
	id: string;
	term: string;
	kind: 'term' | 'acronym' | 'legal-term' | 'phrase';
	expansion?: string;
	part_of_speech?: 'noun' | 'adjective' | 'verb' | 'adverb';
	usage: 'preferred' | 'acceptable' | 'context-only' | 'avoid';
	definition: string;
	other_senses?: { label?: string; definition: string }[];
	/** Short quotations from law dictionary entries, each with the entry's source record. */
	law_dictionary?: { source: string; quote: string }[];
	/** The id of the model code provision that enacts a definition of the term, such as 01-102. */
	code_definition?: string;
	usage_note?: string;
	aliases?: string[];
	use_instead?: string[];
	see_also?: string[];
	sources?: string[];
	basis?: 'source' | 'project-analysis' | 'source-and-project-analysis';
	status?: 'draft' | 'adopted' | 'retired';
	redirect_to?: string;
}

let glossaryCache: GlossaryRecord[] | undefined;

export function glossary(): GlossaryRecord[] {
	if (!glossaryCache) {
		glossaryCache = yamlFilesUnder('content/glossary')
			.map((file) => readYaml<GlossaryRecord>(file))
			.sort((first, second) =>
				first.term.localeCompare(second.term, 'en', { sensitivity: 'base' })
			);
	}
	return glossaryCache;
}

/* Native nations ---------------------------------------------------------- */

/** A cited fact: every fact in a nation record names its source (common.schema.json). */
export interface CitedFact {
	source?: string;
	confidence?: string;
	as_of?: string | number;
	locator?: string;
	note?: string;
	[field: string]: unknown;
}

export interface NationRecord {
	id: string;
	/** Ids of profiles merged into this one; their old page addresses redirect here. */
	former_ids?: string[];
	entity_type: string;
	/** The entity whose entry in the federal list names this band, such as the Minnesota Chippewa Tribe for its six bands. */
	part_of?: string;
	names: {
		official: string;
		official_source?: string;
		self_designation?: (CitedFact & { name: string; language_tag?: string; romanized?: string })[];
		alternate?: (CitedFact & { name: string })[];
		former?: (CitedFact & { name: string })[];
		pronunciation?: (CitedFact & {
			name: string;
			language_tag?: string;
			respelling?: string;
			phonetic_transcription?: string;
			recording?: string;
		})[];
	};
	recognition?: (CitedFact & { type: string; legal_basis?: string; state?: string })[];
	states?: (CitedFact & { state: string; presence?: string })[];
	census_areas?: (CitedFact & {
		geographic_identifier: string;
		name: string;
		area_type?: string;
		vintage?: string;
	})[];
	contacts?: (CitedFact & {
		kind: string;
		value: string;
		label?: string;
		link_status?: 'live' | 'lapsed';
		link_checked?: string;
	})[];
	official_images?: (CitedFact & OfficialImageRecord)[];
	languages?: (CitedFact & { name?: string })[];
	/** The nation's own language program, where one is on record (src/lib/server/languages.ts). */
	language_programs?: (CitedFact & { name: string; link: string; run_by?: string })[];
	population?: (CitedFact & { count?: number; kind?: string })[];
	federal_administration?: CitedFact & {
		bureau_of_indian_affairs_region?: string;
		bureau_of_indian_affairs_agency?: string;
	};
	indian_health_service?: (CitedFact & { area: string; service_unit?: string; operator?: string })[];
	/** Federal self-governance, self-determination and block grant programs, one fact per program per source (site/src/lib/federal-programs.ts). */
	federal_programs?: (CitedFact & {
		program: string;
		agency?: string;
		since?: number;
		start?: string;
		end?: string;
		fiscal_year?: number;
		through?: string;
		programs_included?: string[];
		amount?: number;
		amount_kind?: 'allocation' | 'obligations';
		detail?: string;
	})[];
	government_structure?: (CitedFact & { kind: string; detail?: string })[];
	/** How the government is set up, one plain fact per item (decision record 0042). */
	governance?: (CitedFact & { aspect: string; value: string; quote?: string })[];
	governing_documents?: (CitedFact & { kind: string; title?: string; link?: string; year?: string | number })[];
	justice_institutions?: (CitedFact & {
		kind: string;
		name: string;
		link?: string;
		/** Where the court's appeals go: another court in this record, with its own citation. */
		appeals_to?: CitedFact & { court: string };
	})[];
	dispute_resolution_law?: string[];
	jurisdiction?: (CitedFact & { topic: string; value?: string; detail?: string })[];
	jurisdiction_agreements?: (CitedFact & {
		kind: string;
		other_party: string;
		agreement?: string;
		state?: string;
		date?: string;
		status?: string;
		detail?: string;
	})[];
	/** What a person needs to use the nation's courts: admission, rules, fees, forms, defenders and legal aid. */
	court_practice?: (CitedFact & { kind: string; title: string; court?: string; link?: string; detail?: string })[];
	/** The state trial court for each county the nation's Census area lies in. */
	nearby_state_courts?: (CitedFact & { state: string; county: string; court: string; link?: string })[];
	treaties?: (CitedFact & {
		title: string;
		signed: string;
		statutes_at_large?: string;
		kappler?: { volume?: number; page?: number; link?: string };
		signatory?: string;
	})[];
	land_establishment?: (CitedFact & {
		land_area: string;
		method: string;
		instrument?: string;
		date?: string;
		detail?: string;
	})[];
	memberships?: (CitedFact & { organization: string })[];
	dispute_resolution?: {
		forums?: (CitedFact & { kind: string; name?: string; link?: string })[];
		provisions?: (CitedFact & { kind: string; title?: string })[];
	};
	gaming?: {
		compacts?: (CitedFact & { state: string; status: string })[];
		ordinances?: CitedFact[];
		operates_gaming?: CitedFact & { value: boolean };
		indian_lands_opinions?: (CitedFact & { parcel: string; legal_theory?: string; accepted?: boolean; date: string; link?: string })[];
		enforcement_actions?: (CitedFact & { kinds: string[]; tracking_number: string; date: string; link?: string })[];
	};
	review: { status: string; last_verified?: string; note?: string };
	sensitivity?: { restricted?: boolean; tribal_review_required?: boolean };
	/** Set by this loader, not stored in the record. */
	example?: boolean;
}

/* Document histories ------------------------------------------------------ */

/** One version of a document (schemas/document-history.schema.json). */
export interface DocumentVersion extends CitedFact {
	id: string;
	label?: string;
	event: string;
	status: string;
	/** Left out for a text that gives no date. */
	dates?: Partial<
		Record<
			'signed' | 'adopted' | 'submitted' | 'approved' | 'published' | 'effective' | 'listed' | 'ended',
			string
		>
	>;
	approval?: { authority: string; action: string; source?: string; locator?: string };
	/** The project's copy of this version's text, found by its SHA-256 in the capture index. */
	capture?: { path?: string; sha256?: string };
	amends?: string[];
	supersedes?: string[];
	clauses?: { topic: string; locator?: string; summary: string }[];
	changes?: {
		topic: string;
		compared_with: string;
		change: string;
		summary?: string;
		locator_before?: string;
		locator_after?: string;
	}[];
}

/** A document over time and every version of it (decision record 0018). */
export interface DocumentHistoryRecord {
	id: string;
	kind: string;
	title: string;
	nations?: string[];
	states?: string[];
	summary?: string;
	versions: DocumentVersion[];
	/** Other document histories this one depends on or that took its place, such as Secretarial Procedures. */
	related?: { document: string; relation: string; note?: string }[];
	sensitivity?: { restricted?: boolean; tribal_review_required?: boolean };
}

let documentCache: DocumentHistoryRecord[] | undefined;

/**
 * Every document history in content/documents/ that may be published. A
 * restricted history, or one held for the nation's approval, is left out, as
 * nation records are.
 */
export function documentHistories(): DocumentHistoryRecord[] {
	if (!documentCache) {
		documentCache = yamlFilesUnder('content/documents')
			.map((file) => readYaml<DocumentHistoryRecord>(file))
			.filter(
				(record) => !record.sensitivity?.restricted && !record.sensitivity?.tribal_review_required
			)
			.sort((first, second) => first.title.localeCompare(second.title, 'en', { sensitivity: 'base' }));
	}
	return documentCache;
}

/**
 * Whether a record may appear on the website. A restricted record is never
 * published (data-model.md, sensitivity flags). A record that needs the
 * nation's approval stays off the site until the nation approves it.
 */
function isPublishable(record: NationRecord): boolean {
	if (record.sensitivity?.restricted) return false;
	if (record.sensitivity?.tribal_review_required) {
		return record.review?.status === 'approved-by-nation';
	}
	return true;
}

let nationFileCache: { file: string; record: NationRecord }[] | undefined;

/**
 * Every record in content/tribes/ with the file it comes from, read and parsed
 * once per build. The functions below all start from it. Each used to read
 * and parse all 946 files itself, and the case pages call
 * nationNamesAndKinds() for every case and nation, so on Nov. 24, 2026 the
 * prerender spent 805 of its 1,153 seconds parsing the same YAML again
 * (a CPU profile of the build).
 */
function nationFiles(): { file: string; record: NationRecord }[] {
	nationFileCache ??= yamlFilesUnder('content/tribes').map((file) => ({ file, record: readYaml<NationRecord>(file) }));
	return nationFileCache;
}

let nationCache: NationRecord[] | undefined;

/**
 * Every publishable record in content/tribes/. Until real records are merged,
 * the site shows the fictitious example from schemas/examples/ instead, marked
 * as an example, so the page template can be reviewed.
 */
export function nations(): NationRecord[] {
	if (!nationCache) {
		const records = nationFiles().map(({ record }) => record);
		if (records.length > 0) {
			nationCache = records.filter(isPublishable);
		} else {
			const example = readYaml<NationRecord>('schemas/examples/tribe.example.yaml');
			nationCache = [{ ...example, example: true }];
		}
		nationCache.sort((first, second) =>
			first.names.official.localeCompare(second.names.official, 'en', { sensitivity: 'base' })
		);
	}
	return nationCache;
}

/**
 * Every nation record that is not restricted, including records held back
 * until the nation approves them, because those are the ones a nation
 * reviewer must see in the co-author workspace. Used by vite.config.ts.
 */
export function nationsForReview(): { id: string; name: string; published: boolean; file: string }[] {
	return nationFiles()
		.filter(({ record }) => !record.sensitivity?.restricted)
		.map(({ file, record }) => ({
			id: record.id,
			name: record.names.official,
			published: isPublishable(record),
			file
		}))
		.sort((first, second) => first.name.localeCompare(second.name, 'en', { sensitivity: 'base' }));
}

/**
 * The name and kind of every nation record that is not restricted, for the
 * lines under a case or law box that name the nations or peoples a source
 * concerns (src/lib/server/case-facts.ts), as the print build reads them.
 */
let nationNamesCache: ReadonlyMap<string, { name: string; entityType: string }> | undefined;

export function nationNamesAndKinds(): ReadonlyMap<string, { name: string; entityType: string }> {
	if (!nationNamesCache) {
		const found = new Map<string, { name: string; entityType: string }>();
		for (const { record } of nationFiles()) {
			if (record.sensitivity?.restricted) continue;
			found.set(record.id, { name: record.names.official, entityType: record.entity_type });
		}
		nationNamesCache = found;
	}
	return nationNamesCache;
}

/** Every name of every listed nation: official, self-designations and former names. */
export function nationNameVariants(): string[] {
	const names: string[] = [];
	for (const { record } of nationFiles()) {
		if (record.sensitivity?.restricted) continue;
		names.push(record.names.official, ...(record.names.self_designation ?? []).map((entry) => entry.name), ...(record.names.former ?? []).map((entry) => entry.name));
	}
	return names;
}

/** Glossary records with the file each comes from. Used by vite.config.ts. */
export function glossaryForReview(): { id: string; term: string; file: string }[] {
	return yamlFilesUnder('content/glossary').map((file) => {
		const record = readYaml<GlossaryRecord>(file);
		return { id: record.id, term: record.term, file };
	});
}

/**
 * Essays in content/essays, with the title from each file's front matter.
 * The identifier is the file name without ".md". Used by vite.config.ts, so
 * the lead author can grant access to one essay at a time.
 */
export function essaysForReview(): { id: string; title: string; file: string }[] {
	const folder = 'content/essays';
	if (!existsSync(path.join(repositoryRoot, folder))) return [];
	return readdirSync(path.join(repositoryRoot, folder))
		.filter((name) => name.endsWith('.md') && name !== 'README.md')
		.sort()
		.map((name) => {
			const file = path.posix.join(folder, name);
			const frontMatter = /^---\n([\s\S]*?)\n---/.exec(readText(file))?.[1];
			const title = frontMatter ? (parse(frontMatter) as { title?: string }).title : undefined;
			const id = name.replace(/\.md$/, '');
			return { id, title: title?.trim() || id, file };
		});
}

/**
 * The official images the Worker may serve: those of published records whose
 * reuse status allows showing them and that have a private copy. Bundled into
 * the Worker by vite.config.ts, because the Worker cannot read content/.
 */
export function servableImages(): ServableImage[] {
	return nations().flatMap((record) =>
		(record.official_images ?? [])
			.filter((image) => image.private_copy && imageMayBeShown(image))
			.slice(0, 1)
			.map((image) => ({
				nation: record.id,
				key: image.private_copy as string,
				link: image.image_link,
				mediaType: image.media_type ?? 'application/octet-stream',
				sha256: image.sha256
			}))
	);
}

/* Methods ----------------------------------------------------------------- */

export interface MethodRecord {
	id: string;
	name: string;
}

let methodCache: Map<string, MethodRecord> | undefined;

/** Dispute resolution method records in content/methods/, by id. */
export function methods(): Map<string, MethodRecord> {
	if (!methodCache) {
		methodCache = new Map(
			yamlFilesUnder('content/methods').map((file) => {
				const record = readYaml<MethodRecord>(file);
				return [record.id, record];
			})
		);
	}
	return methodCache;
}

/* Stories ----------------------------------------------------------------- */

let storyCache: StoryRecord[] | undefined;

/** Every story record in content/stories/ (schemas/story.schema.json), unfiltered. What the site shows is decided in src/lib/story-visibility.ts. */
export function storyRecords(): StoryRecord[] {
	if (!storyCache) {
		storyCache = yamlFilesUnder('content/stories').map((file) => readYaml<StoryRecord>(file));
	}
	return storyCache;
}

export type { StoryRecord } from '../story-visibility.ts';

/* Copies of public documents --------------------------------------------- */

/**
 * Topics whose files are never shared, whatever a record says: printouts from
 * Westlaw and copies of journal articles (decision record 0027).
 */
const neverServedTopics = new Set(['westlaw', 'articles']);

/**
 * The keys a copy may be served at. Besides letters, digits and . _ / -, a key may hold the spaces, apostrophes,
 * parentheses, ampersands, commas and square brackets of the file names publishers gave, such as the Bureau of Indian
 * Affairs' "508 Compliant 2016.08.22 Eastern Shoshone Tribal State Gaming Compact.pdf": 506 compacts and three
 * opinions were kept but never served for their names (Dec. 18, 2026). A key never starts with anything but a letter or
 * digit, and never holds a ".." folder.
 */
const servableKey = /^[a-z0-9][a-z0-9._/ '()&,[\]-]*$/i;

let indexedCopyCache: PublicCopy[] | undefined;
let publicCopyCache: PublicCopy[] | undefined;

let publishedNations: Set<string> | undefined;
let withheldDigests: Set<string> | undefined;

/**
 * Whether a copy belongs to material the site does not publish: a nation whose
 * record is restricted or still waits for the nation's approval, or a document
 * history marked restricted or held for review. A nation's constitution is
 * filed under constitutions/<nation id>/, so the key names its nation too,
 * except under constitutions/_unmatched/, where the collection script filed
 * the scans it could not first place with a nation; their index row names the
 * nation a reviewer found (13 such scans were hidden until Nov. 27, 2026).
 */
const unplacedConstitutions = '_unmatched';
function isWithheld(copy: PublicCopy): boolean {
	const named = [...copy.nations];
	const folder = copy.key.split('/')[1] ?? '';
	if (copy.topic === 'constitutions' && folder !== unplacedConstitutions) named.push(folder);
	if (named.length === 0) return false;
	publishedNations ??= new Set(nations().map((record) => record.id));
	const published = publishedNations;
	if (named.some((id) => id && !published.has(id))) return true;
	withheldDigests ??= new Set(
		yamlFilesUnder('content/documents')
			.map((file) => readYaml<DocumentHistoryRecord>(file))
			.filter((record) => record.sensitivity?.restricted || record.sensitivity?.tribal_review_required)
			.flatMap((record) => record.versions.map((version) => version.capture?.sha256?.toLowerCase() ?? ''))
			.filter(Boolean)
	);
	return withheldDigests.has(copy.sha256);
}

/**
 * Rows of the capture index whose redistribution column says "yes", that are
 * PDFs or saved web pages and originals rather than text extracts, before
 * withheld material is taken out. Empty when the index is missing.
 */
function indexedCopies(): PublicCopy[] {
	if (!indexedCopyCache) {
		const rows = captureIndexRows();
		const namesReplaced = redactedOpinionKeys();
		const charsets = copyCharsets();
		const pages = copyPageCounts();
		indexedCopyCache = rows
			.filter(
				(row) =>
					row.redistribution === 'yes' &&
					!neverServedTopics.has(row.key.split('/')[0]) &&
					!neverServedTopics.has(row.topic) &&
					// A text taken from a served scan is kept apart (scanTextCopies), and a PDF made from a checked Word or Excel
					// file stands for that file (officeOriginalOf); the other extracts are private working copies.
					(!row.derived_from ||
						(row.media_type === 'text/plain' && servableKey.test(row.derived_from)) ||
						(row.media_type === 'application/pdf' && officeChecks().has(row.derived_from))) &&
					servedMediaTypes.has(row.media_type) &&
					/^[0-9a-f]{64}$/.test(row.sha256) &&
					servableKey.test(row.key) &&
					!row.key.split('/').includes('..')
			)
			.map((row) => ({
				key: row.key,
				mediaType: row.media_type,
				sha256: row.sha256,
				bytes: Number(row.bytes),
				links: row.link.split(/\s+/).filter((link) => linkForMatching(link)),
				captured: row.captured.slice(0, 10),
				title: copyTitle(row.title, row.key, row.link.split(/\s+/)),
				topic: row.topic || row.key.split('/')[0],
				nations: row.nations.split(';').filter(Boolean),
				rights: row.rights,
				...(namesReplaced.has(row.key) ? { namesReplaced: true } : {}),
				records: (row.records ?? '').split(';').filter(Boolean),
				...(row.derived_from ? { derivedFrom: row.derived_from } : {}),
				...(charsets.has(row.key) ? { charset: charsets.get(row.key) } : {}),
				...(pages.has(row.sha256) ? { pages: pages.get(row.sha256) } : {})
			}))
			// A redacted opinion never points to the original, which still has the names in it.
			.map((copy) => (copy.namesReplaced ? { ...copy, links: [] } : copy))
			.filter((copy) => copy.links.length > 0 || copy.namesReplaced)
			.sort((first, second) => first.title.localeCompare(second.title));
	}
	return indexedCopyCache;
}

/**
 * The saved web pages that are not in UTF-8, with their encoding
 * (research/copy-charsets.csv, written by scripts/captures/check_saved_pages.py
 * charsets). The Worker names the encoding when it serves a saved page, since
 * a browser that is not told reads a page with no <meta charset> as
 * Windows-1252 and garbles its accented letters, dashes and section signs.
 */
function copyCharsets(): Map<string, string> {
	const file = 'research/copy-charsets.csv';
	if (!existsSync(path.join(repositoryRoot, file))) return new Map();
	return new Map(
		parseCsv(readText(file))
			.filter((row) => /^[a-z0-9-]+$/i.test(row.charset ?? ''))
			.map((row) => [row.key, row.charset.toLowerCase()])
	);
}

/** Court opinions' topics, whose withheld copies are never named, not even to send a reader on. */
const opinionTopics = new Set(['state-court-opinions', 'caselaw-access-project', 'federal-court-opinions', 'tribal-court-decisions', 'tribal-court-opinions']);

/**
 * Saved web pages that open another copy of the same document instead, by
 * key: the copy the site serves of the page's address, when that copy is a
 * PDF, a text or a picture (copyPreference). A saved page carries the other
 * site's menus around the text, and some of these are no longer served at all
 * (the Oklahoma State University pages of executive orders, whose texts are
 * served under executive-orders/), so an old link to one still reaches the
 * document.
 */
export function copyMoves(): Record<string, string> {
	const rows = captureIndexRows();
	if (!rows.length) return {};
	const served = copiesByLink(withoutSharedLinks(publicCopies()));
	const moves: Record<string, string> = {};
	for (const row of rows) {
		if (row.media_type !== 'text/html' || row.derived_from || opinionTopics.has(row.topic)) continue;
		for (const link of row.link.split(/\s+/)) {
			const matching = linkForMatching(link);
			const copy = matching ? served.get(matching) : undefined;
			if (copy && copy.key !== row.key && copyPreference(copy.mediaType) < copyPreference('text/html')) {
				moves[row.key] = copy.key;
				break;
			}
		}
	}
	return moves;
}

/**
 * How many pages each PDF has, by SHA-256 (research/copy-pages.csv, written by
 * scripts/library/count_pages.py), so the Statistics page and nation pages can
 * give documents and their pages separately (Trevor, Nov. 27, 2026). Empty
 * when the file is missing.
 */
function copyPageCounts(): Map<string, number> {
	const file = 'research/copy-pages.csv';
	if (!existsSync(path.join(repositoryRoot, file))) return new Map();
	return new Map(
		parseCsv(readText(file))
			.map((row): [string, number] => [row.sha256, Number(row.pages)])
			.filter(([, pages]) => pages > 0)
	);
}

/**
 * The Tribal court opinions served with protected people's names replaced by
 * initials (research/tribal-court-opinions/redacted.csv, written by
 * scripts/caselaw/redact_opinions.py; policy in
 * research/analyses/2026-11-24-redaction-practices-for-opinions.md).
 */
export function redactedOpinionKeys(): Set<string> {
	const file = 'research/tribal-court-opinions/redacted.csv';
	if (!existsSync(path.join(repositoryRoot, file))) return new Set();
	return new Set(
		parseCsv(readText(file))
			.filter((row) => row.status === 'redacted')
			.map((row) => row.key)
	);
}

/**
 * The files in the bucket the website may serve itself (src/lib/public-copies.ts):
 * the indexed copies, without those of material the site does not publish.
 */
export function publicCopies(): PublicCopy[] {
	publicCopyCache ??= indexedCopies()
		.filter((copy) => (!copy.derivedFrom || isOfficeRendering(copy)) && !isWithheld(copy))
		.map((copy) => (isOfficeRendering(copy) ? withOfficeOriginal(copy) : copy))
		.filter((copy) => !isOfficeRendering(copy) || copy.madeFrom);
	return publicCopyCache;
}

/** What scripts/captures/office_copies.py found in each Word and Excel file, by key: the file's SHA-256, its verdict and why. */
type OfficeCheck = { sha256: string; verdict: string; findings: string };
let officeCheckCache: Map<string, OfficeCheck> | undefined;
let officeRowCache: Map<string, Record<string, string>> | undefined;

/** The Word and Excel files' checks (research/office-copies/checks.csv). Empty when the file is missing. */
export function officeChecks(): Map<string, OfficeCheck> {
	if (officeCheckCache) return officeCheckCache;
	const file = 'research/office-copies/checks.csv';
	officeCheckCache = existsSync(path.join(repositoryRoot, file))
		? new Map(parseCsv(readText(file)).map((row) => [row.key, { sha256: row.sha256, verdict: row.verdict, findings: row.findings }]))
		: new Map();
	return officeCheckCache;
}

/** A PDF made from a Word or Excel file the checks list. */
const isOfficeRendering = (copy: PublicCopy) => copy.mediaType === 'application/pdf' && !!copy.derivedFrom && officeChecks().has(copy.derivedFrom);

/** Why a checked file is kept private, in a few plain words, from its findings. */
function keptPrivateBecause(findings: string): string {
	if (/macros/.test(findings)) return 'it holds a macro';
	if (/ActiveX/.test(findings)) return 'it holds ActiveX controls';
	if (/embedded objects/.test(findings)) return 'it has other files embedded in it';
	if (/outside links|other workbooks/.test(findings)) return 'it links to a file elsewhere that Word or Excel would open';
	if (/fields/.test(findings)) return 'it has fields that fetch or run something when opened';
	return 'it did not pass the site’s file checks';
}

/**
 * A PDF made from a Word or Excel file, with that file's details. The original
 * is offered only when its check found nothing and its row is the same file;
 * a refused file or one still waiting for the malware scanner gets no PDF here.
 */
function withOfficeOriginal(copy: PublicCopy): PublicCopy {
	const key = copy.derivedFrom as string;
	const check = officeChecks().get(key);
	officeRowCache ??= new Map(captureIndexRows().flatMap((candidate) => (isOfficeFile(candidate.media_type) ? [[candidate.key, candidate] as const] : [])));
	const row = officeRowCache.get(key);
	if (!check || !row || !isOfficeFile(row.media_type) || check.sha256 !== row.sha256) return { ...copy, madeFrom: undefined };
	if (check.verdict !== 'original' && check.verdict !== 'pdf-only') return { ...copy, madeFrom: undefined };
	const original: OfficeOriginal = {
		key,
		mediaType: row.media_type,
		bytes: Number(row.bytes),
		sha256: row.sha256,
		...(check.verdict === 'original' && row.redistribution === 'yes' && servableKey.test(key) ? {} : { keptPrivate: keptPrivateBecause(check.findings) })
	};
	return { ...copy, madeFrom: original };
}

/**
 * The Word and Excel originals the Worker may serve, as attachments only: those
 * whose PDF the site serves and that passed every check.
 */
export function officeOriginals(): (OfficeOriginal & { links: string[]; madeInto: string })[] {
	return publicCopies().flatMap((copy) => (copy.madeFrom && !copy.madeFrom.keptPrivate ? [{ ...copy.madeFrom, links: copy.links, madeInto: copy.key }] : []));
}

let scanTextCache: PublicCopy[] | undefined;

/**
 * The texts taken from the words of served scans (scripts/law/scan_texts.py,
 * Nov. 28, 2026). The site serves each one and shows it in its scan's Text
 * card, but does not list or count it as a document of its own: it is the
 * same document as its scan. A text whose scan is not served is not served.
 */
export function scanTextCopies(): PublicCopy[] {
	if (!scanTextCache) {
		const scans = new Set(publicCopies().map((copy) => copy.key));
		scanTextCache = indexedCopies().filter((copy) => copy.derivedFrom && scans.has(copy.derivedFrom) && !isWithheld(copy));
	}
	return scanTextCache;
}

let publicCopyLinks: Map<string, PublicCopy> | undefined;

let publicCopyHashes: Map<string, PublicCopy> | undefined;

/** The copy the website serves of the file with this SHA-256, if it keeps one. */
export function publicCopyWithDigest(sha256: string | undefined): PublicCopy | undefined {
	if (!sha256) return undefined;
	publicCopyHashes ??= new Map(indexedCopies().map((copy) => [copy.sha256, copy]));
	const copy = publicCopyHashes.get(sha256.toLowerCase());
	return copy && !isWithheld(copy) ? copy : undefined;
}

/** The copy the website serves of the document at this address, if it keeps one. */
export function publicCopyFor(link: string | undefined): PublicCopy | undefined {
	if (!link) return undefined;
	const matching = linkForMatching(link);
	if (!matching) return undefined;
	// Matched before withheld copies are taken out, so a page that cites no
	// copy never has to read every nation record to find that out.
	publicCopyLinks ??= copiesByLink(withoutSharedLinks(indexedCopies()));
	const copy = publicCopyLinks.get(matching);
	return copy && !isWithheld(copy) ? copy : undefined;
}

/** The folder of the bucket that holds the stored texts of state statutes, one per record (scripts/law/state_statutes/texts.py). */
const statuteTexts = 'state-statutes';

/** The topics whose files can share one address with other documents: state statutes, and Federal Register notices cut from one day's issue. */
const sharedAddressTopics = new Set([statuteTexts, 'federal-register']);

let sharedLinkCache: Set<string> | undefined;

/**
 * The addresses that more than one stored document of sharedAddressTopics has.
 * Withheld files count too, so a record whose own file is withheld never opens
 * the one file still served from the same address.
 */
function sharedLinks(): Set<string> {
	if (!sharedLinkCache) {
		const documentAt = new Map<string, string>();
		sharedLinkCache = new Set();
		for (const row of captureIndexRows()) {
			if (!sharedAddressTopics.has(row.topic)) continue;
			// A scan and the text taken from it are one document.
			const document = row.derived_from || row.key;
			for (const link of row.link.split(/\s+/).map(linkForMatching)) {
				if (!link) continue;
				if ((documentAt.get(link) ?? document) !== document) sharedLinkCache.add(link);
				documentAt.set(link, document);
			}
		}
	}
	return sharedLinkCache;
}

/**
 * The copies, with each state statute text's and Federal Register notice's
 * links taken off where another stored document of its kind has the same
 * address. Many sections of a state's code are linked at one page, such as an
 * Oregon chapter page or a Colorado title's PDF, or at one page with a
 * different anchor for each, such as Alaska's statutes page; and every notice
 * cut from one Federal Register issue is linked at the whole issue. A link to
 * that page is not any one document's text, so each record finds its own by
 * its key (storedStatuteText) or its file's SHA-256 (publicCopyWithDigest)
 * instead.
 */
function withoutSharedLinks(copies: PublicCopy[]): PublicCopy[] {
	const shared = sharedLinks();
	return copies.map((copy) => (sharedAddressTopics.has(copy.topic) ? { ...copy, links: copy.links.filter((link) => !shared.has(linkForMatching(link) ?? '')) } : copy));
}

let statuteTextsByRecord: Map<string, PublicCopy> | undefined;

/**
 * The stored text of a state statute's section, by the record's key in the
 * capture index row's records column (Trevor, Nov. 28, 2026: the site
 * stores the text of the state statutes it lists; decision record 0068).
 */
export function storedStatuteText(recordKey: string): PublicCopy | undefined {
	statuteTextsByRecord ??= new Map(indexedCopies().filter((copy) => copy.topic === statuteTexts).flatMap((copy) => copy.records.map((key): [string, PublicCopy] => [key, copy])));
	const copy = statuteTextsByRecord.get(recordKey);
	return copy && !isWithheld(copy) ? copy : undefined;
}

/** The SHA-256 of every file in the capture index, for the source watch's known-identifiers index (src/lib/server/watch/known-build.ts). */
export function captureIndexSha256s(): string[] {
	return captureIndexRows()
		.map((row) => row.sha256)
		.filter((sha256) => /^[0-9a-f]{64}$/.test(sha256 ?? ''));
}

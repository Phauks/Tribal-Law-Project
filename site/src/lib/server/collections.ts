/**
 * The one list of the collections the site holds, counted when the site is
 * built for the Statistics page (/stats). Trevor asked on Nov. 24, 2026 for a
 * page counting our materials that grows as new data sets are added, so a
 * thread that adds a collection adds one entry here, and the page's card and the
 * collection's own list (/stats/<identifier>), with its downloads, pick it up.
 *
 * docs/data-roadmap.md is the living list of every collection we plan, by
 * tier, with its status; when a collection there lands, add its entry here.
 *
 * Counts are of what the site shows: each `items` calls the same loader the
 * collection's own pages use, so a restricted record, one held for a nation's
 * approval, or an opinion held back for a privacy review is never counted or
 * listed. The count is the number of items, so the card and its list agree.
 * Where items are held back, `heldBack` gives only how many, never which.
 */
import { existsSync, readFileSync } from 'node:fs';
import path from 'node:path';
import { documentHistories, glossary, nations, publicCopies, publicCopyFor, repositoryRoot, sources, type SourceRecord } from './content.ts';
import { parseCsv } from '../csv.ts';
import { documentTypeLabel } from '../document-types.ts';
import { stateName } from '../nation-labels.ts';
import { biographies, biographyPath } from './biographies.ts';
import { peopleIndex } from './justice-pages.ts';
import { courtsWithPages } from './supreme-court-pages.ts';
import { courtPath } from './supreme-courts.ts';
import { courts as namedCourts } from './courts.ts';
import { heldBackOpinionCount, tribalCourtOpinions } from './tribal-court-opinions.ts';
import { storySummaries } from './stories.ts';
import { buildFormCatalog } from './form-catalog.ts';
import { courtName, isSupremeCourt } from '../court-pages.ts';
import { copyPagePath, copyPreference, isSavedWebPage, mediaLabel, type PublicCopy } from '../public-copies.ts';
import { isNativeNation, recognitionStatus } from './recognition-status.ts';
import type { Holding } from '../holding.ts';
import { dataChartList, dataChartTrail } from '../data-chart-list.ts';
import { landCessions, royceSheets } from './land-cessions.ts';
import { nationsListingTreaty } from './law-facts.ts';
import { historicMapScans } from './historic-map-scans.ts';
import type { ResultGroup } from '../search-everything.ts';
import { allSections } from './title-25-sections.ts';
import { isLawRecord, knownName, recordPageLink } from './law-records.ts';
import { savedCopyFor } from './markdown.ts';
import { nationsInPrograms, programSummaries } from './federal-programs.ts';
import { federalProgramPage } from '../federal-programs.ts';
import { familyPath, languageFamilies, languages } from './languages.ts';
import { browsePaths, type BrowseIdentifier } from '../browse-identifiers.ts';

/** The headings the collections are grouped under, in page order. */
export const collectionGroups = ['Native nations', 'Federal law', 'State law', 'Courts and cases', 'People', 'Reference'] as const;
export type CollectionGroup = (typeof collectionGroups)[number];

/** One item a collection counts, as a row of its list. */
export interface CollectionItem {
	title: string;
	/** Its citation, when it is a numbered section such as "25 U.S.C. § 5321": the list shows it in a column of its own before the name (Trevor, Nov. 27, 2026). */
	citation?: string;
	/** Its page on this site, or where it is published. */
	href?: string;
	/** The year it was made, decided or issued, when known. */
	year?: number;
	/** One more fact for the list's third column, such as the court or nation. */
	detail?: string;
	/** A number the list gives in a column of its own, headed by the collection's countHeader, such as a Justice's cases on this site. */
	count?: number;
	/** The source record it is, when it is one, so search can send a reader to the record's own page. */
	key?: string;
	/** The copies this site keeps of it, counted as documents, their pages and saved web pages. Read on the server only: a list sends its holdingOf. */
	copies?: PublicCopy[];
}

/** What a set of copies holds, or nothing when there are none. */
export function holdingOf(copies: Iterable<PublicCopy>): Holding | undefined {
	const holding: Holding = { documents: 0, pages: 0, webPages: 0 };
	for (const copy of copies) {
		if (isSavedWebPage(copy)) holding.webPages += 1;
		else {
			holding.documents += 1;
			holding.pages += copy.pages ?? 0;
		}
	}
	return holding.documents + holding.webPages > 0 ? holding : undefined;
}

const counted = (value: number, one: string, many: string) => `${value.toLocaleString('en-US')} ${value === 1 ? one : many}`;

/**
 * A document collection's number in parts that add up to it (Trevor, Nov. 27, 2026: "if a stat is giving a number, provide
 * more info about that number"): the items the site keeps as a document, with those documents' pages; those it keeps only
 * as a saved web page; and those it has no copy of. Nothing for a collection none of whose items has a copy.
 */
export function documentBreakdown(items: CollectionItem[]): string[] {
	let documents = 0;
	let webPages = 0;
	let without = 0;
	const files = new Map<string, PublicCopy>();
	for (const item of items) {
		const copies = item.copies ?? [];
		const documentCopies = copies.filter((copy) => !isSavedWebPage(copy));
		if (documentCopies.length > 0) {
			documents += 1;
			for (const copy of documentCopies) files.set(copy.key, copy);
		} else if (copies.length > 0) webPages += 1;
		else without += 1;
	}
	if (documents + webPages === 0) return [];
	const pages = [...files.values()].reduce((sum, copy) => sum + (copy.pages ?? 0), 0);
	return [
		documents ? `${counted(documents, 'document', 'documents')}${pages ? ` (${counted(pages, 'page', 'pages')})` : ''}` : '',
		webPages ? counted(webPages, 'saved web page', 'saved web pages') : '',
		without ? `${without.toLocaleString('en-US')} without a copy` : ''
	].filter(Boolean);
}

/** How many of each value items have, most first, such as courts by kind. */
function tally(values: string[], describe: (value: string, count: number) => string): string[] {
	const counts = new Map<string, number>();
	for (const value of values) counts.set(value, (counts.get(value) ?? 0) + 1);
	return [...counts]
		.sort((first, second) => second[1] - first[1] || first[0].localeCompare(second[0]))
		.map(([value, count]) => describe(value, count));
}

/** State statutes or rules by state, the five with the most first, then the rest together. */
function stateBreakdown(items: CollectionItem[]): string[] {
	const counts = new Map<string, number>();
	for (const item of items) {
		const state = item.detail?.replace(/ \(.*$/, '') || 'without a state';
		counts.set(state, (counts.get(state) ?? 0) + 1);
	}
	const named = [...counts].filter(([state]) => state !== 'without a state').sort((first, second) => second[1] - first[1] || first[0].localeCompare(second[0]));
	const shown = named.slice(0, 5).map(([state, count]) => `${count.toLocaleString('en-US')} ${state}`);
	const rest = named.slice(5).reduce((sum, [, count]) => sum + count, 0);
	const stateless = counts.get('without a state') ?? 0;
	return [...shown, ...(rest ? [`${rest.toLocaleString('en-US')} in ${counted(named.length - 5, 'other state', 'other states')}`] : []), ...(stateless ? [`${stateless.toLocaleString('en-US')} without a state`] : [])];
}

/** How many different values items have, such as the chapters sections are in. */
const distinct = (values: (string | undefined)[]) => new Set(values.filter(Boolean)).size;

/** The Native nations by recognition status, as the Recognition section counts them (recognition-status.ts). */
function nationBreakdown(): string[] {
	const statuses = nations()
		.filter(isNativeNation)
		.map((record) => recognitionStatus(record) ?? 'Not federally or state recognized');
	return ['Federally recognized', 'State recognized only', 'Not federally or state recognized'].flatMap((status) => {
		const count = statuses.filter((candidate) => candidate === status).length;
		return count ? [`${count.toLocaleString('en-US')} ${status.toLowerCase()}`] : [];
	});
}

/** Where the site's own copies come from: documents by kind of file, with their pages; saved web pages by website. */
function copyFileBreakdown(items: CollectionItem[]): string[] {
	const copies = items.flatMap((item) => item.copies ?? []);
	const pages = copies.reduce((sum, copy) => sum + (copy.pages ?? 0), 0);
	return tally(
		copies.map((copy) => mediaLabel(copy.mediaType)),
		(kind, count) =>
			kind === 'PDF' ? `${counted(count, 'PDF', 'PDFs')}${pages ? ` (${counted(pages, 'page', 'pages')})` : ''}` : kind === 'text' ? counted(count, 'text file', 'text files') : counted(count, kind, `${kind}s`)
	);
}

function webPageBreakdown(items: CollectionItem[]): string[] {
	const sites = distinct(
		items.flatMap((item) => item.copies ?? []).map((copy) => {
			try {
				return new URL(copy.links[0] ?? '').hostname.replace(/^www\./, '');
			} catch {
				// expected: a copy whose link is not a web address names no site.
				return undefined;
			}
		})
	);
	return sites ? [`from ${counted(sites, 'website', 'websites')}`] : [];
}

let copyIndexes: { byRecord: Map<string, PublicCopy[]>; byNation: Map<string, PublicCopy[]>; byKey: Map<string, PublicCopy> } | undefined;

/** The copies the site serves, by the records and the nations they belong to and by their own key. */
function copiesIndexed() {
	if (!copyIndexes) {
		const byRecord = new Map<string, PublicCopy[]>();
		const byNation = new Map<string, PublicCopy[]>();
		const add = (map: Map<string, PublicCopy[]>, key: string, copy: PublicCopy) => map.set(key, [...(map.get(key) ?? []), copy]);
		for (const copy of publicCopies()) {
			for (const record of copy.records) add(byRecord, record, copy);
			for (const nation of copy.nations) add(byNation, nation, copy);
		}
		copyIndexes = { byRecord, byNation, byKey: new Map(publicCopies().map((copy) => [copy.key, copy])) };
	}
	return copyIndexes;
}

/**
 * The copies of a source record: those that name it, and the one of the
 * address it cites, else the copy its own page shows (savedCopyFor), which
 * can be found by the official report or the file's SHA-256 alone. Without
 * that, 2,697 of 2,900 statutes counted as having no copy while their pages
 * showed one.
 */
function copiesOfRecord(record: SourceRecord, linked: PublicCopy | undefined): PublicCopy[] {
	const copies = new Map((copiesIndexed().byRecord.get(record.key) ?? []).map((copy) => [copy.key, copy]));
	if (linked) copies.set(linked.key, linked);
	const shown = copies.size === 0 ? savedCopyFor(record) : undefined;
	return shown ? [shown] : [...copies.values()];
}

/** Every copy that names a nation. */
const nationCopies = (nation: string) => copiesIndexed().byNation.get(nation) ?? [];

/** One copy as a list row of its own. */
const copyItem = (copy: PublicCopy): CollectionItem => ({ title: copy.title ?? copy.key, href: copyPagePath(copy), copies: [copy] });

export interface Collection {
	/** Unique and stable: the address of its list, /stats/<identifier>. */
	identifier: string;
	/** Plural, as it reads on its card, such as "Executive Orders". */
	title: string;
	group: CollectionGroup;
	/** Every item the site shows, which is what the card counts. */
	items: () => CollectionItem[];
	/** The header of the list's third column, when items have a detail. */
	detailHeader?: string;
	/** The header of the list's number column, when items have a count, such as "Cases on this site". */
	countHeader?: string;
	/** An existing page that lists exactly these items; the card links there instead of /stats/<identifier>. */
	list?: string;
	/** Another page about the same items, linked from the list, such as Coverage for the nations. */
	related?: { label: string; href: string };
	/** The years covered, when the items' own years don't say it, such as each Court's whole tenure. */
	years?: () => string;
	/** The source record kinds it counts (schemas/source.schema.json), so a test can catch a new kind nobody counts. */
	sourceKinds?: string[];
	/** How many items exist but are held back, such as opinions awaiting a privacy review. Never which ones. */
	heldBack?: () => number;
	/** Why they are held back, read after the number: "held back for a privacy review". */
	heldBackReason?: string;
	/**
	 * More about its number, as short parts read after it (Trevor, Nov. 27, 2026: "if a stat is giving a number, provide
	 * more info about that number"). Without it, a collection whose items have copies on the site is split into
	 * documents (with their pages), saved web pages and items without a copy (documentBreakdown).
	 */
	breakdown?: (items: CollectionItem[]) => string[];
	/** Its list gives each item's documents, pages and saved web pages as numbers, for items that gather many copies, such as nations. */
	copyCounts?: boolean;
	/**
	 * Where the site search lists its items (src/lib/server/search-index.ts),
	 * so every collection is searchable and a new one is too. 'nation',
	 * 'document', 'story' and 'term' are searched through their own indexes;
	 * any other group gets one result per item, with `label` (one item, such
	 * as "Executive order") leading its detail line. tests/search-coverage.test.ts
	 * checks that every item is found.
	 */
	search: { group: ResultGroup; label?: string };
}

const kindOf = (record: SourceRecord) => (record as SourceRecord & { kind?: string }).kind ?? '';
const typeOf = (record: SourceRecord) => (record.citation as { type?: string }).type ?? '';

/** A source record as a list row: a case or law links to its page, anything else to our copy or else where it is published. */
function sourceItem(record: SourceRecord, detail?: string): CollectionItem {
	const link = record.original_link ?? record.citation.URL;
	const linked = publicCopyFor(link);
	const copies = copiesOfRecord(record, linked);
	// A copy that names the record opens too when the cited address does not match its own, such as an address with spaces or
	// without "www." (Red Cliff's and Round Valley's constitutions, Nov. 27, 2026), so a row counted as saved never links out.
	const copy = linked ?? [...copies].sort((first, second) => copyPreference(first.mediaType) - copyPreference(second.mediaType))[0];
	const href = typeOf(record) === 'legal_case' ? `/cases/${record.key}` : isLawRecord(record) ? (recordPageLink(record.key) ?? `/laws/${record.key}`) : copy ? copyPagePath(copy) : publishedAt(record, link);
	return { title: record.citation.title ?? record.key, href, year: record.citation.issued?.['date-parts']?.[0]?.[0], detail, key: record.key, ...(copies.length ? { copies } : {}) };
}

/**
 * Where a source with no copy on this site is published: its own address, an
 * archived copy when the file is gone from there, or nowhere, so a list never
 * links to a page that answers "not found" (three filings in Oklahoma's
 * register have no file at the State's site; Trevor, Nov. 27, 2026).
 */
function publishedAt(record: SourceRecord, link: string | undefined): string | undefined {
	if (record.history?.status !== 'removed') return link;
	const archived = record.archives?.find((archive) => archive.url ?? archive.link);
	return archived?.url ?? archived?.link;
}

/**
 * The filings in the Oklahoma Secretary of State's register of tribal compacts and agreements
 * (scripts/agreements/oklahoma_register.py), a collection of their own, so they are not counted again
 * among the compacts and agreements from other sources.
 */
const oklahomaTopic = 'oklahoma-state-tribal-agreement';
const isOklahomaFiling = (record: SourceRecord) => (record.topics ?? []).includes(oklahomaTopic);
/** The National Park Service's repatriation notices, their own collection (scripts/law/repatriation_notices.py). */
const isRepatriationNotice = (record: SourceRecord) => kindOf(record) === 'federal-register-notice' && (record.topics ?? []).includes('repatriation');
const oklahomaAgreements = () => [...sources().values()].filter(isOklahomaFiling);

/**
 * Native nations' laws a federal agency approved: leasing regulations under the HEARTH Act, water quality standards, and EPA's
 * decisions that a nation may run an environmental program as a state would (scripts/law/approved_nation_laws.py), a collection
 * of their own, so they are not counted again among the codes and laws. EPA's two list pages the nation-page facts cite are left out.
 */
const approvedLawTopic = 'approved-nation-laws';
const isApprovedNationLaw = (record: SourceRecord) => (record.topics ?? []).includes(approvedLawTopic) && kindOf(record) !== 'web-page';
function approvedNationLaws(): CollectionItem[] {
	return [...sources().values()].filter(isApprovedNationLaw).map((record) => sourceItem(record, [(record.citation as { genre?: string }).genre, tribesOf(record)].filter(Boolean).join(': ') || undefined));
}
const historicLawTopic = 'historic-nation-laws';
const isHistoricNationLaw = (record: SourceRecord) => (record.topics ?? []).includes(historicLawTopic);
function historicNationLaws(): CollectionItem[] {
	return [...sources().values()].filter(isHistoricNationLaw).map((record) => sourceItem(record, tribesOf(record)));
}
/** Source records of some kinds (schemas/source.schema.json), less treaties, which are their own collection, Oklahoma's register, the approved nations' laws and the nations' historic laws. */
function sourcesOfKind(kinds: string[], detail?: (record: SourceRecord) => string | undefined): () => CollectionItem[] {
	return () =>
		[...sources().values()]
			.filter((record) => kinds.includes(kindOf(record)) && typeOf(record) !== 'treaty' && !isOklahomaFiling(record) && !isApprovedNationLaw(record) && !isRepatriationNotice(record) && !isHistoricNationLaw(record))
			.map((record) => sourceItem(record, detail?.(record)));
}

/**
 * Treaties and the agreements ratified like them, cited as treaties whatever
 * their kind, each with its nations: the ones its record names, and the ones
 * whose own pages list it. Few records name any, so the list's Nation filter
 * had 14 of 695.
 */
function treaties(): CollectionItem[] {
	const name = nationNameOf();
	return [...sources().values()]
		.filter((record) => typeOf(record) === 'treaty')
		.map((record) => sourceItem(record, [...new Set([...(record.tribes ?? []), ...nationsListingTreaty(record)])].map(name).join('; ') || undefined));
}

/**
 * Acts of Congress, each with the name it is known by before its official
 * title, so the list and its find box have "Public Law 280" as well as "An
 * Act To confer jurisdiction on the States of California, Minnesota ...".
 */
function statutes(): CollectionItem[] {
	return sourcesOfKind(['federal-statute'])().map((item) => {
		const record = item.key ? sources().get(item.key) : undefined;
		const known = record && knownName(record);
		return known && !item.title.toLocaleLowerCase('en-US').includes(known.toLocaleLowerCase('en-US')) ? { ...item, title: `${known}: ${item.title}` } : item;
	});
}

/**
 * State statute sections, each named by its citation and heading ("Okla. Stat. tit. 10, § 40: Short title"), with its state and,
 * for a section a state's Indian law sweep found, whether it is core or incidental Indian law (scripts/law/state_statutes/). The
 * same for state administrative rules, kind state-regulation (scripts/law/state_rules/).
 */
const stateStatutes = () => stateLaw('state-statute');
const stateRegulations = () => stateLaw('state-regulation');

/** State attorney general opinions on Indian affairs, kind state-agency-document with the genre "Attorney general opinion", each with its state (scripts/law/state_attorney_general_opinions.py). */
const stateAttorneyGeneralOpinions = () => stateLaw('state-agency-document', (record) => (record.citation as { genre?: string }).genre === 'Attorney general opinion');

/** Reports of state Indian affairs commissions and offices, and state agencies' tribal consultation and government-to-government reports: kind state-agency-document with any genre but "Attorney general opinion", each with its state (scripts/law/state_indian_affairs_reports.py). */
const stateIndianAffairsReports = () => stateLaw('state-agency-document', (record) => (record.citation as { genre?: string }).genre !== 'Attorney general opinion');

function stateLaw(kind: string, keep: (record: SourceRecord) => boolean = () => true): CollectionItem[] {
	return [...sources().values()]
		.filter((record) => kindOf(record) === kind && keep(record))
		.map((record) => {
			const short = (record.citation as { 'title-short'?: string })['title-short'];
			const states = ((record as SourceRecord & { jurisdictions?: { level?: string; state?: string }[] }).jurisdictions ?? []).flatMap((entry) => (entry.level === 'state' && entry.state ? [stateName(entry.state)] : []));
			const state = [...new Set(states)].join('; ');
			const relevance = record.state_law?.relevance;
			const item = sourceItem(record, relevance ? `${state} (${relevance})` : state || undefined);
			return short && record.citation.title && record.citation.title !== short ? { ...item, title: `${short}: ${record.citation.title}` } : item;
		});
}

/** The territory a territorial statute is the law of, from the code it is printed in (scripts/law/territories_laws.py) or, for an Act, its title or address. */
const territoryOfCode: [RegExp, string][] = [
	[/American Samoa/, 'American Samoa'],
	[/Guam/, 'Guam'],
	[/Northern Mariana|Commonwealth Code/, 'Northern Mariana Islands'],
	[/Puerto Rico/, 'Puerto Rico'],
	[/Virgin Islands/, 'U.S. Virgin Islands']
];

/** The laws of the U.S. territories on their Indigenous peoples, customs and lands (corpus gap 22, Dec. 15, 2026), each with its territory. */
function territorialLaws(): CollectionItem[] {
	return [...sources().values()]
		.filter((record) => kindOf(record) === 'territorial-statute')
		.map((record) => {
			const code = (record.citation as { 'container-title'?: string })['container-title'] ?? '';
			const short = (record.citation as { 'container-title-short'?: string })['container-title-short'];
			const section = (record.citation as { section?: string }).section;
			// Puerto Rico's Acts are cited by number, not by a code, so their title or address names the territory.
			const named = `${code} ${record.citation.title ?? ''} ${record.citation.URL ?? ''}`.replace(/\.pr\.gov\b/, ' Puerto Rico');
			const item = sourceItem(record, territoryOfCode.find(([pattern]) => pattern.test(named))?.[1]);
			return short && section && record.citation.title ? { ...item, title: `${short} § ${section}: ${record.citation.title}` } : item;
		});
}

/** An argument_audio entry of a case record, as far as the counts read it. */
interface StoredRecording {
	source?: string;
	date?: string;
	file?: { storage_key?: string };
}

/**
 * One row for each argument recording a case page offers (case-arguments.ts): the case it is in, the day it was argued and
 * who recorded it. A reel of a whole day's sitting is counted once for each case it holds, as each case page offers it.
 * Stored but uncounted until Dec. 18, 2026.
 */
function argumentRecordings(court: 'supreme' | 'appeals'): () => CollectionItem[] {
	return () =>
		[...sources().values()].flatMap((record) => {
			if (typeOf(record) !== 'legal_case' || !record.citation.title) return [];
			const entries = ((record as SourceRecord & { argument_audio?: StoredRecording[] }).argument_audio ?? []).filter((entry) => entry.file?.storage_key);
			return entries
				.filter((entry) => (entry.file!.storage_key!.startsWith('supreme-court-audio/') ? 'supreme' : 'appeals') === court)
				.map((entry) => ({
					title: record.citation.title!,
					href: `/cases/${record.key}`,
					year: entry.date ? Number(entry.date.slice(0, 4)) : undefined,
					detail: (entry.source ?? '').replace(/^United States Court of Appeals for the /, '').replace(/^Supreme Court of the United States$/, 'Supreme Court'),
					key: record.key
				}));
		});
}

const recordingBreakdown = (items: CollectionItem[]) => [
	`for ${counted(distinct(items.map((item) => item.key)), 'case', 'cases')}`,
	...tally(items.map((item) => item.detail ?? 'Unknown'), (source, count) => `${count.toLocaleString('en-US')} from the ${source}`)
];

const territoryBreakdown = (items: CollectionItem[]) => tally(items.map((item) => item.detail ?? 'without a territory'), (territory, count) => `${count.toLocaleString('en-US')} ${territory}`);

const stateOpinionTopic = 'state-court-indian-law';
/** A state court's opinion: one the scripts found, or one added by hand that names its court. */
const isStateOpinion = (record: SourceRecord) => (record.topics ?? []).includes(stateOpinionTopic) || (record.kind === 'state-case' && Boolean(record.citation.authority));

/** State court opinions found by scripts/caselaw/state_court_opinions.py, less those held for a privacy review. */
const stateCourtOpinions = () =>
	[...sources().values()].filter((record) => isStateOpinion(record) && record.citation.title).map((record) => sourceItem(record, record.citation.authority));

/** How many state court opinions the scripts held for a privacy review: the Caselaw Access Project's set
 * (research/state-court-opinions/summary.json) and CourtListener's since 2018 (its courtlistener/summary.json). */
function heldBackStateOpinions(): number {
	return ['research/state-court-opinions/summary.json', 'research/state-court-opinions/courtlistener/summary.json'].reduce((total, name) => {
		const file = path.join(repositoryRoot, name);
		return total + (existsSync(file) ? Number((JSON.parse(readFileSync(file, 'utf8')) as { held_for_privacy_review?: number }).held_for_privacy_review ?? 0) : 0);
	}, 0);
}

const federalOpinionTopic = 'federal-court-indian-law';
/** A lower federal court's opinion: one the scripts found, or one added by hand that names a federal court ("9th Cir.", "U.S. District Court, W.D. Oklahoma"). */
const isFederalOpinion = (record: SourceRecord) =>
	(record.topics ?? []).includes(federalOpinionTopic) ||
	(record.kind === 'federal-case' && !isSupremeCourt(record.citation.authority ?? '') && courtName(record.citation.authority ?? '').startsWith('United States '));

/** Lower federal court opinions found by scripts/caselaw/state_court_opinions.py --courts federal, less those held for a privacy review. */
const federalCourtOpinions = () =>
	[...sources().values()].filter((record) => isFederalOpinion(record) && record.citation.title).map((record) => sourceItem(record, record.citation.authority));

/** How many federal court opinions the script held for a privacy review (research/federal-court-opinions/summary.json). */
function heldBackFederalOpinions(): number {
	const file = path.join(repositoryRoot, 'research/federal-court-opinions/summary.json');
	return existsSync(file) ? Number((JSON.parse(readFileSync(file, 'utf8')) as { held_for_privacy_review?: number }).held_for_privacy_review ?? 0) : 0;
}

/** Court cases with a name, by the citation's authority, less the state and federal court opinions, which are collections of their own. */
function casesBy(test: (authority: string) => boolean): () => CollectionItem[] {
	return () =>
		[...sources().values()]
			.filter((record) => typeOf(record) === 'legal_case' && record.citation.title && !isStateOpinion(record) && !isFederalOpinion(record) && test(record.citation.authority ?? ''))
			.map((record) => sourceItem(record, record.citation.authority));
}

const supremeCourt = (authority: string) => authority === 'Supreme Court of the United States';
/** Decisions of Interior's appeals board, their own collection (scripts/law/ibia_decisions.py). */
const indianAppealsBoard = (authority: string) => authority === 'Interior Board of Indian Appeals';

/** The Board's decisions held back for a privacy review (decisions about a child or a protected person), by citation only. */
function heldBackBoardDecisions(): number {
	const file = path.join(repositoryRoot, 'research/ibia/held-back.csv');
	return existsSync(file) ? parseCsv(readFileSync(file, 'utf8')).length : 0;
}

const gamingCommission = 'National Indian Gaming Commission';

/** The genre the Gaming Commission's final decisions are listed under (they are cases, with no genre of their own). */
const gamingCommissionFinalDecision = 'Commission final decision';

/** The Indian Claims Commission's decisions (1948-1978), their own collection (scripts/law/indian_claims_commission.py). */
const claimsCommission = (authority: string) => authority === 'Indian Claims Commission';

/** The Department of the Interior's own decisions, printed in the Land Decisions and Interior Decisions, 1881-1994 (scripts/law/interior_decisions.py). */
const interiorDepartment = 'U.S. Department of the Interior';
/** The Alaska Native Claims Appeal Board was the Department's own board, its decisions printed in the Interior Decisions. */
const interiorBoards = new Set([interiorDepartment, 'Alaska Native Claims Appeal Board']);
const interiorDecision = (authority: string) => interiorBoards.has(authority);

/** The Interior Board of Land Appeals' decisions on Indian allotments (scripts/law/land_appeals_allotments.py). */
const landAppealsBoard = (authority: string) => authority === 'Interior Board of Land Appeals';

/**
 * The Department's decisions in the Land Decisions and Interior Decisions, with the instructions and circulars the same
 * volumes print, which are not cases. The Solicitor's opinions printed there are listed with the Solicitor's opinions.
 */
function interiorDecisions(): CollectionItem[] {
	const printed = (record: SourceRecord) => ((record.citation as { 'container-title'?: string })['container-title'] ?? '').startsWith('Decisions of the Department of the Interior');
	return [
		...casesBy(interiorDecision)().map((item) => ({ ...item, detail: item.detail === interiorDepartment ? 'Decision' : item.detail })),
		...[...sources().values()]
			.filter((record) => kindOf(record) === 'federal-agency-document' && printed(record) && record.citation.author?.some((author) => author.literal === interiorDepartment))
			.map((record) => sourceItem(record, genreOf(record) || undefined))
	];
}

/** The Gaming Commission's reading room: its opinions, letters, enforcement actions and bulletins, and its final decisions, which are cases (scripts/law/nigc_documents.py). */
function gamingCommissionDocuments(): CollectionItem[] {
	return [...sources().values()]
		.filter((record) => (kindOf(record) === 'federal-agency-document' && record.citation.author?.some((author) => author.literal === gamingCommission)) || (typeOf(record) === 'legal_case' && record.citation.authority === gamingCommission))
		.map((record) => sourceItem(record, (record.citation as { genre?: string }).genre ?? gamingCommissionFinalDecision));
}

/** How many of the Gaming Commission's documents are its final decisions, which the Courts and Cases menu lists with the other agency boards. */
export function gamingCommissionFinalDecisionCount(): number {
	return gamingCommissionDocuments().filter((item) => item.detail === gamingCommissionFinalDecision).length;
}

const manualGenre = 'Indian Affairs Manual chapter';

/** The chapters of the Indian Affairs Manual, Indian Affairs' own policy for its offices (scripts/law/indian_affairs_manual.py). */
function indianAffairsManual(): CollectionItem[] {
	return [...sources().values()]
		.filter((record) => kindOf(record) === 'federal-agency-document' && (record.citation as { genre?: string }).genre === manualGenre)
		.map((record) => sourceItem(record, (record.citation as { section?: string }).section));
}

const healthManualCollection = 'Indian Health Manual';

/** The Indian Health Manual's chapters, exhibits and appendices, and the circulars, special general memorandums, transmittal notices and delegations of authority on its site: the Indian Health Service's own policy (scripts/law/indian_health_manual.py). */
function indianHealthManual(): CollectionItem[] {
	return [...sources().values()]
		.filter((record) => kindOf(record) === 'federal-agency-document' && (record.citation as { 'collection-title'?: string })['collection-title'] === healthManualCollection)
		.map((record) => sourceItem(record, (record.citation as { section?: string }).section));
}

const acknowledgmentOffice = 'U.S. Department of the Interior, Office of Federal Acknowledgment';

/** The Department's documents in each federal acknowledgment petition: proposed findings, final determinations and the rest (scripts/law/acknowledgment_petitions.py). */
function acknowledgmentDocuments(): CollectionItem[] {
	return [...sources().values()]
		.filter((record) => kindOf(record) === 'federal-agency-document' && record.citation.author?.some((author) => author.literal === acknowledgmentOffice))
		.map((record) => sourceItem(record, (record.citation as { genre?: string }).genre));
}

const genreOf = (record: SourceRecord) => (record.citation as { genre?: string }).genre ?? '';

/**
 * Congress's own documents on Indian affairs, by genre (scripts/law/congressional_documents.py and scripts/law/crs_reports.py):
 * each listed with its first committee, or for a Congressional Research Service product, the kind of product.
 */
function congressionalDocuments(test: (genre: string) => boolean): () => CollectionItem[] {
	return () =>
		[...sources().values()]
			.filter((record) => kindOf(record) === 'congressional-document' && test(genreOf(record)) && !isEarlySerialSet(record))
			.map((record) => sourceItem(record, genreOf(record).startsWith('CRS') ? genreOf(record) : record.legislative?.committees?.[0] ?? genreOf(record)));
}

const solicitorOffice = 'U.S. Department of the Interior, Office of the Solicitor';

/** The Solicitor's opinions on Indian affairs, 1917-1974 and since 1993 (scripts/law/solicitor_opinions.py). */
function solicitorOpinions(): CollectionItem[] {
	return [...sources().values()]
		.filter((record) => kindOf(record) === 'federal-agency-document' && record.citation.author?.some((author) => author.literal === solicitorOffice))
		.map((record) => sourceItem(record, (record.citation as { number?: string }).number));
}

/** The office's names before and after July 7, 2004 (Pub. L. No. 108-271). */
const accountabilityOffice = new Set(['U.S. General Accounting Office', 'U.S. Government Accountability Office']);

/** The Government Accountability Office's reports, testimony and decisions on Native affairs (scripts/law/oversight_reports.py), each listed with its number. */
function accountabilityOfficeReports(): CollectionItem[] {
	return [...sources().values()]
		.filter((record) => kindOf(record) === 'federal-agency-document' && record.citation.author?.some((author) => accountabilityOffice.has(author.literal ?? '')))
		.map((record) => sourceItem(record, (record.citation as { number?: string }).number));
}

/** The Inspectors General's reports on Native affairs: Interior, Health and Human Services, Justice and the Treasury (scripts/law/oversight_reports.py), each listed with its department. */
function inspectorGeneralReports(): CollectionItem[] {
	return [...sources().values()]
		.filter((record) => kindOf(record) === 'federal-agency-document' && genreOf(record) === 'Inspector General report')
		.map((record) => sourceItem(record, record.citation.author?.[0]?.literal?.replace(/^U\.S\. Department of (?:the )?/, '').replace(/, Office of (?:the )?Inspector General$/, '')));
}

/** The Bureau of Indian Affairs' films and sound recordings on federal Indian policy at the National Archives, Record Group 75 (scripts/law/national_archives_films.py). */
function indianAffairsFilms(): CollectionItem[] {
	return [...sources().values()].filter((record) => (record.topics ?? []).includes('federal-indian-policy-film')).map((record) => sourceItem(record, genreOf(record)));
}

/**
 * The settlements of Native nations' water rights that Congress enacted, one item each, linking to the enacting Act's page
 * (research/water-settlements/enacted-settlements.csv, copied from the Congressional Research Service's report R44148;
 * scripts/law/water_settlements.py). The Acts are counted among the statutes too: this list is the settlements, not the records.
 */
function waterRightsSettlements(): CollectionItem[] {
	const file = path.join(repositoryRoot, 'research/water-settlements/enacted-settlements.csv');
	if (!existsSync(file)) return [];
	const name = nationNameOf();
	return parseCsv(readFileSync(file, 'utf8')).map((row) => ({
		title: row.settlement,
		href: `/laws/public-law-${row.public_law}`,
		year: Number(row.year) || undefined,
		detail: row.nations.split('; ').filter(Boolean).map(name).join('; ') || undefined
	}));
}

/** A congressional document of the Serial Set issued before 1900, whichever script wrote its record. */
function isEarlySerialSet(record: SourceRecord): boolean {
	if ((record.topics ?? []).includes('serial-set')) return true;
	const year = record.citation.issued?.['date-parts']?.[0]?.[0];
	return kindOf(record) === 'congressional-document' && (record.legislative?.govinfo_package ?? '').startsWith('SERIALSET-') && typeof year === 'number' && year < 1900;
}

/**
 * The Congressional Serial Set's documents on American Indians and Alaska Natives: those in the University of Oklahoma's
 * index, 1817-1899 (scripts/law/serial_set.py), the reports on Indian affairs before 1900 scripts/law/congressional_documents.py
 * found, and the Serial Set documents of every year GovInfo holds with Native titles (scripts/law/serial_set_govinfo.py),
 * each with its citation. They are listed here rather than among the committee reports and documents.
 */
function serialSetDocuments(): CollectionItem[] {
	// The Type column lets a reader narrow the list to one kind of paper, such as memorials or letters (Dec. 14, 2026).
	return [...sources().values()].filter(isEarlySerialSet).map((record) => sourceItem(record, documentTypeLabel(record.legislative?.document_type) ?? genreOf(record)));
}

/**
 * The Congressional Record's days and items that name the bill of an Act we hold together with Native people, 1883 on
 * (scripts/law/floor_debate.py), each with its citation; an Act's page lists its own under Legislative history.
 */
function floorDebate(): CollectionItem[] {
	return [...sources().values()]
		.filter((record) => kindOf(record) === 'congressional-document' && (record.topics ?? []).includes('floor-debate'))
		.map((record) => sourceItem(record, (record.citation as { number?: string }).number));
}

/** The Attorneys General's opinions on Indian affairs, 1791 on, and the Office of Legal Counsel's (scripts/law/attorney_general_opinions.py). */
const justiceOpinionAuthors = new Set(['Attorney General of the United States', 'U.S. Department of Justice, Office of Legal Counsel']);

function attorneyGeneralOpinions(): CollectionItem[] {
	return [...sources().values()]
		.filter((record) => kindOf(record) === 'federal-agency-document' && record.citation.author?.some((author) => justiceOpinionAuthors.has(author.literal ?? '')))
		.map((record) => sourceItem(record, genreOf(record).replace(/ opinion$/, '').replace(/'s$/, '') || undefined));
}

/**
 * The Commissioner of Indian Affairs' annual reports printed on their own, 1825-1845 and 1921-1932 (scripts/law/commissioner_reports.py).
 * Those of 1899-1920 were printed in the Serial Set and are listed there.
 */
function commissionerReports(): CollectionItem[] {
	return [...sources().values()]
		.filter((record) => kindOf(record) === 'federal-agency-document' && genreOf(record) === 'Annual report' && record.citation.author?.some((author) => author.literal === 'United States Office of Indian Affairs'))
		.map((record) => sourceItem(record));
}

/** The American State Papers' Class II, Indian Affairs, 1789-1827, in two volumes (scripts/law/american_state_papers.py). */
function americanStatePapers(): CollectionItem[] {
	return [...sources().values()]
		.filter((record) => kindOf(record) === 'congressional-document' && (record.citation as { 'collection-title'?: string })['collection-title'] === 'Class II, Indian Affairs')
		.map((record) => sourceItem(record, (record.citation as { volume?: string }).volume ? `Volume ${(record.citation as { volume?: string }).volume}` : undefined));
}

/** Concurrent resolutions of Congress on Native people, printed in the Statutes at Large; they are not laws, so the statutes leave them out. */
function concurrentResolutions(): CollectionItem[] {
	return [...sources().values()]
		.filter((record) => kindOf(record) === 'congressional-document' && genreOf(record) === 'Concurrent resolution')
		.map((record) => sourceItem(record, (record.citation as { number?: string }).number));
}

function nationNameOf(): (id: string) => string {
	const names = new Map(nations().map((nation) => [nation.id, nation.names.official]));
	return (id) => names.get(id) ?? id;
}

const tribesOf = (record: SourceRecord) => {
	const name = nationNameOf();
	return record.tribes?.map(name).join('; ') || undefined;
};

/** A notice names up to dozens of nations; the list shows the first three and counts the rest. */
function repatriationNotices(): CollectionItem[] {
	const name = nationNameOf();
	return [...sources().values()].filter(isRepatriationNotice).map((record) => {
		const named = (record.tribes ?? []).map(name);
		return sourceItem(record, named.length === 0 ? undefined : named.length <= 3 ? named.join('; ') : `${named.slice(0, 3).join('; ')} and ${named.length - 3} more`);
	});
}

export const collections: Collection[] = [
	// Native nations
	{
		identifier: 'native-nations', list: '/nations/directory', search: { group: 'nation' },
		title: 'Native Nations',
		group: 'Native nations',
		detailHeader: 'States',
		related: { label: 'Coverage', href: '/nations/coverage' },
		// The nations by recognition, not by what the site holds about them (Trevor, Nov. 27, 2026: "native nations should go by count").
		breakdown: nationBreakdown,
		copyCounts: true,
		items: () =>
			nations()
				.filter((nation) => nation.entity_type === 'native-nation')
				.map((nation) => ({ title: nation.names.official, href: `/nations/${nation.id}`, detail: [...new Set(nation.states?.map((place) => place.state))].join(', ') || undefined, copies: nationCopies(nation.id) }))
	},
	{
		identifier: 'governing-documents', search: { group: 'document' },
		title: 'Governing Document Histories',
		group: 'Native nations',
		breakdown: () => {
			const histories = documentHistories();
			return [counted(histories.reduce((sum, history) => sum + history.versions.length, 0), 'version', 'versions'), `for ${counted(distinct(histories.flatMap((history) => history.nations ?? [])), 'nation', 'nations')}`];
		},
		detailHeader: 'Nation',
		items: () => {
			const name = nationNameOf();
			return documentHistories().map((history) => ({
				title: history.title,
				href: history.nations?.[0] ? `/nations/${history.nations[0]}#document-${history.id}` : undefined,
				detail: history.nations?.map(name).join('; ')
			}));
		}
	},
	{ identifier: 'tribal-constitutions', search: { group: 'document' }, title: 'Constitutions', group: 'Native nations', detailHeader: 'Nation', sourceKinds: ['tribal-constitution'], items: sourcesOfKind(['tribal-constitution'], tribesOf) },
	{ identifier: 'tribal-codes', search: { group: 'document' }, title: 'Codes and Laws', group: 'Native nations', detailHeader: 'Nation', sourceKinds: ['tribal-code', 'tribal-court-rule'], items: sourcesOfKind(['tribal-code', 'tribal-court-rule'], tribesOf) },
	// The federal self-governance, self-determination and block grant programs nation pages list (Trevor, Nov. 26, 2026: "make self-governance a collection").
	{
		identifier: 'federal-programs',
		search: { group: 'reference', label: 'Federal program' },
		title: 'Self-Governance and Federal Programs',
		group: 'Native nations',
		detailHeader: 'Nations taking part',
		list: '/nations/federal-programs',
		items: () => programSummaries().map(({ program, count }) => ({ title: program.title, href: federalProgramPage(program.key), detail: count.toLocaleString('en-US') })),
		breakdown: () => [`${counted(nationsInPrograms(), 'nation takes', 'nations take')} part`]
	},
	{ identifier: 'intergovernmental-agreements', search: { group: 'document' }, title: 'Compacts and Agreements', group: 'Native nations', detailHeader: 'Nation', sourceKinds: ['intergovernmental-agreement'], items: sourcesOfKind(['intergovernmental-agreement'], tribesOf) },
	{
		identifier: 'oklahoma-state-tribal-agreements',
		search: { group: 'document' },
		title: 'Oklahoma State-Tribal Agreements',
		group: 'Native nations',
		detailHeader: 'Nation',
		sourceKinds: ['intergovernmental-agreement'],
		// A filing with no copy on this site has no link: the register gives no page of its own to a filing.
		items: () => oklahomaAgreements().map((record) => {
			const item = sourceItem(record, tribesOf(record));
			return item.href?.startsWith('/copies/') ? item : { ...item, href: undefined };
		})
	},
	{
		identifier: 'approved-nation-laws',
		search: { group: 'document' },
		title: 'Nations’ Laws Approved by Federal Agencies',
		group: 'Native nations',
		detailHeader: 'Kind and nation',
		sourceKinds: ['tribal-code', 'federal-agency-document'],
		items: approvedNationLaws
	},
	{
		identifier: 'historic-nation-laws',
		search: { group: 'document' },
		title: 'Nations’ Historic Laws',
		group: 'Native nations',
		detailHeader: 'Nation',
		sourceKinds: ['tribal-code', 'tribal-constitution', 'other'],
		items: historicNationLaws
	},
	{
		identifier: 'stories', list: '/stories', search: { group: 'story' },
		title: 'Stories',
		group: 'Native nations',
		detailHeader: 'Nation',
		items: () => storySummaries().map((story) => ({ title: story.title, href: `/stories/${story.id}`, detail: story.nations.map((nation) => nation.name).join('; ') || undefined })),
		breakdown: () => [`from ${counted(distinct(storySummaries().flatMap((story) => story.nations.map((nation) => nation.name))), 'nation', 'nations')}`]
	},
	// The languages nations' records name, and their families (language pages, approved Nov. 27, 2026).
	{
		identifier: 'languages', search: { group: 'reference', label: 'Language' },
		title: 'Languages',
		group: 'Native nations',
		detailHeader: 'ISO 639-3',
		list: '/languages',
		items: () => languages().map((language) => ({ title: language.name, href: `/languages/${language.tag}`, detail: language.iso_639_3.code })),
		breakdown: () => [`in ${counted(languageFamilies().length, 'family', 'families')}`, counted(languages().filter((language) => !language.family).length, 'isolate', 'isolates')]
	},
	{
		identifier: 'language-families', search: { group: 'reference', label: 'Language family' },
		title: 'Language Families',
		group: 'Native nations',
		detailHeader: 'Languages',
		items: () => languageFamilies().map((family) => ({ title: `${family.name} languages`, href: familyPath(family.name), detail: String(family.members.length) }))
	},

	// Federal law
	{ identifier: 'treaties', search: { group: 'law', label: 'Treaty' }, title: 'Treaties and Agreements', group: 'Federal law', detailHeader: 'Nation', items: treaties },
	{ identifier: 'federal-statutes', search: { group: 'law', label: 'Statute' }, title: 'Statutes', group: 'Federal law', sourceKinds: ['federal-statute'], items: statutes },
	{ identifier: 'federal-regulations', search: { group: 'law', label: 'Regulation' }, title: 'Regulations', group: 'Federal law', sourceKinds: ['federal-regulation'], items: sourcesOfKind(['federal-regulation']) },
	// Each section in force of Title 25 of the Code and of 25 C.F.R., listed on its chapter's or part's page (title-25-sections.ts).
	{ identifier: 'united-states-code-sections', list: '/laws/usc-25', search: { group: 'law', label: 'U.S. Code section' }, title: 'U.S. Code Sections (Title 25)', group: 'Federal law', detailHeader: 'Chapter', items: () => allSections('code'), breakdown: (items) => [`in ${counted(distinct(items.map((item) => item.detail)), 'chapter', 'chapters')}`] },
	{ identifier: 'regulation-sections', search: { group: 'law', label: 'Regulation section' }, title: 'Regulation Sections (25 C.F.R.)', group: 'Federal law', detailHeader: 'Part', items: () => allSections('regulations'), breakdown: (items) => [`in ${counted(distinct(items.map((item) => item.detail)), 'part', 'parts')}`] },
	{ identifier: 'executive-orders', list: '/laws/executive-orders', search: { group: 'law', label: 'Executive order' }, title: 'Executive Orders', group: 'Federal law', sourceKinds: ['executive-order'], items: sourcesOfKind(['executive-order']) },
	{ identifier: 'federal-register-notices', search: { group: 'law', label: 'Federal Register notice' }, title: 'Federal Register Notices', group: 'Federal law', sourceKinds: ['federal-register-notice'], items: sourcesOfKind(['federal-register-notice']) },
	{
		identifier: 'repatriation-notices',
		search: { group: 'law', label: 'Repatriation notice' },
		title: 'Repatriation Notices',
		group: 'Federal law',
		detailHeader: 'Nations',
		sourceKinds: ['federal-register-notice'],
		items: repatriationNotices
	},
	{ identifier: 'federal-acknowledgment', search: { group: 'law', label: 'Acknowledgment document' }, title: 'Federal Acknowledgment Petitions', group: 'Federal law', detailHeader: 'Kind', sourceKinds: ['federal-agency-document'], items: acknowledgmentDocuments },
	{ identifier: 'solicitor-opinions', search: { group: 'law', label: 'Solicitor’s opinion' }, title: 'Solicitor’s Opinions', group: 'Federal law', detailHeader: 'Number', sourceKinds: ['federal-agency-document'], items: solicitorOpinions },
	{ identifier: 'indian-affairs-films', search: { group: 'law', label: 'Indian Affairs film or recording' }, title: 'Indian Affairs Films and Recordings', group: 'Federal law', detailHeader: 'Kind', sourceKinds: ['federal-agency-document'], items: indianAffairsFilms },
	{ identifier: 'serial-set', search: { group: 'law', label: 'Serial Set document' }, title: 'Congressional Serial Set', group: 'Federal law', detailHeader: 'Type', sourceKinds: ['congressional-document'], items: serialSetDocuments },
	{ identifier: 'floor-debate', search: { group: 'law', label: 'Floor debate' }, title: 'Floor Debate (Congressional Record)', group: 'Federal law', detailHeader: 'Citation', sourceKinds: ['congressional-document'], items: floorDebate },
	{ identifier: 'national-indian-gaming-commission', search: { group: 'law', label: 'Gaming Commission document' }, title: 'Gaming Commission Opinions and Actions', group: 'Federal law', detailHeader: 'Kind', sourceKinds: ['federal-agency-document'], items: gamingCommissionDocuments },
	{
		identifier: 'water-rights-settlements',
		search: { group: 'law', label: 'Water rights settlement' },
		title: 'Indian Water Rights Settlements',
		group: 'Federal law',
		detailHeader: 'Nations',
		items: waterRightsSettlements
	},
	{ identifier: 'congressional-hearings', search: { group: 'law', label: 'Congressional hearing' }, title: 'Congressional Hearings', group: 'Federal law', detailHeader: 'Committee', sourceKinds: ['congressional-document'], items: congressionalDocuments((genre) => genre === 'Hearing') },
	{ identifier: 'committee-reports', search: { group: 'law', label: 'Committee report' }, title: 'Committee Reports', group: 'Federal law', detailHeader: 'Committee', sourceKinds: ['congressional-document'], items: congressionalDocuments((genre) => genre === 'House report' || genre === 'Senate report') },
	{ identifier: 'committee-prints', search: { group: 'law', label: 'Committee print' }, title: 'Committee Prints', group: 'Federal law', detailHeader: 'Committee', sourceKinds: ['congressional-document'], items: congressionalDocuments((genre) => genre === 'Committee print' || genre === 'Congressional document' || genre === 'House document' || genre === 'Senate document') },
	{ identifier: 'congressional-research-service-reports', search: { group: 'law', label: 'Congressional Research Service product' }, title: 'Congressional Research Service Reports', group: 'Federal law', detailHeader: 'Kind', sourceKinds: ['congressional-document'], items: congressionalDocuments((genre) => genre.startsWith('CRS')) },
	// Royce's land cessions (1899), each opening on the Map page at its year (historic maps, 2026-11-26).
	{
		identifier: 'land-cessions', list: '/nations/land-cessions',
		search: { group: 'law', label: 'Land cession' },
		title: 'Land Cessions',
		group: 'Federal law',
		detailHeader: 'Named in Royce’s schedule',
		items: () => landCessions().map((cession) => ({ title: `Royce cession ${cession.royce}`, href: `/nations/map?cession=${cession.royce}`, year: cession.dates[0] ? Number(cession.dates[0].slice(0, 4)) : undefined, detail: cession.schedule }))
	},
	{ identifier: 'indian-affairs-manual', search: { group: 'law', label: 'Indian Affairs Manual chapter' }, title: 'Indian Affairs Manual', group: 'Federal law', detailHeader: 'Part', sourceKinds: ['federal-agency-document'], items: indianAffairsManual },
	{ identifier: 'accountability-office-reports', search: { group: 'law', label: 'Government Accountability Office report' }, title: 'Government Accountability Office Reports', group: 'Federal law', detailHeader: 'Number', sourceKinds: ['federal-agency-document'], items: accountabilityOfficeReports },
	{ identifier: 'inspector-general-reports', search: { group: 'law', label: 'Inspector General report' }, title: 'Inspector General Reports', group: 'Federal law', detailHeader: 'Department', sourceKinds: ['federal-agency-document'], items: inspectorGeneralReports },
	{ identifier: 'indian-health-manual', search: { group: 'law', label: 'Indian Health Manual document' }, title: 'Indian Health Manual', group: 'Federal law', detailHeader: 'Part or series', sourceKinds: ['federal-agency-document'], items: indianHealthManual },
	{ identifier: 'attorney-general-opinions', search: { group: 'law', label: 'Attorney General’s opinion' }, title: 'Attorney General Opinions', group: 'Federal law', detailHeader: 'Kind', sourceKinds: ['federal-agency-document'], items: attorneyGeneralOpinions },
	{ identifier: 'commissioner-reports', search: { group: 'law', label: 'Commissioner of Indian Affairs report' }, title: 'Commissioner of Indian Affairs Reports', group: 'Federal law', sourceKinds: ['federal-agency-document'], items: commissionerReports },
	{ identifier: 'american-state-papers', search: { group: 'law', label: 'American State Papers volume' }, title: 'American State Papers (Indian Affairs)', group: 'Federal law', detailHeader: 'Volume', sourceKinds: ['congressional-document'], items: americanStatePapers },
	{ identifier: 'concurrent-resolutions', search: { group: 'law', label: 'Concurrent resolution' }, title: 'Concurrent Resolutions', group: 'Federal law', detailHeader: 'Number', sourceKinds: ['congressional-document'], items: concurrentResolutions },

	// State law
	{ identifier: 'state-statutes', search: { group: 'state-law', label: 'State statute' }, title: 'State Statutes', group: 'State law', detailHeader: 'State', sourceKinds: ['state-statute'], items: stateStatutes, breakdown: stateBreakdown },
	{ identifier: 'state-regulations', search: { group: 'state-law', label: 'State regulation' }, title: 'State Regulations', group: 'State law', detailHeader: 'State', sourceKinds: ['state-regulation'], items: stateRegulations, breakdown: stateBreakdown },
	{ identifier: 'state-attorney-general-opinions', search: { group: 'state-law', label: 'State attorney general opinion' }, title: 'State Attorney General Opinions', group: 'State law', detailHeader: 'State', sourceKinds: ['state-agency-document'], items: stateAttorneyGeneralOpinions, breakdown: stateBreakdown },
	{ identifier: 'state-indian-affairs-reports', search: { group: 'state-law', label: 'State Indian affairs report' }, title: 'State Indian Affairs Reports', group: 'State law', detailHeader: 'State', sourceKinds: ['state-agency-document'], items: stateIndianAffairsReports, breakdown: stateBreakdown },
	{ identifier: 'territorial-laws', search: { group: 'state-law', label: 'Territorial law' }, title: 'Territorial Laws', group: 'State law', detailHeader: 'Territory', sourceKinds: ['territorial-statute'], items: territorialLaws, breakdown: territoryBreakdown },

	// Courts and cases
	{ identifier: 'supreme-court-cases', search: { group: 'case', label: 'Court case' }, title: 'U.S. Supreme Court Cases', group: 'Courts and cases', items: casesBy(supremeCourt) },
	{ identifier: 'other-court-cases', search: { group: 'case', label: 'Court case' }, title: 'Other Court Cases', group: 'Courts and cases', detailHeader: 'Court', items: casesBy((authority) => !supremeCourt(authority) && !indianAppealsBoard(authority) && !claimsCommission(authority) && !interiorDecision(authority) && !landAppealsBoard(authority) && authority !== gamingCommission) },
	{ identifier: 'interior-decisions', search: { group: 'case', label: 'Interior Department decision' }, title: 'Interior Department Decisions', group: 'Courts and cases', detailHeader: 'Kind', sourceKinds: ['federal-agency-document'], items: interiorDecisions },
	{ identifier: 'interior-board-of-land-appeals', search: { group: 'case', label: 'Interior Board of Land Appeals decision' }, title: 'Interior Board of Land Appeals Decisions', group: 'Courts and cases', items: casesBy(landAppealsBoard) },
	{
		identifier: 'interior-board-of-indian-appeals',
		search: { group: 'case', label: 'Interior Board of Indian Appeals decision' },
		title: 'Interior Board of Indian Appeals Decisions',
		group: 'Courts and cases',
		items: casesBy(indianAppealsBoard),
		heldBack: heldBackBoardDecisions,
		heldBackReason: 'held back for a privacy review'
	},
	{
		identifier: 'indian-claims-commission',
		search: { group: 'case', label: 'Indian Claims Commission decision' },
		title: 'Indian Claims Commission Decisions',
		group: 'Courts and cases',
		items: casesBy(claimsCommission)
	},
	{
		identifier: 'federal-court-opinions', search: { group: 'case', label: 'Lower federal court opinion' },
		title: 'Lower Federal Court Opinions',
		group: 'Courts and cases',
		detailHeader: 'Court',
		items: federalCourtOpinions,
		heldBack: heldBackFederalOpinions,
		heldBackReason: 'held back for a privacy review'
	},
	{
		identifier: 'state-court-opinions', search: { group: 'case', label: 'State court opinion' },
		title: 'State Court Opinions',
		group: 'Courts and cases',
		detailHeader: 'Court',
		items: stateCourtOpinions,
		heldBack: heldBackStateOpinions,
		heldBackReason: 'held back for a privacy review'
	},
	{
		identifier: 'tribal-court-opinions', search: { group: 'case', label: 'Tribal court opinion' },
		title: 'Tribal Court Opinions',
		group: 'Courts and cases',
		detailHeader: 'Court',
		items: () => tribalCourtOpinions().map((opinion) => ({ title: opinion.name, href: opinion.path, year: Number(opinion.year) || undefined, detail: opinion.court, copies: [copiesIndexed().byKey.get(opinion.key)].filter((copy) => copy !== undefined) })),
		heldBack: heldBackOpinionCount,
		heldBackReason: 'held back for a privacy review'
	},
	{
		identifier: 'supreme-courts', list: '/supreme-court', search: { group: 'case', label: 'U.S. Supreme Court' },
		title: 'U.S. Supreme Courts',
		group: 'Courts and cases',
		detailHeader: 'Years',
		items: () => courtsWithPages().map((court) => ({ title: court.name, href: courtPath(court.name) ?? undefined, year: Number(court.years.slice(0, 4)), detail: court.years.endsWith('–') ? `${court.years}today` : court.years })),
		years: () => {
			const courts = courtsWithPages();
			const last = courts.at(-1)?.years.split('–')[1];
			return courts.length ? `${courts[0].years.slice(0, 4)}–${last || 'today'}` : '';
		}
	},
	{ identifier: 'courts', search: { group: 'case', label: 'Court' }, title: 'Courts', group: 'Courts and cases', detailHeader: 'Kind', list: '/courts', items: () => namedCourts().map((court) => ({ title: court.name, href: `/courts/${court.key}`, detail: court.kind })), breakdown: (items) => tally(items.map((item) => item.detail ?? 'Court'), (kind, count) => counted(count, kind === 'Court' ? 'other court' : kind.toLowerCase(), kind === 'Court' ? 'other courts' : `${kind.toLowerCase()}s`)) },
	// Last in the group, so site search keeps naming each case by its court's collection, not by its recording.
	{ identifier: 'supreme-court-recordings', search: { group: 'case', label: 'Argument recording' }, title: 'U.S. Supreme Court Argument Recordings', group: 'Courts and cases', detailHeader: 'Recorded by', items: argumentRecordings('supreme'), breakdown: recordingBreakdown },
	{ identifier: 'appeals-court-recordings', search: { group: 'case', label: 'Argument recording' }, title: 'Courts of Appeals Argument Recordings', group: 'Courts and cases', detailHeader: 'Court', items: argumentRecordings('appeals'), breakdown: recordingBreakdown },

	// People
	{ identifier: 'biographies', list: '/biographies', search: { group: 'person', label: 'Biography' }, title: 'Biographies', group: 'People', items: () => biographies().map((person) => ({ title: person.name, href: biographyPath(person.key) })) },
	{
		identifier: 'justices', search: { group: 'person', label: 'U.S. Supreme Court Justice' },
		title: 'U.S. Supreme Court Justices',
		group: 'People',
		detailHeader: 'Years',
		// How many of the site's Supreme Court cases each Justice took part in, as the Supreme Court page counts them (Trevor, Dec. 15, 2026).
		countHeader: 'Cases on this site',
		items: () => peopleIndex().justices.map((justice) => ({ title: justice.name, href: justice.link, year: Number(justice.start.slice(0, 4)), detail: justice.years.endsWith('–') ? `${justice.years}today` : justice.years, count: justice.cases })),
		years: () => {
			const years = peopleIndex().justices.map((justice) => Number(justice.start.slice(0, 4)));
			return years.length ? `${Math.min(...years)}–today` : '';
		}
	},
	{
		identifier: 'presidents', search: { group: 'person', label: 'U.S. President' },
		title: 'U.S. Presidents',
		group: 'People',
		detailHeader: 'Years',
		items: () => peopleIndex().presidents.map((president) => ({ title: president.name, href: president.link, year: president.start, detail: president.years.endsWith('–') ? `${president.years}today` : president.years })),
		years: () => {
			const years = peopleIndex().presidents.map((president) => president.start);
			return years.length ? `${Math.min(...years)}–today` : '';
		}
	},

	// Reference
	// Documents and saved web pages are counted apart (Trevor, Nov. 27, 2026); both are listed together at /copies.
	{ identifier: 'source-copies', search: { group: 'reference', label: 'Source document' }, title: 'Documents', group: 'Reference', list: '/copies', items: () => publicCopies().filter((copy) => !isSavedWebPage(copy)).map(copyItem), breakdown: copyFileBreakdown },
	{ identifier: 'saved-web-pages', search: { group: 'reference', label: 'Saved web page' }, title: 'Saved Web Pages', group: 'Reference', list: '/copies', items: () => publicCopies().filter(isSavedWebPage).map(copyItem), breakdown: webPageBreakdown },
	{
		identifier: 'historic-maps', search: { group: 'reference', label: 'Historic map' },
		title: 'Historic Maps',
		group: 'Reference',
		// Each map opens its own page, with its citation, size and SHA-256 around the scan, not the bare JPEG (Trevor, Dec. 18, 2026: "all files should get there own page").
		items: () => [
			...[...royceSheets().values()].map((sheet) => ({ title: `Royce’s map: ${sheet.name}`, href: sheet.page, year: 1899 })),
			...historicMapScans().map((map) => ({ title: map.title, href: map.images[0].page, year: map.year ?? undefined }))
		],
		breakdown: () => [counted(royceSheets().size, 'sheet', 'sheets') + ' of Royce’s 1899 atlas', counted(historicMapScans().length, 'other map', 'other maps')],
		years: () => {
			const years = [1899, ...historicMapScans().flatMap((map) => (map.year ? [map.year] : []))];
			return `${Math.min(...years)}–${Math.max(...years)}`;
		}
	},
	{ identifier: 'charts', list: '/nations/data', search: { group: 'reference', label: 'Chart' }, title: 'Charts', group: 'Reference', detailHeader: 'Topic', items: () => dataChartList.map((chart) => ({ title: chart.title, href: dataChartTrail(chart).at(-1)?.href, detail: dataChartTrail(chart).at(-2)?.label })), breakdown: (items) => [`in ${counted(distinct(items.map((item) => item.detail)), 'topic', 'topics')}`] },
	{ identifier: 'glossary-terms', list: '/glossary', search: { group: 'term' }, title: 'Glossary Terms', group: 'Reference', items: () => glossary().map((entry) => ({ title: entry.term, href: `/glossary/${entry.id}` })) },
	{ identifier: 'forms', list: '/forms', search: { group: 'page', label: 'Form' }, title: 'Forms', group: 'Reference', items: () => buildFormCatalog().map((form) => ({ title: form.title, href: `/forms/${form.slug}` })) }
];

// Each collection browsed with filters opens on its own page (src/lib/browse-identifiers.ts): Trevor, Dec. 18, 2026, "if no page exists, we should create that page".
for (const collection of collections) collection.list ??= browsePaths[collection.identifier as BrowseIdentifier];

/**
 * Source record kinds that are counted only within Source documents, not as a
 * collection of their own. A kind in neither this list nor any collection's
 * sourceKinds fails tests/collections.test.ts, so a new data set is not missed.
 */
export const kindsCountedOnlyAsSources = ['web-page', 'other', 'journal-article', 'report', 'book', 'book-chapter', 'journal', 'dataset', 'interview', 'uniform-act', 'model-law', 'court-rule', 'federal-case', 'state-case', 'territorial-case', 'tribal-case'];

export interface CollectionCount {
	identifier: string;
	title: string;
	group: CollectionGroup;
	/** Where its card leads: the list of exactly what it counts. */
	href: string;
	count: number;
	/** The years its items cover, such as "1823–2025". */
	years?: string;
	heldBack?: number;
	heldBackReason?: string;
	/** More about its number, as short parts read after it. */
	breakdown?: string[];
	/** Its list's copy columns: one copy for each item, or counts of each item's copies. */
	copyColumns?: 'copy' | 'counts';
}

/** The years a list of items covers, from the earliest to the latest. */
function yearSpan(items: CollectionItem[]): string | undefined {
	const years = items.map((item) => item.year).filter((year): year is number => Boolean(year));
	if (years.length === 0) return undefined;
	const first = Math.min(...years);
	const last = Math.max(...years);
	return first === last ? String(first) : `${first}–${last}`;
}

export const collectionPath = (identifier: string) => `/stats/${identifier}`;

/** Every collection with its count, in registry order, leaving out any that count nothing yet. */
export function collectionCounts(): CollectionCount[] {
	return collections.map(countOf).filter((collection) => collection.count > 0);
}

/** One collection with its count, for its own list page (src/routes/stats/[collection]), which needs no other. */
export function collectionCount(identifier: string): CollectionCount | undefined {
	const collection = collections.find((candidate) => candidate.identifier === identifier);
	const counted = collection ? countOf(collection) : undefined;
	return counted && counted.count > 0 ? counted : undefined;
}

function countOf(collection: (typeof collections)[number]): CollectionCount {
	const items = collection.items();
	const held = collection.heldBack?.() ?? 0;
	const breakdown = collection.breakdown?.(items) ?? documentBreakdown(items);
	const withCopies = items.some((item) => item.copies?.length);
	return {
		identifier: collection.identifier,
		title: collection.title,
		group: collection.group,
		href: collection.list ?? collectionPath(collection.identifier),
		count: items.length,
		...(collection.years ? { years: collection.years() } : yearSpan(items) ? { years: yearSpan(items) } : {}),
		...(held > 0 ? { heldBack: held, heldBackReason: collection.heldBackReason } : {}),
		...(breakdown.length > 0 ? { breakdown } : {}),
		...(withCopies ? { copyColumns: collection.copyCounts ? ('counts' as const) : ('copy' as const) } : {})
	};
}

/** The collections under each heading, for the page, leaving out empty headings. */
export function collectionsByGroup(): { group: CollectionGroup; collections: CollectionCount[] }[] {
	const counts = collectionCounts();
	return collectionGroups
		.map((group) => ({ group, collections: counts.filter((collection) => collection.group === group) }))
		.filter(({ collections }) => collections.length > 0);
}

/** The collections that get their own list page: every one without an existing page that lists it. */
export const listedCollections = () => collections.filter((collection) => !collection.list && collection.items().length > 0);

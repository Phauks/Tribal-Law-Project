/**
 * The Federal collections browsed with filters in the side column and a
 * grouped table (src/lib/collection-browser.ts; Trevor chose this for the
 * executive orders on Nov. 27, 2026, and asked for it to be built so the
 * other Federal collections can use it). Each collection is worked out when
 * the site is built, from the records in content/, and written as one static
 * file (src/routes/page-data), which its page and its items' pages read in
 * the Worker.
 *
 * A collection is added by writing its definition below and listing it in
 * `browseCollections` and in src/lib/browse-identifiers.ts, which gives its
 * page's address.
 */
import { browsePaths, type BrowseIdentifier } from '../browse-identifiers.ts';
import type { BrowseCollection, BrowseColumn, BrowseFacet, BrowseGrouping, BrowseItem } from '../collection-browser.ts';
import { courtName } from '../court-pages.ts';
import { documentTypeLabel } from '../document-types.ts';
import { stateName } from '../nation-labels.ts';
import { presidentTerms } from '../president-terms.ts';
import { collections, type CollectionItem } from './collections.ts';
import { nations, sources, type SourceRecord } from './content.ts';
import { isoOf, orderNumber, orderPresident } from './law-facts.ts';
import { courts as supremeCourts } from './supreme-courts.ts';

const federalLaw = { label: 'Federal law', href: '/laws' };

/** An order's kind, from its record's genre: proclamations and memoranda are kept with the executive orders (scripts/law/presidential_documents.py). */
function orderKind(record: SourceRecord): string {
	const genre = (record.citation as { genre?: string }).genre ?? '';
	return genre === 'Proclamation' ? 'proclamation' : genre === 'Memorandum' ? 'memorandum' : 'executive-order';
}

/** A proclamation's number, from "Proclamation No. 7840" or its title. */
function proclamationNumber(record: SourceRecord): string | undefined {
	return /Proclamation (?:No\. )?(\d+)\b/.exec(`${record.citation.number ?? ''} ${record.citation.title ?? ''}`)?.[1];
}

/**
 * An order's title without what the table's other columns say: its number
 * and date ("Executive Order No. 1598 of Sept. 2, 1912 (…)" reads "…").
 */
function orderTitle(title: string): string {
	const stripped = title
		.replace(/^(?:Executive Order|Proclamation)(?: No\.)? ?\d[\w-]*(?: of [A-Z][a-z]+\.? \d+, \d{4})?,? ?/, '')
		.trim()
		.replace(/^\((.*)\)$/, '$1');
	return stripped || title;
}

const decadeOf = (date: string | undefined) => (date ? `${Math.floor(Number(date.slice(0, 4)) / 10) * 10}s` : undefined);

function executiveOrders(): BrowseCollection {
	const records = [...sources().values()].filter((record) => (record as SourceRecord & { kind?: string }).kind === 'executive-order');
	const presidents: Record<string, string> = {};
	const decades: Record<string, string> = {};
	const items: BrowseItem[] = records.map((record) => {
		const kind = orderKind(record);
		const date = isoOf(record.citation.issued?.['date-parts']?.[0]);
		const president = orderPresident(record);
		const decade = decadeOf(date);
		if (president) presidents[president.key] = president.name;
		if (decade) decades[decade] = decade;
		return {
			key: record.key,
			title: orderTitle(record.citation.title ?? record.key),
			number: kind === 'executive-order' ? orderNumber(record) : kind === 'proclamation' ? proclamationNumber(record) : undefined,
			date,
			values: { kind: [kind], ...(president ? { president: [president.key] } : {}), ...(decade ? { decade: [decade] } : {}) }
		};
	});
	// Presidents in the order they served, for any list that keeps it.
	const presidentOrder = Object.fromEntries(presidentTerms.filter((term) => term.key in presidents).map((term) => [term.key, term.name]));
	return {
		identifier: 'executive-orders',
		title: 'Executive Orders',
		path: '/laws/executive-orders',
		itemPath: '/laws',
		lead: 'Executive orders, proclamations and memoranda',
		itemName: 'order',
		findHint: 'Find an order: a number (6000) or words (Walker River)',
		section: federalLaw,
		facets: [
			{ key: 'kind', label: 'Kind', order: 'given', shown: 3, values: { 'executive-order': 'Executive orders', proclamation: 'Proclamations', memorandum: 'Memoranda' }, single: { 'executive-order': 'Order', proclamation: 'Proclamation', memorandum: 'Memorandum' } },
			{ key: 'president', label: 'President', order: 'count', shown: 6, values: presidentOrder, itemList: true },
			{ key: 'decade', label: 'Decade', order: 'newest', shown: 6, values: decades }
		],
		groupings: [
			{ key: 'president', label: 'President', facet: 'president' },
			{ key: 'decade', label: 'Decade', facet: 'decade', detail: 'president' },
			{ key: 'year', label: 'Year' }
		],
		defaultGroup: 'president',
		columns: [
			{ key: 'number', label: 'No.' },
			{ key: 'date', label: 'Date' },
			{ key: 'kind', label: 'Kind', wide: true },
			{ key: 'president', label: 'President', wide: true }
		],
		items,
		pageSize: 250
	};
}



// ---------------------------------------------------------------------------
// Collections browsed from the Statistics page's registry (Trevor, Dec. 18, 2026: a Statistics card should open the
// collection's own page, "if no page exists, we should create that page"; mockups in
// design/collection-pages/round-1, approved Dec. 18). Each takes the registry's items, so the page lists exactly what
// the card counts, links each item where the card's list does, and adds filters read from the items' records.

/** One filter of a registry collection: the names an item's record gives it; the address form is made from the name. */
interface RecordFacet {
	key: string;
	label: string;
	/** Most numerous first unless given. */
	order?: BrowseFacet['order'];
	/** Values shown before "N more": 6 unless given. */
	shown?: number;
	of: (record: SourceRecord | undefined, item: CollectionItem) => (string | undefined)[];
	itemList?: boolean;
	/** Where a value goes in the list, highest first, for values that do not sort as text, such as the 99th Congress after the 100th. */
	rank?: (name: string) => number;
}

interface RegistryBrowse {
	identifier: BrowseIdentifier;
	lead: string;
	itemName: string;
	findHint: string;
	facets: RecordFacet[];
	/** In the order the Group by buttons show them. A grouping or column whose filter no item has is left out. */
	groupings: BrowseGrouping[];
	/** The grouping a reader sees first; the first one without it. */
	defaultGroup?: string;
	columns: BrowseColumn[];
	/** The number column's text, such as a public law's number; the item's citation without it. */
	number?: (record: SourceRecord | undefined, item: CollectionItem) => string | undefined;
}

const addressForm = (name: string) =>
	name
		.normalize('NFKD')
		.replace(/[\u0300-\u036f]/g, '')
		.toLowerCase()
		.replace(/[^a-z0-9]+/g, '-')
		.replace(/^-|-$/g, '') || 'other';

/** A name as a list shows it, with the entities some sources leave in their text read: "Veterans&apos; Affairs". */
const plainName = (name: string) => name.replaceAll('&apos;', '’').replaceAll('&#39;', '’').replaceAll('&quot;', '"').replaceAll('&amp;', '&').trim();

const sectionOfPath: Record<string, { label: string; href: string }> = {
	laws: federalLaw,
	nations: { label: 'Nations', href: '/nations' },
	'state-law': { label: 'State law', href: '/state-law' },
	cases: { label: 'Courts and cases', href: '/cases' }
};

const dateOf = (record: SourceRecord | undefined, item: CollectionItem) => isoOf(record?.citation.issued?.['date-parts']?.[0]) ?? (item.year ? String(item.year) : undefined);

function fromRegistry(spec: RegistryBrowse): BrowseCollection {
	const collection = collections.find((candidate) => candidate.identifier === spec.identifier);
	if (!collection?.items) throw new Error(`No collection ${spec.identifier} with items in the registry`);
	const path = browsePaths[spec.identifier];
	const records = sources();
	const listed = collection.items();
	// The place most items' pages are, such as /laws.
	const places = new Map<string, number>();
	for (const { key, href } of listed) {
		const place = `/${href?.split('/')[1]}`;
		if (key && href === `${place}/${key}`) places.set(place, (places.get(place) ?? 0) + 1);
	}
	const itemPath = [...places].sort((one, other) => other[1] - one[1])[0]?.[0] ?? path;
	const names: Record<string, Record<string, string>> = Object.fromEntries(spec.facets.map((facet) => [facet.key, {}]));
	const taken = new Map<string, number>();
	const items: BrowseItem[] = listed.map((item) => {
		const record = item.key ? records.get(item.key) : undefined;
		const date = dateOf(record, item);
		const values: Record<string, string[]> = {};
		for (const facet of spec.facets) {
			const found = [...new Set(facet.of(record, item).flatMap((name) => (name ? [plainName(name)] : [])))];
			if (found.length === 0) continue;
			values[facet.key] = found.map((name) => {
				const value = addressForm(name);
				names[facet.key][value] ??= name;
				return value;
			});
		}
		// A key names one row: a case with several recordings has a row for each.
		const base = item.key ?? addressForm(item.title).slice(0, 80);
		const times = (taken.get(base) ?? 0) + 1;
		taken.set(base, times);
		const number = spec.number ? spec.number(record, item) : item.citation;
		const key = times > 1 ? `${base}-${times}` : base;
		// Most items are /laws/<key> or /cases/<key>, which the collection's itemPath gives; the built data of a large collection is read whole.
		const href = item.href === `${itemPath}/${key}` ? undefined : (item.href ?? '');
		return { key, title: item.title, ...(number ? { number } : {}), ...(date ? { date } : {}), values, ...(href === undefined ? {} : { href }) };
	});
	const facets: BrowseFacet[] = spec.facets
		.filter((facet) => Object.keys(names[facet.key]).length > 0)
		.map(({ key, label, order = 'count', shown = 6, itemList, rank }) => ({
			key,
			label,
			order: rank ? 'given' : order,
			shown,
			values: rank ? Object.fromEntries(Object.entries(names[key]).sort((one, other) => rank(other[1]) - rank(one[1]))) : names[key],
			...(itemList ? { itemList } : {})
		}));
	const kept = new Set(facets.map((facet) => facet.key));
	const dated = items.some((item) => item.date);
	const groupings = spec.groupings
		.filter((grouping) => (grouping.facet ? kept.has(grouping.facet) : dated))
		.map((grouping) => (grouping.detail && !kept.has(grouping.detail) ? { ...grouping, detail: undefined } : grouping));
	const columns = spec.columns.filter((column) => (column.key === 'number' ? items.some((item) => item.number) : column.key === 'date' ? dated : kept.has(column.key)));
	return {
		identifier: spec.identifier,
		title: collection.title,
		path,
		itemPath,
		lead: spec.lead,
		itemName: spec.itemName,
		findHint: spec.findHint,
		section: sectionOfPath[path.split('/')[1]],
		facets,
		groupings,
		defaultGroup: groupings.find((grouping) => grouping.key === spec.defaultGroup)?.key ?? groupings[0]?.key ?? 'none',
		columns,
		items,
		pageSize: 250,
		ownLinks: true
	};
}

// ----- Filters shared by many collections -----

const decadeFacet: RecordFacet = { key: 'decade', label: 'Decade', order: 'newest', of: (record, item) => [decadeOf(dateOf(record, item))] };

let nationNames: Map<string, string> | undefined;
const nationName = (id: string) => (nationNames ??= new Map(nations().map((nation) => [nation.id, nation.names.official]))).get(id);

/** The nations a record is about or names as a party, by their official names. */
const nationsOf = (record: SourceRecord | undefined) => [...(record?.tribes ?? []), ...(record?.nations_in_case?.named ?? []).map((named) => named.nation)].map(nationName);

const nationFacet: RecordFacet = { key: 'nation', label: 'Nation', of: nationsOf };

/** The nation a list names in its third column, for items with no record of their own, or several as "A; B". */
const nationOfDetail: RecordFacet = { key: 'nation', label: 'Nation', of: (record, item) => (record?.tribes?.length ? nationsOf(record) : (item.detail ?? '').split('; ')) };

let nationStates: Map<string, string[]> | undefined;
/** The states a record's nations are in, for nations' own laws. */
const nationStateFacet: RecordFacet = {
	key: 'state',
	label: 'State',
	of: (record) => {
		nationStates ??= new Map(nations().map((nation) => [nation.id, [...new Set((nation.states ?? []).map((place) => stateName(place.state)))]]));
		return (record?.tribes ?? []).flatMap((id) => nationStates!.get(id) ?? []);
	}
};

type Jurisdiction = { level?: string; state?: string };
const statesOf = (record: SourceRecord | undefined) => ((record as (SourceRecord & { jurisdictions?: Jurisdiction[] }) | undefined)?.jurisdictions ?? []).map((entry) => (entry.level === 'state' && entry.state ? stateName(entry.state) : undefined));
const stateFacet: RecordFacet = { key: 'state', label: 'State', shown: 8, of: statesOf };

const genreOf = (record: SourceRecord | undefined) => record?.citation.genre;
const kindFacet = (of: RecordFacet['of'] = (record) => [genreOf(record)], label = 'Kind'): RecordFacet => ({ key: 'kind', label, of });

/** A filter whose value is the list's third column, such as a manual's part or a report's department. */
const detailFacet = (key: string, label: string, extra: Partial<RecordFacet> = {}): RecordFacet => ({ key, label, of: (_record, item) => [item.detail], ...extra });

/** Leading numbers first, in number order: "Part 2" before "Part 11". */
const byNumber = (name: string) => -Number.parseFloat(/\d+(\.\d+)?/.exec(name)?.[0] ?? 'Infinity');

const legislativeOf = (record: SourceRecord | undefined) => record?.legislative;
const chamberNames: Record<string, string> = { house: 'House', senate: 'Senate', joint: 'Joint' };
const ordinal = (value: number) => `${value}${['th', 'st', 'nd', 'rd'][value % 100 >= 11 && value % 100 <= 13 ? 0 : value % 10 < 4 ? value % 10 : 0]}`;
const congressName = (congress: number | undefined) => (congress ? `${ordinal(congress)} Congress` : undefined);
const chamberFacet: RecordFacet = { key: 'chamber', label: 'Chamber', shown: 3, of: (record) => [chamberNames[legislativeOf(record)?.chamber ?? '']] };
const congressFacet = (of: (record: SourceRecord | undefined, item: CollectionItem) => number | undefined = (record) => legislativeOf(record)?.congress): RecordFacet => ({
	key: 'congress',
	label: 'Congress',
	rank: (name) => Number.parseInt(name, 10),
	of: (record, item) => [congressName(of(record, item))]
});
const committeeFacet: RecordFacet = { key: 'committee', label: 'Committee', of: (record) => legislativeOf(record)?.committees ?? [] };

/**
 * The Congress sitting on a day: March 4 of each odd year until the 73rd,
 * January 3 since the 74th in 1935 (U.S. Const. amend. XX). A law approved
 * on March 4 before 1935 is the outgoing Congress's, signed as it closed.
 */
function congressOn(date: string | undefined): number | undefined {
	if (!date || date.length < 10) return undefined;
	const year = Number(date.slice(0, 4));
	if (year < 1789) return undefined;
	if (date >= '1935-01-03') return 74 + Math.floor((year - 1935 + (date.slice(5) >= '01-03' ? 0 : -1)) / 2);
	const started = date.slice(5) > '03-04' ? year : year - 1;
	return Math.floor((started - 1789) / 2) + 1;
}

/** Who was President on a day, by the terms the executive orders use. */
function presidentOn(date: string | undefined): string | undefined {
	if (!date || date.length < 10) return undefined;
	return presidentTerms.filter((term) => term.from <= date).at(-1)?.name;
}
const presidentRank = (name: string) => presidentTerms.findIndex((term) => term.name === name);

/** A federal court's name as a list reads it: "Ninth Circuit", "District of South Dakota". */
const shortCourt = (name: string | undefined) =>
	name &&
	courtName(name)
		.replace(/^United States Court of Appeals for the /, '')
		.replace(/^United States District Court for the /, '')
		.replace(/^United States /, 'U.S. ');
const courtFacet: RecordFacet = { key: 'court', label: 'Court', of: (record, item) => [shortCourt(record?.citation.authority ?? item.detail)] };

/** A reported decision's citation, such as "573 U.S. 782". */
const reportCitation = (record: SourceRecord | undefined) => {
	const { volume, page } = record?.citation ?? {};
	const reporter = record?.citation['container-title-short'] ?? record?.citation['container-title'];
	return volume && page && reporter && reporter.length <= 20 ? `${volume} ${reporter} ${page}` : undefined;
};
const citationNumber = (record: SourceRecord | undefined) => record?.citation.number;

/** An Indian Claims Commission decision's kind, from the many ways its records word it. */
function claimsKind(genre: string | undefined): string | undefined {
	if (!genre) return undefined;
	if (/opinion/i.test(genre)) return 'Opinion';
	if (/finding/i.test(genre)) return 'Findings of fact';
	if (/award|judgment/i.test(genre)) return 'Award or judgment';
	if (/order/i.test(genre)) return 'Order';
	return 'Other';
}

/** A state law's Indian law label: core or incidental. */
const relevanceNames: Record<string, string> = { core: 'Core', incidental: 'Incidental' };
const relevanceName = (record: SourceRecord | undefined) => relevanceNames[record?.state_law?.relevance ?? ''];

const dateColumn: BrowseColumn = { key: 'date', label: 'Date' };
const decidedColumn: BrowseColumn = { key: 'date', label: 'Decided' };
const wide = (key: string, label: string): BrowseColumn => ({ key, label, wide: true });
const byDecade = (detail?: string): BrowseGrouping => ({ key: 'decade', label: 'Decade', facet: 'decade', ...(detail ? { detail } : {}) });
const byYear: BrowseGrouping = { key: 'year', label: 'Year' };
const byNation: BrowseGrouping = { key: 'nation', label: 'Nation', facet: 'nation', byName: true, none: 'Without a nation' };
const byState = (detail?: string): BrowseGrouping => ({ key: 'state', label: 'State', facet: 'state', byName: true, none: 'Without a state', ...(detail ? { detail } : {}) });

// ----- Native nations -----

const copyFrom: [RegExp, string][] = [
	[/Bureau of Indian Affairs/, 'Bureau of Indian Affairs'],
	[/University of Oklahoma/, 'University of Oklahoma Law Library'],
	[/Library of Congress/, 'Library of Congress'],
	[/National Indian Law Library/, 'National Indian Law Library'],
	[/Native American Rights Fund/, 'Native American Rights Fund']
];

const registryCollections: RegistryBrowse[] = [
	{
		identifier: 'tribal-constitutions',
		lead: 'Native nations’ constitutions, charters and their amendments',
		itemName: 'constitution',
		findHint: 'Find a constitution: a nation (Navajo) or words (amendment)',
		facets: [
			nationFacet,
			nationStateFacet,
			{ key: 'source', label: 'Copy from', of: (record) => [copyFrom.find(([pattern]) => pattern.test(record?.citation['container-title'] ?? ''))?.[1]] },
			decadeFacet
		],
		groupings: [byNation, byDecade('nation')],
		columns: [dateColumn, wide('nation', 'Nation')]
	},
	{
		identifier: 'tribal-codes',
		lead: 'Native nations’ own codes, ordinances and court rules',
		itemName: 'law',
		findHint: 'Find a law: a nation (Hopi) or words (peacemaking)',
		facets: [nationFacet, nationStateFacet, kindFacet((record) => [record?.kind === 'tribal-court-rule' ? 'Court rules' : 'Codes and laws']), decadeFacet],
		groupings: [byNation, byState('nation'), byYear],
		columns: [dateColumn, wide('nation', 'Nation')]
	},
	{
		identifier: 'intergovernmental-agreements',
		lead: 'Compacts and agreements between Native nations and states',
		itemName: 'agreement',
		findHint: 'Find an agreement: a nation (Rosebud) or words (gaming)',
		facets: [
			nationFacet,
			{ ...stateFacet, of: (record) => { const named = statesOf(record).filter(Boolean); return named.length ? named : nationStateFacet.of(record, { title: '' }); } },
			kindFacet((record) => [genreOf(record) ?? (/Gaming Compacts/.test(record?.citation['container-title'] ?? '') ? 'Gaming compact' : undefined)]),
			decadeFacet
		],
		groupings: [byState('nation'), byNation, byYear],
		columns: [dateColumn, wide('state', 'State'), wide('nation', 'Nation')]
	},
	{
		identifier: 'oklahoma-state-tribal-agreements',
		lead: 'Agreements between the State of Oklahoma and Native nations, filed with its Secretary of State',
		itemName: 'agreement',
		findHint: 'Find an agreement: a nation (Chickasaw) or words (tobacco)',
		facets: [nationFacet, decadeFacet],
		groupings: [byNation, byYear],
		columns: [dateColumn, wide('nation', 'Nation')]
	},
	{
		identifier: 'approved-nation-laws',
		lead: 'Native nations’ laws a federal agency approved, such as leasing rules and water quality standards',
		itemName: 'law',
		findHint: 'Find a law: a nation (Pueblo of Sandia) or words (leasing)',
		facets: [kindFacet(), nationFacet, decadeFacet],
		groupings: [{ key: 'kind', label: 'Kind', facet: 'kind', byName: true, detail: 'nation' }, byNation],
		columns: [dateColumn, wide('kind', 'Kind'), wide('nation', 'Nation')]
	},
	{
		identifier: 'historic-nation-laws',
		lead: 'Native nations’ printed laws and constitutions from before 1930',
		itemName: 'law',
		findHint: 'Find a law: a nation (Choctaw) or words (council)',
		facets: [nationFacet, kindFacet(), decadeFacet],
		groupings: [byNation, byDecade('nation')],
		columns: [dateColumn, wide('nation', 'Nation')]
	},
	{
		identifier: 'governing-documents',
		lead: 'Each governing document of a Native nation, with every version this site holds',
		itemName: 'document',
		findHint: 'Find a document: a nation (Cherokee) or words (gaming compact)',
		facets: [nationOfDetail],
		groupings: [byNation],
		columns: [wide('nation', 'Nation')]
	},

	// ----- Federal law -----

	{
		identifier: 'treaties',
		lead: 'Treaties and agreements between the United States and Native nations',
		itemName: 'treaty',
		findHint: 'Find a treaty: a nation (Cherokee) or a place (Fort Laramie)',
		facets: [nationOfDetail, { key: 'president', label: 'President', rank: presidentRank, of: (record, item) => [presidentOn(dateOf(record, item))] }, decadeFacet],
		groupings: [byDecade('president'), { key: 'president', label: 'President', facet: 'president' }, byYear],
		columns: [dateColumn]
	},
	{
		identifier: 'federal-statutes',
		lead: 'Acts of Congress on Native nations and people',
		itemName: 'act',
		findHint: 'Find an act: a public law (93-638) or words (self-determination)',
		number: (record) => record?.citation.number?.replace(/^Pub\. L\. No\. /, ''),
		facets: [congressFacet((record, item) => Number(/^Pub\. L\. No\. (\d+)-/.exec(record?.citation.number ?? '')?.[1]) || congressOn(dateOf(record, item))), decadeFacet, nationFacet],
		groupings: [{ key: 'congress', label: 'Congress', facet: 'congress', byName: true, none: 'Congress not given' }, byDecade('congress'), byYear],
		columns: [{ key: 'number', label: 'No.' }, dateColumn]
	},
	{
		identifier: 'concurrent-resolutions',
		lead: 'Resolutions of both houses of Congress on Native nations and people',
		itemName: 'resolution',
		findHint: 'Find a resolution: a number (H. Con. Res. 99) or words (contributions)',
		number: (_record, item) => item.detail?.replace(/, \d+\w+ Cong\.$/, ''),
		facets: [congressFacet((_record, item) => Number(/(\d+)\w* Cong\./.exec(item.detail ?? '')?.[1]) || undefined), decadeFacet],
		groupings: [byDecade('congress'), { key: 'congress', label: 'Congress', facet: 'congress', byName: true, none: 'Congress not given' }],
		columns: [{ key: 'number', label: 'No.' }, dateColumn]
	},
	{
		identifier: 'water-rights-settlements',
		lead: 'Acts of Congress settling Native nations’ water rights',
		itemName: 'settlement',
		findHint: 'Find a settlement: a nation (Navajo) or a river (Colorado)',
		facets: [nationOfDetail, decadeFacet],
		groupings: [byDecade('nation'), byNation],
		columns: [dateColumn, wide('nation', 'Nation')]
	},
	{
		identifier: 'federal-regulations',
		lead: 'Federal regulations on Native nations and people, with each edition of Title 25 of the Code of Federal Regulations',
		itemName: 'regulation',
		findHint: 'Find a regulation: words (acknowledgment) or a year (1997)',
		facets: [decadeFacet],
		groupings: [byDecade(), byYear],
		columns: [dateColumn]
	},
	{
		identifier: 'regulation-sections',
		lead: 'Every section of Title 25 of the Code of Federal Regulations, Indians',
		itemName: 'section',
		findHint: 'Find a section: a number (83.11) or words (leasing)',
		facets: [detailFacet('part', 'Part', { rank: byNumber, shown: 8 })],
		groupings: [{ key: 'part', label: 'Part', facet: 'part', byName: true }],
		columns: [{ key: 'number', label: 'Section' }]
	},
	{
		identifier: 'federal-register-notices',
		lead: 'Notices, rules and proposed rules in the Federal Register on Native nations and people',
		itemName: 'notice',
		findHint: 'Find a notice: a nation (Seminole) or words (gaming)',
		facets: [kindFacet(), { key: 'agency', label: 'Agency', of: (record) => [record?.citation.author?.[0]?.literal?.replace(/^U\.S\. /, '')] }, nationFacet, decadeFacet],
		groupings: [byDecade('kind'), byYear],
		columns: [dateColumn, wide('kind', 'Kind')]
	},
	{
		identifier: 'repatriation-notices',
		lead: 'Federal Register notices of the return of ancestors and cultural items to Native nations',
		itemName: 'notice',
		findHint: 'Find a notice: a nation (Osage) or a museum (Peabody)',
		facets: [nationFacet, decadeFacet],
		groupings: [byYear, byNation],
		columns: [dateColumn]
	},
	{
		identifier: 'federal-acknowledgment',
		lead: 'The Interior Department’s findings and decisions on petitions to be acknowledged as a tribe',
		itemName: 'decision',
		findHint: 'Find a decision: a petitioner (Duwamish) or words (final)',
		facets: [{ ...nationFacet, label: 'Petitioner', key: 'petitioner', of: (record) => (record?.tribes ?? []).map((id) => nationName(id) ?? id) }, kindFacet()],
		groupings: [{ key: 'petitioner', label: 'Petitioner', facet: 'petitioner', byName: true, detail: 'kind' }, { key: 'kind', label: 'Kind', facet: 'kind', byName: true }],
		columns: [dateColumn, wide('kind', 'Kind')]
	},
	{
		identifier: 'solicitor-opinions',
		lead: 'Opinions of the Interior Department’s Solicitor on Indian affairs',
		itemName: 'opinion',
		findHint: 'Find an opinion: a number (M-36186) or words (fishing)',
		number: citationNumber,
		facets: [decadeFacet, nationFacet],
		groupings: [byDecade(), byYear],
		columns: [{ key: 'number', label: 'No.' }, dateColumn]
	},
	{
		identifier: 'attorney-general-opinions',
		lead: 'Opinions of the Attorney General and the Office of Legal Counsel on Indian affairs',
		itemName: 'opinion',
		findHint: 'Find an opinion: words (allotment) or a year (1880)',
		facets: [detailFacet('kind', 'Kind'), decadeFacet],
		groupings: [byDecade('kind'), byYear],
		columns: [dateColumn, wide('kind', 'Kind')]
	},
	{
		identifier: 'national-indian-gaming-commission',
		lead: 'The National Indian Gaming Commission’s opinions, letters, actions and decisions',
		itemName: 'document',
		findHint: 'Find a document: a nation (Seminole) or words (bingo)',
		facets: [detailFacet('kind', 'Kind'), nationFacet, decadeFacet],
		groupings: [{ key: 'kind', label: 'Kind', facet: 'kind', byName: true }, byYear],
		columns: [dateColumn, wide('kind', 'Kind')]
	},
	{
		identifier: 'indian-affairs-manual',
		lead: 'The chapters of the Indian Affairs Manual, by part',
		itemName: 'chapter',
		findHint: 'Find a chapter: a number (52 IAM) or words (leasing)',
		facets: [detailFacet('part', 'Part', { rank: byNumber, shown: 8 }), decadeFacet],
		groupings: [{ key: 'part', label: 'Part', facet: 'part', byName: true }, byYear],
		columns: [dateColumn]
	},
	{
		identifier: 'indian-health-manual',
		lead: 'The Indian Health Manual’s chapters, exhibits, circulars, delegations and notices',
		itemName: 'document',
		findHint: 'Find a document: a number (3-14) or words (purchased care)',
		number: citationNumber,
		facets: [detailFacet('part', 'Part', { shown: 8 }), kindFacet(), decadeFacet],
		groupings: [{ key: 'part', label: 'Part', facet: 'part', byName: true }, { key: 'kind', label: 'Kind', facet: 'kind', byName: true }, byYear],
		columns: [{ key: 'number', label: 'No.' }, dateColumn, wide('kind', 'Kind')]
	},
	{
		identifier: 'commissioner-reports',
		lead: 'Annual reports of the Commissioner of Indian Affairs',
		itemName: 'report',
		findHint: 'Find a report: a year (1880) or words (agencies)',
		facets: [decadeFacet],
		groupings: [byDecade(), byYear],
		columns: [dateColumn]
	},
	{
		identifier: 'accountability-office-reports',
		lead: 'Reports, testimony and decisions of the Government Accountability Office on Indian programs',
		itemName: 'report',
		findHint: 'Find a report: a number (GAO-01-459) or words (housing)',
		number: (_record, item) => item.detail,
		facets: [kindFacet(), decadeFacet],
		groupings: [byDecade('kind'), byYear],
		columns: [{ key: 'number', label: 'No.' }, dateColumn, wide('kind', 'Kind')]
	},
	{
		identifier: 'inspector-general-reports',
		lead: 'Inspectors general’s reports on Indian programs',
		itemName: 'report',
		findHint: 'Find a report: a department (Justice) or words (detention)',
		number: citationNumber,
		facets: [detailFacet('department', 'Department'), nationFacet, decadeFacet],
		groupings: [byDecade('department'), { key: 'department', label: 'Department', facet: 'department', byName: true }, byYear],
		columns: [{ key: 'number', label: 'No.' }, dateColumn, wide('department', 'Department')]
	},
	{
		identifier: 'indian-affairs-films',
		lead: 'Films and sound recordings of the Bureau of Indian Affairs, held by the National Archives',
		itemName: 'recording',
		findHint: 'Find a recording: words (school) or a year (1940)',
		facets: [kindFacet(), decadeFacet],
		groupings: [{ key: 'kind', label: 'Kind', facet: 'kind', byName: true }, byDecade('kind')],
		columns: [dateColumn, wide('kind', 'Kind')]
	},
	{
		identifier: 'serial-set',
		lead: 'Congress’s printed documents and reports on Native peoples',
		itemName: 'document',
		findHint: 'Find a document: words (Cherokee removal) or a Congress (25th)',
		facets: [
			kindFacet((record, item) => [documentTypeLabel(legislativeOf(record)?.document_type) ?? item.detail]),
			chamberFacet,
			congressFacet(),
			decadeFacet,
			nationFacet
		],
		groupings: [{ key: 'congress', label: 'Congress', facet: 'congress', detail: 'kind', byName: true }, byDecade('kind'), byYear],
		defaultGroup: 'decade',
		columns: [dateColumn, wide('kind', 'Kind'), wide('chamber', 'Chamber')]
	},
	{
		identifier: 'floor-debate',
		lead: 'The Congressional Record’s pages of debate on bills about Native nations and people',
		itemName: 'debate',
		findHint: 'Find a debate: words (Indian Child Welfare) or a citation (141 Cong. Rec.)',
		facets: [chamberFacet, congressFacet(), decadeFacet],
		groupings: [{ key: 'congress', label: 'Congress', facet: 'congress', detail: 'chamber', byName: true }, byDecade('chamber'), byYear],
		columns: [dateColumn, wide('chamber', 'Chamber')]
	},
	{
		identifier: 'congressional-hearings',
		lead: 'Congressional hearings on Native nations and people',
		itemName: 'hearing',
		findHint: 'Find a hearing: words (tribal courts) or a committee (Indian Affairs)',
		facets: [committeeFacet, chamberFacet, congressFacet(), decadeFacet, nationFacet],
		groupings: [{ key: 'congress', label: 'Congress', facet: 'congress', detail: 'committee', byName: true }, { key: 'committee', label: 'Committee', facet: 'committee', byName: true }, byDecade('committee')],
		columns: [dateColumn, wide('committee', 'Committee')]
	},
	{
		identifier: 'committee-reports',
		lead: 'House and Senate committee reports on bills about Native nations and people',
		itemName: 'report',
		findHint: 'Find a report: a number (105-339) or words (land into trust)',
		number: citationNumber,
		facets: [chamberFacet, congressFacet(), committeeFacet, decadeFacet, nationFacet],
		groupings: [{ key: 'congress', label: 'Congress', facet: 'congress', detail: 'committee', byName: true }, { key: 'committee', label: 'Committee', facet: 'committee', byName: true }, byDecade('committee')],
		columns: [{ key: 'number', label: 'No.' }, dateColumn, wide('committee', 'Committee')]
	},
	{
		identifier: 'committee-prints',
		lead: 'Committee prints on Native nations and people',
		itemName: 'print',
		findHint: 'Find a print: words (Indian education) or a committee (Indian Affairs)',
		facets: [chamberFacet, congressFacet(), committeeFacet, decadeFacet],
		groupings: [byDecade('committee'), { key: 'congress', label: 'Congress', facet: 'congress', detail: 'committee', byName: true }],
		columns: [dateColumn, wide('committee', 'Committee')]
	},
	{
		identifier: 'congressional-research-service-reports',
		lead: 'Congressional Research Service reports and briefs on Indian affairs',
		itemName: 'report',
		findHint: 'Find a report: a number (R46647) or words (McGirt)',
		number: citationNumber,
		facets: [kindFacet((record) => [genreOf(record)?.replace(/^CRS /, '').replace(/^./, (letter) => letter.toUpperCase())]), decadeFacet],
		groupings: [byYear, { key: 'kind', label: 'Kind', facet: 'kind', byName: true }],
		columns: [{ key: 'number', label: 'No.' }, dateColumn, wide('kind', 'Kind')]
	},
	{
		identifier: 'american-state-papers',
		lead: 'The Indian Affairs volumes of the American State Papers',
		itemName: 'volume',
		findHint: 'Find a volume: words (Indian Affairs)',
		facets: [decadeFacet],
		groupings: [byDecade()],
		columns: [dateColumn]
	},

	// ----- State law -----

	{
		identifier: 'state-statutes',
		lead: 'State statute sections on Native nations and people, in force today',
		itemName: 'section',
		findHint: 'Find a section: a citation (Okla. Stat. tit. 10) or words (child welfare)',
		facets: [
			{ ...stateFacet, itemList: true },
			{ key: 'relevance', label: 'Indian law', order: 'given', shown: 2, of: (record) => [relevanceName(record)] },
			nationFacet
		],
		groupings: [byState('relevance'), byYear],
		columns: [wide('state', 'State'), wide('relevance', 'Indian law')]
	},
	{
		identifier: 'state-regulations',
		lead: 'State agencies’ rules on Native nations and people, in force today',
		itemName: 'rule',
		findHint: 'Find a rule: a citation (Wash. Admin. Code) or words (fishing)',
		facets: [{ ...stateFacet, itemList: true }, { key: 'relevance', label: 'Indian law', order: 'given', shown: 2, of: (record) => [relevanceName(record)] }],
		groupings: [byState('relevance'), byYear],
		columns: [wide('state', 'State'), wide('relevance', 'Indian law')]
	},
	{
		identifier: 'state-attorney-general-opinions',
		lead: 'State attorneys general’s opinions on Native nations and people',
		itemName: 'opinion',
		findHint: 'Find an opinion: words (hunting) or a year (1990)',
		number: citationNumber,
		facets: [detailFacet('state', 'State', { shown: 8 }), decadeFacet],
		groupings: [byState(), byDecade('state')],
		columns: [{ key: 'number', label: 'No.' }, dateColumn, wide('state', 'State')]
	},
	{
		identifier: 'state-indian-affairs-reports',
		lead: 'Reports of the states’ Indian affairs commissions and offices',
		itemName: 'report',
		findHint: 'Find a report: words (annual report) or a year (2010)',
		facets: [detailFacet('state', 'State', { shown: 8 }), decadeFacet],
		groupings: [byState(), byDecade('state')],
		columns: [dateColumn, wide('state', 'State')]
	},
	{
		identifier: 'territorial-laws',
		lead: 'Laws of the territories on their Indigenous peoples, land and customs',
		itemName: 'law',
		findHint: 'Find a law: a citation (A.S.C.A.) or words (land)',
		facets: [detailFacet('territory', 'Territory')],
		groupings: [{ key: 'territory', label: 'Territory', facet: 'territory', byName: true }],
		columns: [wide('territory', 'Territory')]
	},

	// ----- Courts and cases -----

	{
		identifier: 'supreme-court-cases',
		lead: 'Cases of the Supreme Court of the United States that reach Native nations and people',
		itemName: 'case',
		findHint: 'Find a case: a party (Cherokee Nation) or words (jurisdiction)',
		number: reportCitation,
		facets: [
			{ key: 'court', label: 'Court', rank: (name) => supremeCourts().findIndex((court) => court.name === name), of: (record) => [(record as (SourceRecord & { supreme_court?: { court?: string } }) | undefined)?.supreme_court?.court] },
			decadeFacet,
			nationFacet
		],
		groupings: [{ key: 'court', label: 'Court', facet: 'court', byName: true, none: 'Court not given' }, byDecade('court'), byYear],
		columns: [{ key: 'number', label: 'Citation' }, decidedColumn, wide('court', 'Court')]
	},
	{
		identifier: 'supreme-court-recordings',
		lead: 'Recordings of the arguments in the Supreme Court’s cases on this site',
		itemName: 'recording',
		findHint: 'Find a recording: a party (Navajo Nation) or words (treaty)',
		facets: [detailFacet('recorded-by', 'Recorded by'), decadeFacet, nationFacet],
		groupings: [byDecade(), byYear],
		columns: [decidedColumn, wide('recorded-by', 'Recorded by')]
	},
	{
		identifier: 'federal-court-opinions',
		lead: 'Opinions of the lower federal courts in cases that reach Native nations, people and lands',
		itemName: 'opinion',
		findHint: 'Find an opinion: a party (Navajo Nation) or words (allotment)',
		facets: [courtFacet, decadeFacet, nationFacet],
		groupings: [{ key: 'court', label: 'Court', facet: 'court', byName: true }, byDecade('court'), byYear],
		defaultGroup: 'decade',
		columns: [decidedColumn, wide('court', 'Court')]
	},
	{
		identifier: 'appeals-court-recordings',
		lead: 'Recordings of the arguments in the Ninth and Tenth Circuits’ cases on this site',
		itemName: 'recording',
		findHint: 'Find a recording: a party (Navajo Nation) or words (water)',
		facets: [detailFacet('court', 'Court'), decadeFacet, nationFacet],
		groupings: [{ key: 'court', label: 'Court', facet: 'court', byName: true }, byDecade('court'), byYear],
		columns: [decidedColumn, wide('court', 'Court')]
	},
	{
		identifier: 'state-court-opinions',
		lead: 'Opinions of state and territorial courts in cases that reach Native nations and people',
		itemName: 'opinion',
		findHint: 'Find an opinion: a party (Cherokee Nation) or words (adoption)',
		facets: [stateFacet, { ...courtFacet, shown: 8 }, decadeFacet, nationFacet],
		groupings: [byState('court'), byDecade('court'), byYear],
		columns: [decidedColumn, wide('court', 'Court')]
	},
	{
		identifier: 'tribal-court-opinions',
		lead: 'Opinions of Native nations’ own courts',
		itemName: 'opinion',
		findHint: 'Find an opinion: a party or words (custom)',
		facets: [detailFacet('court', 'Court', { shown: 8 }), decadeFacet],
		groupings: [{ key: 'court', label: 'Court', facet: 'court', byName: true }, byDecade('court'), byYear],
		columns: [decidedColumn, wide('court', 'Court')]
	},
	{
		identifier: 'indian-claims-commission',
		lead: 'Opinions, findings, orders and awards of the Indian Claims Commission, 1946 to 1978',
		itemName: 'decision',
		findHint: 'Find a decision: a nation (Sioux) or a docket (74)',
		number: citationNumber,
		facets: [kindFacet((record) => [claimsKind(genreOf(record))]), nationFacet, decadeFacet],
		groupings: [byYear, byNation],
		columns: [{ key: 'number', label: 'Docket' }, decidedColumn, wide('kind', 'Kind')]
	},
	{
		identifier: 'interior-board-of-indian-appeals',
		lead: 'Decisions of the Interior Board of Indian Appeals',
		itemName: 'decision',
		findHint: 'Find a decision: a party (Navajo Nation) or words (probate)',
		number: reportCitation,
		facets: [nationFacet, decadeFacet],
		groupings: [byYear, byDecade()],
		columns: [{ key: 'number', label: 'Citation' }, decidedColumn]
	},
	{
		identifier: 'interior-board-of-land-appeals',
		lead: 'Decisions of the Interior Board of Land Appeals that reach Native nations and people',
		itemName: 'decision',
		findHint: 'Find a decision: a party or words (allotment)',
		number: reportCitation,
		facets: [nationFacet, decadeFacet],
		groupings: [byDecade(), byYear],
		columns: [{ key: 'number', label: 'Citation' }, decidedColumn]
	},
	{
		identifier: 'interior-decisions',
		lead: 'Decisions and instructions of the Interior Department and the Alaska Native Claims Appeal Board',
		itemName: 'decision',
		findHint: 'Find a decision: a party or words (allotment)',
		number: reportCitation,
		facets: [detailFacet('kind', 'Kind'), nationFacet, decadeFacet],
		groupings: [byDecade('kind'), byYear],
		columns: [{ key: 'number', label: 'Citation' }, decidedColumn, wide('kind', 'Kind')]
	},
	{
		identifier: 'other-court-cases',
		lead: 'Cases in other courts, such as Canada’s and the territories’, and court rules',
		itemName: 'case',
		findHint: 'Find a case: a party or words (restorative justice)',
		facets: [{ ...courtFacet, shown: 8 }, nationFacet, decadeFacet],
		groupings: [{ key: 'court', label: 'Court', facet: 'court', byName: true }, byDecade('court')],
		columns: [decidedColumn, wide('court', 'Court')]
	}
];

const registryBrowses = Object.fromEntries(registryCollections.map((spec) => [spec.identifier, () => fromRegistry(spec)])) as Record<Exclude<BrowseIdentifier, 'executive-orders'>, () => BrowseCollection>;

/** The collections browsed this way, by their identifier (src/lib/browse-identifiers.ts gives each its address). */
const browseCollections: Record<BrowseIdentifier, () => BrowseCollection> = {
	'executive-orders': executiveOrders,
	...registryBrowses
};

/**
 * The key of a collection's built data is its page's address without the
 * first slash, such as "laws/executive-orders" or "nations/codes", so the
 * offline tools (tools/write-offline-catalog.mjs) find the page from the key.
 */
export const browseDataKey = (identifier: BrowseIdentifier): string => browsePaths[identifier].slice(1);

export const browseKeys = (): string[] => (Object.keys(browseCollections) as BrowseIdentifier[]).map(browseDataKey);

const built = new Map<string, BrowseCollection>();

/** A collection's built data, by its key (browseDataKey). */
export function browseCollection(key: string): BrowseCollection | undefined {
	const identifier = (Object.keys(browseCollections) as BrowseIdentifier[]).find((candidate) => browseDataKey(candidate) === key);
	if (!identifier) return undefined;
	if (!built.has(identifier)) built.set(identifier, browseCollections[identifier]());
	return built.get(identifier);
}

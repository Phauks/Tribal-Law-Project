/**
 * Builds the site search's index, /search/index.json (src/lib/site-search.ts).
 * Trevor asked on Nov. 26, 2026 that search cover every kind of material on
 * the site, now and as new collections are added, and know the names people
 * use, such as "Marshall Trilogy" or "ICWA".
 *
 * Three parts make it:
 *
 * - The collections (src/lib/server/collections.ts). Each says which group
 *   of results lists it; nations, stories and glossary terms are built here
 *   from their own records, nations' laws come from /search/records.json,
 *   and every other collection gives one entry per item. A new collection is
 *   searchable once it has its registry entry.
 * - Pages that are not items of a collection: the site's own pages, federal
 *   offices, data topics, story methods, topics and events, and each
 *   collection's list. tests/search-coverage.test.ts fails when a page has
 *   no entry and no stated reason to be left out.
 * - Other names and sets (content/search/names.yaml), each with a published
 *   basis, added to the entries they name; and what each nation's people are
 *   called, with older names and spellings (content/search/nation-names.yaml).
 *
 * Nations' choices about their own laws and court opinions are applied when
 * the file is served (src/lib/restricted-files.ts, filterSearchIndex).
 */
import { readFileSync } from 'node:fs';
import path from 'node:path';
import { parse } from 'yaml';
import { entityTypeLabels } from '../nation-labels.ts';
import { imageMayBeShown, imagePath } from '../official-images.ts';
import { recognitionBadges } from '../recognition-badges.ts';
import { navigationSections, sectionLinks } from '../site-navigation.ts';
import type { SearchEntry, SearchKind } from '../site-search.ts';
import { bureauRegions, healthAreas } from '../federal-offices.ts';
import { dataTopicLink, dataTopicList } from '../data-chart-list.ts';
import { eventLabels } from '../story-labels.ts';
import { collectionPath, collections, listedCollections, type CollectionItem } from './collections.ts';
import { browsePaths, type BrowseIdentifier, type BrowseSection } from '../browse-identifiers.ts';
import { nations, publicCopies, repositoryRoot, sources, type SourceRecord } from './content.ts';
import { savedCopyFor } from './markdown.ts';
import { copyPagePath, type PublicCopy } from '../public-copies.ts';
import { glossaryTermSummaries, publishedGlossary } from './glossary-entries.ts';
import { isCaseRecord, isLawRecord, recordName, recordPageLink } from './law-records.ts';
import { formerNamesOf, nationIndexRows, otherNamesOf } from './nation-index.ts';
import { publishedStories, storySummaries, storyTags } from './stories.ts';
import { removalJourneys } from './removals.ts';
import { stateCodeList } from './state-codes.ts';
import { citationLine } from './record-citations.ts';
import { lawCitation } from './timeline.ts';
import { journeyYears } from '../removal-journeys.ts';

/** The section a browsed collection's page is in, as a search result names it. */
const browseSectionTitles: Record<BrowseSection, string> = { laws: 'Federal law', nations: 'Native nations', 'state-law': 'State law', cases: 'Courts and cases' };

/** The site's own pages a reader may look for by name. */
export const sitePages: SearchEntry[] = [
	{ kind: 'page', title: 'Native nations', also: ['Nations', 'Tribes'], detail: 'The nations’ directory and map, their own law, history, data and languages', link: '/nations' },
	{ kind: 'page', title: 'Directory of Native nations', also: ['Directory', 'All nations', 'List of tribes'], detail: 'Every nation and community, by first letter and by state', link: '/nations/directory' },
	{ kind: 'page', title: 'Map of Native Nations', also: ['Map', 'Bureau of Indian Affairs Regions', 'Land Areas'], detail: 'Nations by State, Bureau of Indian Affairs Regions and Land Areas', link: '/nations/map' },
	{ kind: 'page', title: 'Coverage', also: ['None Identified', 'What we have found'], detail: 'What each nation page has found so far', link: '/nations/coverage' },
	{ kind: 'page', title: 'Timeline', also: ['History', 'Laws by year', 'Federal Indian policy'], detail: 'Laws, treaties, cases and opinions by year', link: '/nations/timeline' },
	{ kind: 'page', title: 'Removals', also: ['Removal', 'Indian Removal', 'Trail of Tears', 'Forced removal', 'Journeys'], detail: 'Where the United States moved Native nations, and the record of each move', link: '/nations/removals' },
	{ kind: 'page', title: 'Land Cessions', also: ['Land cession', 'Royce', 'Royce cessions', 'Ceded land', 'Indian Land Cessions in the United States'], detail: 'Land Native nations ceded to the United States, 1784 to 1893, as Royce mapped it', link: '/nations/land-cessions' },
	{ kind: 'page', title: 'Indian Claims Commission Homelands', also: ['Homelands', 'Aboriginal title', 'Indian Land Areas Judicially Established', 'Indian Claims Commission map'], detail: 'The land the Indian Claims Commission found each nation held, as mapped in 1978', link: '/nations/homelands' },
	{ kind: 'page', title: 'Reservations Over Time', also: ['1909 map', 'Historic reservations', 'Reservation history', 'Census land areas by year'], detail: 'Reservations on the 1909 map and the Census Bureau’s maps since 1990', link: '/nations/reservations-over-time' },
	{ kind: 'page', title: 'Find the law', also: ['Laws', 'Codes', 'Constitutions'], detail: 'A nation\'s laws, codes and court rules', link: '/nations/law' },
	{ kind: 'page', title: 'Find recourse', also: ['Recourse', 'Remedies', 'Dispute resolution', 'Peacemaking'], detail: 'Where a dispute can be heard, by nation and method', link: '/nations/recourse' },
	{ kind: 'page', title: 'Federal offices', also: ['Bureau of Indian Affairs', 'BIA', 'Indian Health Service', 'IHS', 'Agencies'], detail: 'Bureau of Indian Affairs regions and Indian Health Service areas', link: '/nations/federal-offices' },
	{ kind: 'page', title: 'Self-governance and federal programs', also: ['Self-governance', 'Self-determination', '638 contracts', 'Compacts', 'ISDEAA', '477 plans', 'Indian Housing Block Grants'], detail: 'Federal programs that nations run themselves, and who takes part', link: '/nations/federal-programs' },
	{ kind: 'page', title: 'Languages', also: ['Heritage languages', 'Native languages', 'Language families', 'ISO 639-3', 'Glottolog'], detail: 'The languages nations name, with their codes, dialects, grammars and dictionaries', link: '/languages' },
	{ kind: 'page', title: 'Data and charts', also: ['Data', 'Charts', 'Statistics'], link: '/nations/data' },
	{ kind: 'page', title: 'Federal law by decade', also: ['Federal law chart', 'Documents by decade'], detail: 'How many federal documents about Native nations were made in each decade, by who made them', link: '/laws/by-decade' },
	{ kind: 'page', title: 'Build a table', also: ['Table builder', 'Compare nations', 'Export'], link: '/nations/data/build' },
	{ kind: 'page', title: 'Stories', also: ['Traditional stories', 'Peacemaking stories', 'Treaty stories', 'Accounts', 'Teachings'], detail: 'Stories about law, justice and governance, in the words of the nations and people who tell them', link: '/stories' },
	{ kind: 'page', title: 'Glossary', also: ['Terms', 'Definitions'], detail: 'Defined terms, and how to use them', link: '/glossary' },
	{ kind: 'page', title: 'Federal law', also: ['Federal Indian law', 'Treaties', 'Statutes', 'Regulations', 'Executive orders'], detail: 'Treaties, statutes, the U.S. Code, executive orders, regulations and agency records', link: '/laws' },
	{ kind: 'page', title: 'State law', also: ['State Indian law', 'State statutes', 'State regulations', 'State attorney general opinions'], detail: 'State statutes, regulations, Attorney General opinions and Indian affairs reports', link: '/state-law' },
	{ kind: 'page', title: 'Courts and cases', also: ['Cases', 'Court opinions', 'Case law'], detail: 'Supreme Court cases, tribal, state and other courts\' opinions, and the courts', link: '/cases' },
	{ kind: 'page', title: 'Title 25. Indians', also: ['U.S. Code, Title 25', 'United States Code', '25 U.S.C.', 'Federal Indian law statutes'], detail: 'Title 25 of the United States Code, by chapter, subchapter and section', link: '/laws/usc-25' },
	{ kind: 'page', title: 'Library', also: ['Sources', 'Research'], link: '/library' },
	{ kind: 'page', title: 'Writing', also: ['Essays', 'Foundations', 'Model code', 'Peacemaking code'], detail: 'Foundations, essays, methods and stories, and the codes being written', link: '/writing' },
	{ kind: 'page', title: 'Drafting Standards', also: ['Drafting manual', 'Legislative drafting', 'How the model code is written', 'Shall, must and may'], detail: 'The rules each section of the model code has to meet', link: '/drafting-standards' },
	{ kind: 'page', title: 'Source documents', also: ['Copies', 'Documents', 'Primary sources'], link: '/copies' },
	{ kind: 'page', title: 'Supreme Court', also: ['U.S. Supreme Court', 'Supreme Court cases', 'Justices', 'Courts'], link: '/supreme-court' },
	{ kind: 'page', title: 'Supreme Court timeline', also: ['Timeline of cases', 'All Supreme Court cases', 'How the Justices voted', 'Votes'], detail: 'Every Supreme Court case on this site, oldest first, with how each Justice voted', link: '/supreme-court/timeline' },
	{ kind: 'page', title: 'Courts', also: ['Tribal courts', 'Court directory'], link: '/courts' },
	{ kind: 'page', title: 'People', also: ['Justices', 'Presidents', 'Biographies'], link: '/people' },
	{ kind: 'page', title: 'Biographies', also: ['Native leaders', 'Signers', 'People'], link: '/biographies' },
	{ kind: 'page', title: 'Forms', also: ['Court forms', 'Legal forms', 'Blank forms', 'Templates', 'Fill-in forms', 'Self-help'], detail: 'Forms to file in a Tribal court, and forms for sharing material with this site', link: '/forms' },
	{ kind: 'page', title: 'Statistics', also: ['Stats', 'Counts', 'How many'], detail: 'How many of each kind of material the site holds', link: '/stats' },
	{ kind: 'page', title: 'Foundations', link: '/foundations' },
	{ kind: 'page', title: 'Essays', also: ['Legal history', 'Chapters'], link: '/essays' },
	{ kind: 'page', title: 'Back matter', also: ['Cases by topic'], link: '/back-matter' },
	{ kind: 'page', title: 'News', also: ['Posts', 'Announcements', 'Updates'], detail: 'Posts from the project', link: '/news' },
	{ kind: 'page', title: 'Contributors', also: ['Authors', 'Credits'], link: '/contributors' },
	{ kind: 'page', title: 'Data sets', also: ['Downloads', 'Data'], detail: 'The data, maps and documents behind this site', link: '/downloads' },
	{ kind: 'page', title: 'Order a printed copy', also: ['Book', 'Print', 'Buy'], link: '/book' },
	{ kind: 'page', title: 'Store', also: ['Shop', 'Buy'], link: '/store' },
	{ kind: 'page', title: 'Verify a file', also: ['Checksum', 'SHA-256', 'Hash', 'Check a download'], detail: 'Check that a file you downloaded is the one published here', link: '/verify' },
	{ kind: 'page', title: 'Events', also: ['Calendar', 'Talks', 'Workshops', 'Register', 'Continuing legal education'], detail: 'Talks, panels, workshops and gatherings, and how to register', link: '/events' },
	{ kind: 'page', title: 'About', also: ['Take part'], detail: 'The project, its news and events, and how to take part', link: '/about' },
	{ kind: 'page', title: 'About the project', also: ['About this work'], link: '/about/project' },
	{ kind: 'page', title: 'Sponsorship', also: ['Sponsor', 'Funding', 'Support', 'Donate'], detail: 'How organizations can help fund this work', link: '/sponsor' },
	{ kind: 'page', title: 'Sponsorship levels', also: ['Sponsor levels', 'Monthly gift', 'Yearly gift'], link: '/sponsor/levels' },
	{ kind: 'page', title: 'Using AI with Tribal Law', also: ['AI', 'Artificial intelligence', 'ChatGPT', 'Chatbot'], detail: 'How to use AI tools safely when learning about a nation\'s law', link: '/using-ai' },
	{ kind: 'page', title: 'Timeline to public review', also: ['Public review', 'Roadmap', 'Drafting committee', 'Where things stand'], detail: 'Where the model code stands and the steps to public review', link: '/about/timeline' },
	{ kind: 'page', title: 'Source Watch', also: ['Source watch', 'New documents', 'Federal Register'], detail: 'How new and changed public legal documents are found, and how to ask it to stop', link: '/about/watch' },
	{ kind: 'page', title: 'Acknowledgments', also: ['Credits', 'Land acknowledgment', 'Southern Paiute', 'Nuwuvi'], detail: 'Credits, and the land where this work was written', link: '/acknowledgments' },
	{ kind: 'page', title: 'Changelog', also: ['Versions', 'What changed'], detail: 'What changed in each version', link: '/changelog' },
	{ kind: 'page', title: 'Recent changes', also: ['Changes', 'Edits', 'Page history'], link: '/changes' },
	{ kind: 'page', title: 'Help with this work', also: ['Join', 'Volunteer'], link: '/join' },
	{ kind: 'page', title: 'Project charter', also: ['Charter', 'CARE principles', 'Commitments'], detail: 'How knowledge is gathered, credited, published and protected here', link: '/charter' },
	{ kind: 'page', title: 'Licenses by material', also: ['License', 'Licenses', 'Copyright', 'CC0', 'CC BY'], detail: 'Which license covers each part of the site, the code and the book', link: '/licenses' },
	{ kind: 'page', title: 'Starred', also: ['Saved', 'Favorites', 'Bookmarks', 'Notes', 'Star', 'Shared collection'], detail: 'Pages you starred, with your own notes, kept on this device', link: '/starred' },
	{ kind: 'page', title: 'Following', also: ['Follow', 'Updates', 'Email updates'], link: '/following' },
	{ kind: 'page', title: 'Read offline', also: ['Offline', 'Install'], detail: 'Save pages to read without a connection', link: '/offline' }
];

/** Pages the menus name as coming soon (src/lib/site-navigation.ts): they have no content yet, so search does not send a reader there. */
const notYetPublished = new Set(navigationSections.flatMap((section) => sectionLinks(section).filter((link) => link.soon).map((link) => link.link)));

/** A nation and every name its record gives: the federal list's, its own names, other current names and former ones. */
function nationEntries(): SearchEntry[] {
	const records = new Map(nations().map((record) => [record.id, record]));
	const entries = nationIndexRows().map((row): SearchEntry => {
		const record = records.get(row.id);
		const group = row.entityType === 'native-nation' ? undefined : entityTypeLabels[row.entityType];
		// The seal or logo, only where the nation's page may show it (docs/official-images.md).
		const showsImage = (record?.official_images ?? []).some((image) => image.private_copy && imageMayBeShown(image));
		const badges = recognitionBadges(record?.recognition ?? []);
		const unique = otherNamesOf(row, record);
		const former = formerNamesOf(row, record);
		return {
			kind: 'nation',
			title: row.name,
			...(unique.length > 0 ? { also: unique } : {}),
			...(former.length > 0 ? { former } : {}),
			detail: [group, row.statesText].filter(Boolean).join(' · '),
			...(badges.length > 0 ? { badges } : {}),
			...(showsImage ? { image: imagePath(row.id) } : {}),
			link: `/nations/${row.id}`
		};
	});
	const isFederal = (entry: SearchEntry) => entry.badges?.some((badge) => badge.kind === 'federal') ?? false;
	return [...entries.filter(isFederal), ...entries.filter((entry) => !isFederal(entry))];
}

function termEntries(): SearchEntry[] {
	const aliases = new Map(publishedGlossary().map((record) => [record.id, record.aliases ?? []]));
	return glossaryTermSummaries().map((term) => {
		const also = [...(term.expansion ? [term.expansion] : []), ...(aliases.get(term.id) ?? [])];
		return { kind: 'term', title: term.term, ...(also.length > 0 ? { also } : {}), detail: term.summary, link: term.page };
	});
}

/** A story is found by its title or its nations' names; its detail line is its kind and nations, never a summary (decision record 0019). */
function storyEntries(): SearchEntry[] {
	const stories: SearchEntry[] = storySummaries().map((story) => ({
		kind: 'story',
		title: story.title,
		detail: [story.kind, ...story.nations.map((nation) => nation.name)].join(' · '),
		link: `/stories/${story.id}`
	}));
	const tags: SearchEntry[] = (['methods', 'topics'] as const).flatMap((kind) =>
		storyTags(kind).map((tag) => ({ kind: 'story' as const, title: tag.name, detail: kind === 'methods' ? 'Method' : 'Topic', link: `/stories/${kind}/${tag.id}` }))
	);
	const events = [...new Set(publishedStories().flatMap((record) => (record.affected_by ?? []).map((entry) => entry.event).filter((event): event is string => Boolean(event))))];
	const eventEntries: SearchEntry[] = events
		.filter((event) => eventLabels[event])
		.map((event) => ({ kind: 'story', title: eventLabels[event], detail: 'Event', link: `/stories/events/${event}` }));
	return [...stories, ...tags, ...eventEntries];
}

/** Collections whose items come after the rest of their group where two results match equally: notices and debates, of which there are thousands, a person known only from the records, and bare copies of documents. */
const listedLast = new Set(['federal-register-notices', 'floor-debate', 'serial-set', 'biographies', 'source-copies', 'saved-web-pages']);

/** Whether a copy is one a reader finds through something else search lists: a law or case whose own page shows it, the section of Title 25 it is the published text of, or the full-size scan of a small one. */
function foundThroughAnother(copy: PublicCopy, sections: ReadonlySet<string | undefined>, keys: ReadonlySet<string>): boolean {
	if (copy.records.length === 1 && recordPageLink(copy.records[0])) return true;
	const section = /^united-states-code\/\d{4}\/title-25-section-([^/]+)\.(?:pdf|html?)$/.exec(copy.key)?.[1];
	if (section && sections.has(`/laws/usc-25/${section}`)) return true;
	return /-small\.jpg$/.test(copy.key) && keys.has(copy.key.replace(/-small\.jpg$/, '.jpg'));
}

/** Where a collection's item is found: its record's own page when it has one, else the item's link. */
export function itemLink(item: CollectionItem): string | undefined {
	return recordPageLink(item.key) ?? item.href;
}

/**
 * One entry per item of every collection searched straight from the index
 * (src/lib/server/collections.ts), and every link search reaches through
 * them: each entry's own, and the copy a law or case page shows, which the
 * page's entry finds. The results of `listedLast` come after the others.
 */
export function collectionSearch(): { entries: SearchEntry[]; reached: Set<string> } {
	const entries: SearchEntry[] = [];
	const last: SearchEntry[] = [];
	// Later collections repeat earlier ones (every copy is a source document), so an item is listed once, under the first that has it.
	// Nations' laws known from source records are listed with the other laws and governing documents (search-records.ts).
	const seen = new Set(collections.filter((collection) => collection.search.group === 'document' && collection.sourceKinds).flatMap((collection) => collection.items().map((item) => item.href ?? '')));
	// A section of Title 25 is listed as the section, with its number, not as an older record of the same section.
	const sections = new Set(collections.find((collection) => collection.identifier === 'united-states-code-sections')?.items().map(itemLink));
	const copyKeys = new Set(publicCopies().map((copy) => copy.key));
	for (const collection of collections) {
		const group = collection.search.group;
		if (group === 'nation' || group === 'document' || group === 'story' || group === 'term') continue;
		for (const item of collection.items()) {
			const link = itemLink(item);
			// A copy known only by its file's name has nothing a reader would type.
			if (!link || seen.has(link) || (sections.has(link) && !item.citation) || item.title === item.href?.replace(/^\/copies\/view\//, '')) continue;
			seen.add(link);
			if (group === 'reference' && item.copies?.length === 1 && item.href === copyPagePath(item.copies[0]) && foundThroughAnother(item.copies[0], sections, copyKeys)) continue;
			// The copy a law or case page shows is found through that page.
			if (item.href) seen.add(item.href);
			const copy = item.key ? savedCopyFor(sources().get(item.key)) : undefined;
			if (copy) seen.add(copyPagePath(copy));
			// A law by the name it is known by, such as "General Allotment Act (1887)", and also by its full title.
			// A numbered section is found by its citation and its name together: "25 U.S.C. § 5321. Self-determination contracts".
			const named = item.citation ? `${item.citation}. ${item.title}` : item.title;
			const known = item.key && !item.citation && (group === 'law' || group === 'state-law' || link !== item.href) ? recordName(item.key).name : named;
			// "Act of Dec. 9, 1999" and a state section's bare number say less than the full title, so each is only another name.
			// A statute's list title is its known name, then its official title (collections.ts): the result is headed by the name alone.
			const nameFirst = collection.identifier === 'federal-statutes' && named.startsWith(`${known}: `);
			const title = known.startsWith('Act of ') || (named.startsWith(known) && !nameFirst) ? named : known;
			// ...by its name alone, and by its citation and public law number.
			const cited = item.key ? citationsOf(sources().get(item.key)) : undefined;
			const also = [...new Set([...(named.startsWith(known) ? [] : [known]), named, ...(item.citation ? [item.title] : []), ...(cited?.names ?? []), ...(collection.identifier === 'forms' ? [`${title} form`] : [])])].filter((name) => name !== title);
			const detail = detailLine(collection.search.label, item, cited?.shown);
			(listedLast.has(collection.identifier) ? last : entries).push({ kind: group as SearchKind, title, ...(also.length ? { also } : {}), ...(detail ? { detail } : {}), link });
		}
	}
	return { entries: [...entries, ...last], reached: seen };
}

/**
 * How a case or law is cited: the names that find it ("435 U.S. 191", "Pub. L. No. 95-608") and the
 * citation its result shows, which tells apart cases of one name ("496 F.2d 620 (9th Cir. 1974)").
 */
function citationsOf(record: SourceRecord | undefined): { names: string[]; shown?: string } | undefined {
	if (!record) return undefined;
	const { volume, page, number } = record.citation;
	const publicLaw = /^Pub\. L\. No\. [\d-]+$/.test(number ?? '') ? [number!] : [];
	const isCase = isCaseRecord(record);
	if (!volume || !page || (!isCase && !isLawRecord(record))) return { names: publicLaw };
	const full = isCase ? citationLine(record) : lawCitation(record, '');
	const reported = full.replace(/ \([^)]*\)$/, '');
	if (!reported) return { names: publicLaw };
	const year = record.citation.issued?.['date-parts']?.[0]?.[0];
	return { names: [reported, ...publicLaw], shown: isCase || !year ? full : `${full} (${year})` };
}

/** The line under a result: what it is, its own detail unless that repeats what it is, then its citation, or its year. */
function detailLine(label: string | undefined, item: CollectionItem, citation: string | undefined): string {
	const detail = item.detail && !label?.startsWith(item.detail) ? item.detail.replace(/ \((?:core|incidental)\)/g, '') : undefined;
	const year = item.year && !detail?.includes(String(item.year)) ? String(item.year) : undefined;
	return [label, detail, citation ?? year].filter(Boolean).join(' · ');
}

/** Pages about one thing that no collection lists: federal offices, data topics, each collection's list, and each collection's own page with filters. */
function otherPages(): SearchEntry[] {
	return [
		...bureauRegions.map((office) => ({
			kind: 'reference' as const,
			title: `Bureau of Indian Affairs, ${office.name} Region`,
			// The agency's own short name (bia.gov).
			also: [`BIA ${office.name} Region`],
			detail: 'Federal office',
			link: `/nations/federal-offices/bureau-of-indian-affairs/${office.key}`
		})),
		...healthAreas.map((office) => ({
			kind: 'reference' as const,
			title: `Indian Health Service, ${office.name} Area`,
			// The agency's own short name (ihs.gov).
			also: [`IHS ${office.name} Area`],
			detail: 'Federal office',
			link: `/nations/federal-offices/indian-health-service/${office.key}`
		})),
		// Each removal's page, by the people moved and the years (src/lib/server/removals.ts).
		...removalJourneys().map((journey) => ({ kind: 'reference' as const, title: `${journey.people} removal (${journeyYears(journey.years)})`, also: [journey.peopleFull], detail: 'Removals', link: `/nations/removals/${journey.id}` })),
		...dataTopicList.map((topic) => ({ kind: 'reference' as const, title: topic.title, detail: 'Data and charts', link: dataTopicLink(topic.identifier) })),
		...listedCollections().map((collection) => ({ kind: 'reference' as const, title: collection.title, detail: 'Statistics', link: collectionPath(collection.identifier) })),
		...collections.flatMap((collection) => {
			const link = browsePaths[collection.identifier as BrowseIdentifier];
			return link ? [{ kind: 'reference' as const, title: collection.title, detail: browseSectionTitles[link.split('/')[1] as BrowseSection], link }] : [];
		}),
		// Each state code with an outline: its Indian law sections by title and chapter (src/lib/server/state-codes.ts).
		...stateCodeList().map((code) => ({ kind: 'state-law' as const, title: code.code, also: [`${code.state} statutes`], detail: 'State code', link: code.link }))
	];
}

// ----- Other names and sets (content/search/names.yaml) -----

interface NameBasis {
	source?: string;
	citation: string;
	link: string;
	words: string;
}

export interface SearchNamesFile {
	checked: string;
	names: { names: string[]; item: string; basis: NameBasis }[];
	groups: { names: string[]; items: string[]; basis: NameBasis }[];
}

export function searchNamesFile(): SearchNamesFile {
	return parse(readFileSync(path.join(repositoryRoot, 'content/search/names.yaml'), 'utf8')) as SearchNamesFile;
}

/** Where a name's item is on this site: a source record's page, or the path given. */
export function namedItemLink(item: string): string | undefined {
	return item.startsWith('/') ? item : recordPageLink(item);
}

export interface NationNamesFile {
	checked: string;
	census: { citation: string; link: string };
	peoples: {
		/** The first is the one a result shows. */
		names: string[];
		basis?: NameBasis[];
		partial?: true;
		nations: { nation: string; basis?: NameBasis; census?: { grouping: string; code: string; entry: string } }[];
	}[];
}

/** What nations' peoples are called, as laws, treaties and reports name them (content/search/nation-names.yaml). */
export function nationNamesFile(): NationNamesFile {
	return parse(readFileSync(path.join(repositoryRoot, 'content/search/nation-names.yaml'), 'utf8')) as NationNamesFile;
}

/** A people's names as readers and old documents write them: "Papago", "Papagos", "Papago Indians" and "Papago Tribe". */
function namesAsWritten(names: string[]): string[] {
	return names.flatMap((name) => [name, ...(/[a-z]$/.test(name) && !/[sxz]$/.test(name) ? [`${name}s`] : []), `${name} Indians`, `${name} Tribe`]);
}

/** The entries with the other names and sets they belong to added; a name for something the index has no entry for is left out. */
function withSearchNames(entries: SearchEntry[], file: SearchNamesFile = searchNamesFile(), peoples = nationNamesFile().peoples): SearchEntry[] {
	const also = new Map<string, string[]>();
	const groups = new Map<string, string[][]>();
	for (const name of file.names) {
		const link = namedItemLink(name.item);
		if (link) also.set(link, [...(also.get(link) ?? []), ...name.names]);
	}
	for (const group of file.groups) {
		for (const item of group.items) {
			const link = namedItemLink(item);
			if (link) groups.set(link, [...(groups.get(link) ?? []), group.names]);
		}
	}
	for (const people of peoples) {
		// A result shows the first, such as "Hopi people".
		const shown = `${people.names[0]} people`;
		const names = namesAsWritten(people.names);
		for (const { nation, basis, census } of people.nations) {
			const link = `/nations/${nation}`;
			// A nation whose own record gives the name comes before one that also includes the people: the Nez Perce Tribe before the Colville Reservation's tribes.
			const written = basis || census ? names.map((name) => `${name} people`) : names;
			groups.set(link, [...(groups.get(link) ?? []), [...new Set([shown, ...written])]]);
		}
	}
	return entries.map((entry) => {
		const names = also.get(entry.link);
		const sets = groups.get(entry.link);
		if (!names && !sets) return entry;
		return {
			...entry,
			...(names ? { also: [...new Set([...(entry.also ?? []), ...names])] } : {}),
			...(sets ? { groups: sets } : {})
		};
	});
}

/** The whole index, in the order results are listed within each kind where they match equally: federally recognized nations before other nations and communities, and the site's pages about a thing before its documents. */
export function searchIndex(): SearchEntry[] {
	return withSearchNames([...sitePages.filter((page) => !notYetPublished.has(page.link)), ...nationEntries(), ...storyEntries(), ...termEntries(), ...otherPages(), ...collectionSearch().entries]);
}

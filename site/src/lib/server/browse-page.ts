/**
 * The load of a browsed collection's page, under whichever section it sits
 * (src/lib/browse-identifiers.ts): its built data, without what nations ask
 * the site not to show, viewed with the reader's choices from the address
 * (src/lib/collection-browser.ts).
 */
import { error } from '@sveltejs/kit';
import { browseIdentifierAt, browsePaths, type BrowseIdentifier, type BrowseSection } from '../browse-identifiers.ts';
import { browseView, filterColumn, type BrowseCollection } from '../collection-browser.ts';
import { filterLawItems, type SiteRestrictions } from '../restricted-files.ts';
import type { PageFamily } from '../site-sections.ts';
import { workerEnvironment } from './environment.ts';
import { builtPageData } from './page-data.ts';
import { siteRestrictions } from './site-restrictions.ts';

/** Collections read and parsed, kept for the next reader: the largest hold some 14,000 items, about 4 MB as built. */
const parsed = new Map<string, Promise<BrowseCollection>>();
const parsedAtMost = 4;

/** A browsed collection as built, for its page and its items' pages. */
export function browseCollectionData(identifier: BrowseIdentifier, url: URL): Promise<BrowseCollection> {
	let answer = parsed.get(identifier);
	if (!answer) {
		// Its key is its address without the first slash (src/lib/server/browse-collections.ts, browseDataKey).
		answer = builtPageData<BrowseCollection>('collections', browsePaths[identifier].slice(1), url, { remember: false }).catch((problem: unknown) => {
			// Read again by the next reader; this one gets the error.
			parsed.delete(identifier);
			throw problem;
		});
		if (parsed.size >= parsedAtMost) parsed.delete(parsed.keys().next().value as string);
		parsed.set(identifier, answer);
	}
	return answer;
}

/** A collection's copies of nations' documents some nation restricts: hidden ones left out, cited ones linked to their originals. */
const restricted = new WeakMap<SiteRestrictions, Map<string, BrowseCollection>>();

function withoutRestricted(collection: BrowseCollection, restrictions: SiteRestrictions | undefined): BrowseCollection {
	if (!restrictions || !collection.ownLinks || !collection.items.some((item) => item.href?.startsWith('/copies/'))) return collection;
	let done = restricted.get(restrictions);
	if (!done) restricted.set(restrictions, (done = new Map()));
	const known = done.get(collection.identifier);
	if (known) return known;
	// An item with no href is at itemPath and its key; one with an empty href has no page.
	const pathOf = (key: string) => `${collection.itemPath}/${encodeURIComponent(key)}`;
	const items = filterLawItems(
		collection.items.map((item) => ({ ...item, link: item.href ?? pathOf(item.key) })),
		restrictions
	).map(({ link, ...item }) => ({ ...item, href: link === pathOf(item.key) ? undefined : (link ?? '') }));
	const kept = { ...collection, items };
	done.set(collection.identifier, kept);
	return kept;
}

export async function browsePage(section: BrowseSection, segment: string, url: URL) {
	const identifier = browseIdentifierAt(section, segment);
	if (!identifier) error(404, 'No collection has this address.');
	const environment = workerEnvironment();
	const [built, restrictions] = await Promise.all([browseCollectionData(identifier, url), siteRestrictions(environment.database, environment.ASSETS, url.origin)]);
	const collection = withoutRestricted(built, restrictions);
	const view = browseView(collection, url.searchParams);
	// The side column moves only within the collection, with no link back up to what the section bar already shows (Trevor, Nov. 27, 2026: "left nav becomes navigation for pages beneath, it should not be double nav for what is already in the top nav").
	const family: PageFamily = { title: collection.title, pages: [], filters: filterColumn(view) };
	return { view, section: collection.section, family };
}

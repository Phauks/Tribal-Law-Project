/**
 * Where a federal law's page sits in the list it belongs to: "529 of 695 ·
 * Treaties", with the treaties before and after it (Trevor, Dec. 23, 2026,
 * mockup previous-next-desktop.png in design/visitor-review). Executive
 * orders came first and still follow the list the reader came from
 * (src/routes/laws/[key]/+page.server.ts); every other federal law has one
 * place, in its collection's whole list.
 *
 * The places are a family of page data of their own (src/lib/page-data.ts),
 * so a law added to a list does not change its neighbors' own files, and a
 * page never reads a whole collection, which can hold 4 MB.
 */
import { browsePages, browsePaths, type BrowseIdentifier } from '../browse-identifiers.ts';
import { itemHref, listed, type BrowseCollection, type BrowseItem } from '../collection-browser.ts';
import { readableDate } from '../readable-date.ts';
import { browseCollection } from './browse-collections.ts';
import { sources } from './content.ts';
import { isLawRecord } from './law-records.ts';

export interface PlaceLink {
	label: string;
	href: string;
}

export interface LawPlaceData {
	/** The list, by its identifier (src/lib/browse-identifiers.ts); its name and section are the menus' own, so 52,000 places do not repeat them. */
	list: BrowseIdentifier;
	/** None where a list holds documents a nation may ask the site not to show: its count here could differ from the list's. */
	place?: { position: number; total: number; previous?: PlaceLink; next?: PlaceLink };
}

/** The lists whose items have pages under /laws. Executive orders have their own previous and next, and state law its own section. */
const placed: BrowseIdentifier[] = [...Object.values(browsePages.laws).filter((identifier) => identifier !== 'executive-orders' && identifier !== 'regulation-sections'), 'interior-decisions', 'approved-nation-laws'];

/** Manuals, read by the numbers of their parts and chapters rather than by date. */
const numbered = new Set<BrowseIdentifier>(['indian-affairs-manual', 'indian-health-manual']);

/** The longest title a link to a neighbor shows. */
const longestTitle = 70;

function shortTitle(title: string): string {
	if (title.length <= longestTitle) return title;
	return `${title.slice(0, longestTitle).replace(/[\s,;:]*\s\S*$/, '')}…`;
}

/** A list from first to last: by date, oldest first, or by number. */
export function placedList(collection: BrowseCollection, byNumber: boolean): BrowseItem[] {
	const list = listed(collection, { filters: {}, group: 'none', sort: 'oldest', find: '', more: [], show: collection.pageSize });
	if (!byNumber) return list;
	const nameOf = (item: BrowseItem) => item.number ?? item.title;
	return [...list].sort((one, other) => nameOf(one).localeCompare(nameOf(other), 'en-US', { numeric: true }));
}

/** A neighbor by its date, which is what orders the list; by its number or title where the date says nothing new. */
export function neighborLink(collection: BrowseCollection, neighbor: BrowseItem | undefined, item: BrowseItem, byNumber: boolean): PlaceLink | undefined {
	const href = neighbor && itemHref(collection, neighbor);
	if (!href) return undefined;
	if (!byNumber && neighbor.date && neighbor.date !== item.date) return { label: readableDate(neighbor.date), href };
	if (neighbor.number) return { label: neighbor.number, href };
	return { label: shortTitle(neighbor.title), href };
}

let places: Map<string, LawPlaceData> | undefined;

function allPlaces(): Map<string, LawPlaceData> {
	if (places) return places;
	places = new Map();
	for (const identifier of placed) {
		const path = browsePaths[identifier];
		const collection = browseCollection(path.slice(1));
		if (!collection) continue;
		const byNumber = numbered.has(identifier);
		const list = placedList(collection, byNumber);
		const mayBeHidden = list.some((item) => item.href?.startsWith('/copies/'));
		for (const [index, item] of list.entries()) {
			if (places.has(item.key) || itemHref(collection, item) !== `/laws/${item.key}`) continue;
			places.set(item.key, {
				list: identifier,
				...(mayBeHidden
					? {}
					: {
							place: {
								position: index + 1,
								total: list.length,
								previous: neighborLink(collection, list[index - 1], item, byNumber),
								next: neighborLink(collection, list[index + 1], item, byNumber)
							}
						})
			});
		}
	}
	return places;
}

export interface OtherTreaties {
	total: number;
	/** All of them when there are only a few, else the first by date. */
	treaties: { name: string; link: string }[];
	/** The treaties' list narrowed to the same nations, when not all are named. */
	list?: string;
}

/** The most other treaties a treaty's page names one by one. */
const treatiesNamed = 3;

/** The other treaties of a treaty's nations, as the treaties' list finds them by nation (browse-collections.ts). */
export function otherTreaties(key: string): OtherTreaties | undefined {
	const collection = browseCollection(browsePaths.treaties.slice(1));
	const item = collection?.items.find((candidate) => candidate.key === key);
	const nationsOfItem = item?.values.nation;
	if (!collection || !nationsOfItem?.length) return undefined;
	const others = placedList(collection, false).filter((candidate) => candidate !== item && candidate.values.nation?.some((nation) => nationsOfItem.includes(nation)));
	if (others.length === 0) return undefined;
	const all = others.length <= treatiesNamed;
	return {
		total: others.length,
		treaties: (all ? others : others.slice(0, 1)).map((other) => ({ name: other.title, link: itemHref(collection, other) ?? `/laws/${other.key}` })),
		...(all ? {} : { list: `${collection.path}?${new URLSearchParams(nationsOfItem.map((nation) => ['nation', nation]))}` })
	};
}

/** Every law with a page, so a law in no list has an answer too. */
export const lawPlaceKeys = (): string[] => [...sources().values()].filter((record) => isLawRecord(record) && !record.kind.startsWith('state-') && record.kind !== 'executive-order').map((record) => record.key);

/** A law's place, or an empty answer for a law in no list. */
export const lawPlace = (key: string): LawPlaceData | Record<string, never> => allPlaces().get(key) ?? {};

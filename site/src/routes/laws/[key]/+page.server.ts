import { redirect } from '@sveltejs/kit';
import { browseCollectionOfKind, browsePaths } from '#lib/browse-identifiers.ts';
import { crumbOf, itemFilterColumn, itemPlace, type ItemPlace } from '#lib/collection-browser.ts';
import { browseCollectionData } from '#lib/server/browse-page.ts';
import type { LawMoved, LawPage } from '#lib/server/law-pages.ts';
import type { LawPlaceData, PlaceLink } from '#lib/server/law-places.ts';
import { builtPageData } from '#lib/server/page-data.ts';
import { navigationSectionOf, sectionLinks } from '#lib/site-navigation.ts';
import type { PageFamily } from '#lib/site-sections.ts';
import type { PageServerLoad } from './$types';

// Drawn by the Worker when a reader opens it, from the page's data as built
// (src/lib/server/page-data.ts, src/routes/page-data).
export const prerender = false;

/** Where a law sits: the list it was found in, for its trail and its previous and next. */
export interface LawPlace {
	collection: { title: string; path: string; crumb: string };
	section: { label: string; href: string };
	/** None where the list only names the page's place in the trail. */
	place?: Pick<ItemPlace, 'label' | 'position' | 'total' | 'focus'> & { previous?: PlaceLink; next?: PlaceLink };
}

export const load: PageServerLoad = async ({ params, url }) => {
	const data = await builtPageData<LawPage | LawMoved>('laws', params.key, url);
	// A record of a single Title 25 section: every section has its own page now (src/lib/server/code-outline.ts).
	if ('movedTo' in data) redirect(308, data.movedTo);
	const law: LawPage = data;
	const identifier = browseCollectionOfKind(law.kind);
	if (!identifier) {
		// State law has its own section and trail, and a chapter of Title 25 its own place in the Code.
		if (law.trail || law.navigationSection) return { ...law, browsed: undefined };
		const { list, place } = await builtPageData<Partial<LawPlaceData>>('places', params.key, url);
		const path = list && browsePaths[list];
		const section = path && navigationSectionOf(path);
		const link = section && sectionLinks(section).find((candidate) => candidate.link === path);
		if (!path || !section || !link) return { ...law, browsed: undefined };
		const browsed: LawPlace = { collection: { title: link.label, path, crumb: crumbOf(link.label) }, section: { label: section.title ?? crumbOf(section.label), href: section.home ?? '/laws' }, place: place && { ...place, label: link.label } };
		return { ...law, navigationSection: section.key, browsed: browsed as LawPlace | undefined };
	}
	// An executive order's page follows the list the reader came from, or its President's orders (Trevor, Nov. 27, 2026, mockup C2-order).
	const collection = await browseCollectionData(identifier, url);
	const place = itemPlace(collection, params.key, url.searchParams);
	if (!place) return { ...law, browsed: undefined };
	const family: PageFamily = {
		// No link back up to the collection, which the section bar's menu and the trail already give (Trevor, Nov. 27, 2026); the list's name links to the list only when it is a part of the collection, such as one President's orders.
		title: place.label,
		link: place.focus ? place.href : undefined,
		pages: place.nearby.map((item) => ({ number: item.number, label: item.label, link: item.link })),
		filters: itemFilterColumn(collection)
	};
	const browsed: LawPlace = { collection: { title: collection.title, path: collection.path, crumb: crumbOf(collection.title) }, section: { label: collection.section.label, href: collection.section.href }, place };
	return { ...law, browsed: browsed as LawPlace | undefined, family };
};

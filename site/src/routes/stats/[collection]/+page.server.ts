import { error, redirect } from '@sveltejs/kit';
import { movedStatisticsList } from '#lib/browse-identifiers.ts';
import { collectionCount, collectionPath, collections, holdingOf, listedCollections } from '#lib/server/collections.ts';
import { presidentsByEra } from '#lib/server/justice-pages.ts';
import type { EntryGenerator, PageServerLoad } from './$types';

// One list for each collection the Statistics page counts, so a reader can see what makes up each number (Trevor, Nov. 24, 2026),
// and for each collection with a built page of its own, the old address of its list sending the reader there (Dec. 18, 2026).
// A collection the Worker draws is sent on by the Worker instead (movedStatisticsList, src/lib/browse-identifiers.ts).
export const entries: EntryGenerator = () =>
	[...listedCollections(), ...collections.filter((collection) => collection.list?.startsWith('/') && !collection.list.startsWith('/stats/') && !movedStatisticsList(collectionPath(collection.identifier)))].map(({ identifier }) => ({ collection: identifier }));

export const load: PageServerLoad = ({ params }) => {
	const moved = collections.find((candidate) => candidate.identifier === params.collection && candidate.list);
	if (moved?.list) redirect(308, moved.list);
	const collection = collections.find((candidate) => candidate.identifier === params.collection && !candidate.list);
	if (!collection) error(404, 'Statistics has no collection by that name.');
	const counted = collectionCount(collection.identifier);
	// The Presidents open as portraits grouped by era of federal Indian policy, with the table a switch away (Trevor, Nov. 27, 2026, design/presidents-portraits).
	const portraits = collection.identifier === 'presidents' ? presidentsByEra() : undefined;
	return {
		portraits,
		outline: portraits ? { title: collection.title, items: portraits.map((era) => ({ label: era.title, link: `#${era.id}` })) } : undefined,
		identifier: collection.identifier,
		title: collection.title,
		group: collection.group,
		detailHeader: collection.detailHeader,
		countHeader: collection.countHeader,
		related: collection.related,
		years: counted?.years,
		heldBack: counted?.heldBack,
		heldBackReason: counted?.heldBackReason,
		breakdown: counted?.breakdown,
		copyColumns: counted?.copyColumns,
		// Each item's copies go to the page as numbers only: documents, their pages and saved web pages (Trevor, Nov. 27, 2026).
		items: collection.items().map(({ copies, ...item }) => {
			const holding = copies ? holdingOf(copies) : undefined;
			return holding ? { ...item, holding } : item;
		})
	};
};

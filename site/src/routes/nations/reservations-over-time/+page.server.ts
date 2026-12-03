import { nationNamesAndKinds } from '#lib/server/content.ts';
import { reservationsOverTimePage } from '#lib/server/map-history.ts';
import { landAreasView } from '#lib/server/nations-map.ts';
import type { PageServerLoad } from './$types';

// The Reservations Over Time page (/nations/reservations-over-time): the 1909 map and the Census Bureau's land areas of each year on the shared map, and the maps in a table (src/lib/server/map-history.ts; Trevor approved the mockups, Dec. 3, 2026). No pages are beneath it, so it has no side column.
export const load: PageServerLoad = () => {
	const names = nationNamesAndKinds();
	// The search finds each nation and each land area of today; the details name the nations on the 1909 map's reservations.
	const lands = landAreasView().rows.map((row) => ({ anchor: row.anchor, name: row.name, kindLabel: row.kindLabel, nations: row.nations.map((nation) => ({ id: nation.id, name: nation.name })) }));
	const nations = [...names.entries()].map(([id, entry]) => ({ id, name: entry.name })).sort((first, second) => first.name.localeCompare(second.name, 'en'));
	return { ...reservationsOverTimePage(), lands, nations };
};

/**
 * What the map history pages (Indian Claims Commission Homelands, Reservations Over Time) show when a reader chooses a land area of today or a nation: the Map page's details for it, in brief, with the nations there and a link to each nation's page.
 */
import type { TileMapFeature } from './components/TileMap.svelte';
import type { MapDetails, MapDetailsLine } from './map-details.ts';
import { readableDate } from './readable-date.ts';

/** A row of the Map page's Land areas view, as /nations/map/land-areas.json serves it. */
export interface LandAreaRow {
	anchor: string;
	name: string;
	kindLabel: string;
	nations: { id: string; name: string }[];
}

/** The nations of a place, linked to their pages, one to a line. */
export function nationLinksLine(nations: { id: string; name: string }[]): MapDetailsLine {
	if (nations.length === 0) return { label: 'Nations', value: 'None Identified' };
	return { label: nations.length === 1 ? 'Nation' : 'Nations', value: '', stacked: true, links: nations.map((nation) => ({ label: nation.name, href: `/nations/${nation.id}` })) };
}

/** A nation chosen on the map or in the search. */
export function nationPanel(nation: { id: string; name: string }, lines: MapDetailsLine[] = []): MapDetails {
	return { kind: 'Nation', title: nation.name, lines, page: { href: `/nations/${nation.id}`, label: 'Open the nation’s page' } };
}

/**
 * A land area chosen on the map, by the anchor the map gives it (land-area-<code>), or a nation's office (/nations/<id>). A land area that one nation alone holds opens as that nation, naming the area, as on the Map page.
 */
export function landAreaPanel(anchor: string, rows: LandAreaRow[] | undefined, names?: ReadonlyMap<string, string>): MapDetails | undefined {
	if (anchor.startsWith('/nations/')) {
		const id = anchor.slice('/nations/'.length);
		const name = names?.get(id) ?? rows?.flatMap((row) => row.nations).find((nation) => nation.id === id)?.name;
		return name ? nationPanel({ id, name }) : undefined;
	}
	const row = rows?.find((entry) => entry.anchor === anchor);
	if (!row) return undefined;
	if (row.nations.length === 1) return nationPanel(row.nations[0], [{ label: row.kindLabel, value: row.name }]);
	return { kind: row.kindLabel, title: row.name, lines: [nationLinksLine(row.nations)] };
}

/** Where the 1909 map is kept (research/historic-maps/oia-1909/). */
export const map1909Link = 'https://catalog.archives.gov/id/655555952';

/** A reservation on the 1909 map, as the approved mockup shows it (1909 reservations mockup 2): what the map printed, the nation there today, how a shared line was drawn, its review, and the map itself. The Map page and the Reservations Over Time page both show it. */
export function reservation1909Panel(feature: Extract<TileMapFeature, { kind: 'reservation1909' }>, nameOf: (id: string) => string | undefined): MapDetails {
	const opened = feature.status === 'Opened';
	const lines: MapDetailsLine[] = [{ label: 'As printed', value: opened ? 'Opened' : 'Indian reservation' }];
	if (!feature.label) lines.push({ label: 'Name', value: 'The name printed here cannot be read; this is the name of the 1990 Census area under it' });
	const nations = feature.nations.map((id) => ({ label: nameOf(id) ?? id, href: `/nations/${id}` }));
	lines.push(nations.length > 0 ? { label: nations.length === 1 ? 'Nation today' : 'Nations today', value: '', links: nations } : { label: 'Nation today', value: 'None Identified' });
	// Trevor's choice (2026-11-28): a reservation whose land is the same today takes its surveyed line; the rest are traced from the 1909 map.
	lines.push(
		feature.surveyed
			? { label: 'Line', value: 'Surveyed, from the 2020 Census reservation area; its outer line is the same as in 1909' }
			: { label: 'Line', value: `Traced from the 1909 map, so approximate${feature.boundary ? `. ${feature.boundary}` : ''}` }
	);
	if (!feature.surveyed && feature.placed && feature.neighbors.length > 0) {
		const named = feature.neighbors.length <= 2 ? feature.neighbors.join(' and ') : '';
		lines.push({ label: named ? `Line with ${named}` : 'Lines with its neighbors', value: `Printed touching${named ? '' : ` ${feature.neighbors.join(', ')}`}; placed from the 2020 Census ${named ? 'line' : 'lines'}, not traced` });
	}
	if (feature.panel) lines.push({ label: 'Drawn in', value: `The map’s panel “${feature.panel}”` });
	if (feature.note) lines.push({ label: 'Note', value: feature.note });
	lines.push({ label: 'Review', value: feature.review || 'Unverified' });
	lines.push({ label: 'Source', value: 'Office of Indian Affairs, Map showing Indian reservations within the limits of the United States (1909), National Archives.', after: { label: 'See the original map', href: map1909Link } });
	return { kind: opened ? 'Opened, 1909 map' : 'Reservation, 1909 map', title: feature.name, lines, table: true };
}

const territoryWords: Record<string, string> = { state: 'State', territory: 'Territory', 'unorganized-territory': 'Unorganized territory', district: 'District of Columbia', other: 'Claimed or shared, not U.S.' };
/** A date in the Newberry Library's file (18380523) as words. */
const dayWords = (day: number) => readableDate(`${String(day).slice(0, 4)}-${String(day).slice(4, 6)}-${String(day).slice(6, 8)}`);

/** A state or territory of a past year, chosen on the map: when it took that shape and the change that made it, as on the Map page. */
export function borderPanel(feature: Extract<TileMapFeature, { kind: 'border' }>, year: number | undefined): MapDetails {
	return {
		kind: `${territoryWords[feature.territory] ?? 'Territory'}${year !== undefined ? `, ${year}` : ''}`,
		title: feature.name,
		lines: [
			{ label: `From ${dayWords(feature.from)}`, value: feature.change + (feature.citation ? ` ${feature.citation}` : '') },
			{ label: 'Until', value: feature.to >= 99990000 ? 'Today' : dayWords(feature.to) },
			{ label: 'Source', value: 'Newberry Library, Atlas of Historical County Boundaries' }
		],
		table: true
	};
}

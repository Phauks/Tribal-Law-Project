/**
 * The three map history pages under Nations (Trevor approved the mockups on Dec. 3, 2026; design/map-history-pages/): Land Cessions (/nations/land-cessions), Indian Claims Commission Homelands (/nations/homelands) and Reservations Over Time (/nations/reservations-over-time). Each draws one of the Map page's history layers on the shared map, with a table of what it draws under it.
 *
 * The cessions are Royce's (src/lib/server/land-cessions.ts). The homelands are the areas of the U.S. Geological Survey's 1978 map, with the nations today matched in geography/claims-commission-areas.json (scripts/maps/claims_commission_areas.py), Unverified. The reservations are the Office of Indian Affairs' 1909 map and the Census Bureau's land areas for each year it drew them (geography/map-tiles.json).
 */
import areaFile from '../../../geography/claims-commission-areas.json';
import tileManifest from '../../../geography/map-tiles.json';
import { copyPagePath, copyPath } from '../public-copies.ts';
import { nationNamesAndKinds, publicCopies, sources } from './content.ts';
import { landCessions, royceVolume } from './land-cessions.ts';
import { SourceUses, type SourceEntry } from './source-uses.ts';

type Bounds = [number, number, number, number];
type NationLink = { id: string; name: string };

/** One cession as the Land Cessions page's table and search need it; its maps and the rest of its details come from /nations/map/land-cessions.json when a reader opens it. */
export interface CessionRow {
	royce: string;
	dates: string[];
	schedule: string;
	treaties: { key: string; name: string }[];
	/** The states the shape lies in, by their postal codes. */
	states: string[];
	nations: NationLink[];
	otherNations: string[];
	bounds: Bounds;
}

/** The Land Cessions page: every cession, and the References (Royce's volume, the Forest Service's tracing and each treaty). */
export function landCessionsPage(): { cessions: CessionRow[]; sources: SourceEntry[]; volume: { path: string; title: string } } {
	const cessions = landCessions().map((cession) => ({
		royce: cession.royce,
		dates: cession.dates,
		schedule: cession.schedule,
		treaties: cession.treaties,
		states: cession.states,
		nations: cession.nations,
		otherNations: cession.otherNations,
		bounds: cession.bounds
	}));
	const uses = new SourceUses();
	uses.part('Map');
	uses.add('royce-1899-indian-land-cessions-in-the-united-states', { section: 'Map', text: 'Each cession, its dates and the nations its schedule names' });
	uses.add('forest-service-indian-land-cessions', { section: 'Map', text: 'The shapes, traced from Royce’s maps, and the nations today' });
	uses.part('Cessions');
	const records = sources();
	for (const cession of cessions) {
		for (const treaty of cession.treaties) if (records.has(treaty.key)) uses.add(treaty.key, { section: 'Cessions', text: `Royce cession ${cession.royce}` });
	}
	return { cessions, sources: uses.list, volume: { path: royceVolume.path, title: royceVolume.title } };
}

/** One area on the 1978 map. */
export interface HomelandArea {
	area: number;
	/** The people or peoples the map names, as it names them. */
	named: string;
	nations: NationLink[];
	/** A short line where a list of nations would mislead, such as "Indians of California". */
	note?: string;
	/** The Indian Claims Commission's decisions that name any of the area's nations. */
	decisions: number;
	bounds?: Bounds;
}

interface AreaEntry {
	area: number;
	named: string;
	nations: string[];
	note?: string;
	bounds?: number[];
}

/** The Indian Claims Commission's decisions, by each nation they name. */
function claimsCommissionDecisions(): Map<string, Set<string>> {
	const byNation = new Map<string, Set<string>>();
	for (const record of sources().values()) {
		if (record.citation.authority !== 'Indian Claims Commission' || (record.citation as { type?: string }).type !== 'legal_case') continue;
		for (const nation of record.tribes ?? []) {
			const keys = byNation.get(nation) ?? new Set<string>();
			keys.add(record.key);
			byNation.set(nation, keys);
		}
	}
	return byNation;
}

/** The Homelands page: the 176 areas with the nations today and the number of the Commission's decisions that name them, and the References. */
export function homelandsPage(): { areas: HomelandArea[]; sources: SourceEntry[] } {
	const names = nationNamesAndKinds();
	const decisions = claimsCommissionDecisions();
	const areas = (areaFile.areas as AreaEntry[]).map((entry) => {
		// A nation whose page is withheld is left out, as everywhere on the site.
		const nations = entry.nations.filter((id) => names.has(id)).map((id) => ({ id, name: names.get(id)?.name ?? id }));
		const found = new Set(nations.flatMap((nation) => [...(decisions.get(nation.id) ?? [])]));
		return { area: entry.area, named: entry.named, nations, ...(entry.note ? { note: entry.note } : {}), decisions: found.size, ...(entry.bounds ? { bounds: entry.bounds as Bounds } : {}) };
	});
	const uses = new SourceUses();
	uses.part('Map');
	uses.add('indian-land-areas-judicially-established-1978', { section: 'Map', text: 'Each area, its number and the peoples it names' });
	uses.add('census-tiger-2025-aiannh', { section: 'Map', text: 'Nations’ land today' });
	return { areas, sources: uses.list };
}

/** One map on the Reservations Over Time page. */
export interface ReservationMap {
	year: number;
	title: string;
	/** The site's page for the map, where it has one. */
	href?: string;
	madeBy: string;
	shows: string;
	/** The original and the site's copies. */
	copies: { label: string; href: string; external?: boolean }[];
}

/** The National Archives' copy of the 1909 map, and the site's own. */
const map1909 = { record: 'office-of-indian-affairs-reservations-map-1909', link: 'https://catalog.archives.gov/id/655555952', copy: 'historic-maps/oia-1909/national-archives-655555952.jpg' };

/** The Census Bureau's national file for each year, as tools/build-historic-maps.mjs fetched it (its censusYears). */
function censusFileLink(year: number): string {
	const tiger = 'https://www2.census.gov/geo/tiger';
	if (year === 1990) return `${tiger}/PREVGENZ/aianhh/ir/ir99_d90_shp.zip`;
	if (year === 2000) return `${tiger}/TIGER2010/AIANNH/2000/tl_2010_us_aiannh00.zip`;
	if (year === 2007) return `${tiger}/TIGER2007FE/fe_2007_us_aiannh.zip`;
	if (year === 2008 || year === 2009) return `${tiger}/TIGER${year}/tl_${year}_us_aiannh.zip`;
	if (year === 2010) return `${tiger}/TIGER2010/AIANNH/2010/tl_2010_us_aiannh10.zip`;
	return `${tiger}/TIGER${year}/AIANNH/tl_${year}_us_aiannh.zip`;
}

/** The Reservations Over Time page: the years with a map, the maps, and the References. */
export function reservationsOverTimePage(): { censusYears: number[]; maps: ReservationMap[]; sources: SourceEntry[] } {
	const served = new Map(publicCopies().map((copy) => [copy.key, copy]));
	const scan = served.get(map1909.copy);
	const censusYears = tileManifest.landAreasByYear.years;
	const maps: ReservationMap[] = [
		{
			year: 1909,
			title: 'Map showing Indian reservations within the limits of the United States',
			href: scan ? copyPagePath(scan) : map1909.link,
			madeBy: 'Office of Indian Affairs',
			shows: 'Reservations, and reservations “opened” to settlers, as printed; traced by this project',
			copies: [{ label: 'Original', href: map1909.link }, ...(scan ? [{ label: '.jpg', href: copyPath(scan) }] : [])]
		},
		...censusYears.map((year) => {
			// The site serves its own copy where the bucket's is cleared to share; otherwise the Census Bureau's file.
			const link = censusFileLink(year);
			const file = served.get(`historic-maps/census-land-areas/${link.slice(link.lastIndexOf('/') + 1)}`);
			return {
				year,
				title: `American Indian, Alaska Native and Native Hawaiian areas, ${year}`,
				madeBy: 'Census Bureau',
				shows: year === 1990 ? 'Reservations, trust lands and statistical areas (Hawaiian home lands left out)' : 'Reservations, trust lands and statistical areas',
				copies: [{ label: '.zip', href: file ? copyPath(file) : link, ...(file ? {} : { external: true }) }]
			};
		})
	];
	const uses = new SourceUses();
	uses.part('Maps');
	uses.add(map1909.record, { section: 'Maps', text: 'The 1909 map' });
	uses.add('census-tiger-aiannh-1990-2026', { section: 'Maps', text: `The Census Bureau’s land areas, ${censusYears[0]} to ${censusYears[censusYears.length - 1]}` });
	uses.add('newberry-atlas-historical-states-and-territories', { section: 'Maps', text: 'The states and territories of each year' });
	return { censusYears, maps, sources: uses.list };
}

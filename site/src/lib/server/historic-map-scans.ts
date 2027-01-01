/**
 * The Library of Congress's scans of historic maps of Indian lands that the site keeps (geography/historic-map-scans-served.json, the served maps from geography/historic-map-scans.json, written by tools/collect-historic-maps.mjs; Trevor, 2026-11-26: "lets get A, and B"). They open in the image viewer; none is georeferenced, so none is drawn over the map.
 *
 * A scan the review list holds back (allotment maps, which name individual people) or whose Library rights line does not clear it is kept in the bucket but left out of the served list.
 */
import scanFile from '../../../geography/historic-map-scans-served.json';
import { copyPagePath, copyPath } from '../public-copies.ts';

interface ScanImage {
	image: string;
	thumbnail: string;
}

interface ScanEntry {
	record: string;
	item: string;
	title: string;
	year: number | null;
	images: ScanImage[];
}

export interface HistoricMapScan {
	/** The map's source record. */
	record: string;
	title: string;
	year: number | null;
	/** The Library of Congress's page for the map. */
	link: string;
	/** The site's copy of each image, a JPEG the image viewer shows, with its thumbnail and the image's own page on the site (copyPagePath). */
	images: { image: string; thumbnail: string; page: string }[];
}

let cache: HistoricMapScan[] | undefined;

/** The scans the site serves, earliest first. */
export function historicMapScans(): HistoricMapScan[] {
	cache ??= (scanFile.maps as ScanEntry[])
		.filter((map) => map.images.length)
		.map((map) => ({ record: map.record, title: map.title, year: map.year, link: map.item, images: map.images.map((image) => ({ image: copyPath({ key: image.image }), thumbnail: copyPath({ key: image.thumbnail }), page: copyPagePath({ key: image.image }) })) }))
		.sort((a, b) => (a.year ?? 9999) - (b.year ?? 9999) || a.title.localeCompare(b.title));
	return cache;
}

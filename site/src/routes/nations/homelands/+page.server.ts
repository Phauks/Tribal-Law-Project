import { homelandsPage } from '#lib/server/map-history.ts';
import type { PageServerLoad } from './$types';

// The Indian Claims Commission Homelands page (/nations/homelands): the areas of the 1978 map on the shared map, with the nations today and the Commission's decisions, and every area in a table (src/lib/server/map-history.ts; Trevor approved the mockups, Dec. 3, 2026). No pages are beneath it, so it has no side column.
export const load: PageServerLoad = () => homelandsPage();

/**
 * A collection browsed with filters in the side column and a grouped table,
 * such as the executive orders (src/lib/collection-browser.ts; Trevor, Nov.
 * 27, 2026, design/federal-navigation/mockups/C2-*.png), or any collection
 * the Statistics page counts (Dec. 18, 2026, design/collection-pages). The
 * collection is worked out when the site is built
 * (src/lib/server/browse-collections.ts); the Worker applies the reader's
 * choices from the address (src/lib/server/browse-page.ts).
 */
import { browsePage } from '#lib/server/browse-page.ts';
import type { PageServerLoad } from './$types';

export const prerender = false;

export const load: PageServerLoad = ({ params, url }) => browsePage('state-law', params.collection, url);

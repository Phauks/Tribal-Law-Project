import { withoutRestricted } from '#lib/cited-by-tribal-courts.ts';
import type { CasePage } from '#lib/server/case-pages.ts';
import { workerEnvironment } from '#lib/server/environment.ts';
import { builtPageData } from '#lib/server/page-data.ts';
import { siteRestrictions } from '#lib/server/site-restrictions.ts';
import type { PageServerLoad } from './$types';

// Drawn by the Worker when a reader opens it, from the page's data as built
// (src/lib/server/page-data.ts, src/routes/page-data).
export const prerender = false;

export const load: PageServerLoad = async ({ params, url }) => {
	const page = await builtPageData<CasePage>('cases', params.id, url);
	if (!page.citedByTribalCourts) return page;
	// The case itself is always shown; a nation may have asked the site not to show its own courts' opinions (decision record 0056).
	const environment = workerEnvironment();
	const citedByTribalCourts = withoutRestricted(page.citedByTribalCourts, await siteRestrictions(environment.database, environment.ASSETS, url.origin));
	return { ...page, citedByTribalCourts };
};

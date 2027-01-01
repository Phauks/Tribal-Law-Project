import { redirect } from '@sveltejs/kit';
import type { BiographyMoved, BiographyPage } from '#lib/server/biographies.ts';
import { builtPageData } from '#lib/server/page-data.ts';
import type { PageServerLoad } from './$types';

// Drawn by the Worker when a reader opens it, from the page's data as built
// (src/lib/server/page-data.ts, src/routes/page-data).
export const prerender = false;

export const load: PageServerLoad = async ({ params, url }) => {
	const data = await builtPageData<BiographyPage | BiographyMoved>('biographies', params.person, url);
	if ('movedTo' in data) redirect(308, data.movedTo);
	return data;
};

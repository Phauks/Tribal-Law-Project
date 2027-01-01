import { redirect } from '@sveltejs/kit';
import { courtPage, courts, movedCourts } from '#lib/server/courts.ts';
import type { EntryGenerator, PageServerLoad } from './$types';

// Built with the site from the opinions and case records that name each court (src/lib/server/courts.ts).
export const prerender = true;

export const entries: EntryGenerator = () => [...courts().map((court) => court.key), ...movedCourts().keys()].map((court) => ({ court }));

export const load: PageServerLoad = ({ params }) => {
	const moved = movedCourts().get(params.court);
	if (moved) redirect(308, `/courts/${moved}`);
	return courtPage(params.court);
};

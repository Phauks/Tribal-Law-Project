import { error } from '@sveltejs/kit';
import { stateCodePage, stateCodeSlugs } from '#lib/server/state-codes.ts';
import type { EntryGenerator, PageServerLoad } from './$types';

// A state's code: its Indian law sections under their titles and chapters, built with the site (src/lib/server/state-codes.ts).
export const entries: EntryGenerator = () => stateCodeSlugs().map((code) => ({ code }));

export const load: PageServerLoad = ({ params }) => {
	const page = stateCodePage(params.code);
	if (!page) error(404, 'No state code by that name.');
	return { ...page, navigationSection: 'state-law' };
};

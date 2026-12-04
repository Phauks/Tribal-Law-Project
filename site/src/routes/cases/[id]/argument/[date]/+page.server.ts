/**
 * The argument player for one day a case was argued (src/lib/server/case-arguments.ts;
 * the design Trevor approved on Nov. 28, 2026, design/argument-audio/transcript-player/round-3-approved/).
 *
 * The day's players data comes with the case's built data; the timed
 * transcript is read from the bucket when a reader opens the page
 * (src/lib/server/argument-transcript.ts), and only the file the built data
 * names, byte for byte, so the page is drawn whole for a reader without
 * scripts too.
 */
import { readArgumentTranscript } from '#lib/server/argument-transcript.ts';
import type { PageServerLoad } from './$types';

export const prerender = false;

export const load: PageServerLoad = async ({ params, url, setHeaders }) => {
	const { page, day, transcript } = await readArgumentTranscript(params.id, params.date, url);
	setHeaders({ 'cache-control': 'public, max-age=3600' });
	return {
		key: page.key,
		name: page.name,
		court: page.court,
		day,
		others: (page.arguments ?? []).filter((argument) => argument.date !== day.date).map((argument) => ({ date: argument.date, when: argument.when, path: argument.path })),
		sections: transcript.sections,
		turns: transcript.turns
	};
};

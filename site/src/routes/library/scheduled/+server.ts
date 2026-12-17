import { error, json } from '@sveltejs/kit';
import { workerEnvironment } from '#lib/server/environment.ts';
import { reportHere } from '#lib/server/report-here.ts';
import { isScheduledRun } from '#lib/server/scheduled-run.ts';
import { applyAllLibraryChanges, sourceLibraryOf } from '#lib/server/source-library.ts';
import type { RequestHandler } from './$types';

// The hourly source library run (wrangler.jsonc, "triggers": minute 29). The
// Worker's scheduled handler (tools/add-scheduled-run.mjs) passes the run here
// with a token only that copy of the Worker holds; every other request is
// refused as if the address did not exist. It applies the change files the
// last library build left in the bucket for each section of the library
// (src/lib/server/source-library.ts).
export const prerender = false;

export const POST: RequestHandler = async ({ request }) => {
	if (!isScheduledRun(request)) error(404, 'Not found.');
	const environment = workerEnvironment();
	const library = sourceLibraryOf(environment);
	if (library.length === 0 || !environment.sourceDocuments) error(503, 'The source library is not connected.');
	// Up to eight minutes a run across all sections: a scheduled run may last fifteen.
	const sections = await applyAllLibraryChanges(library, environment.sourceDocuments, 8 * 60 * 1000);
	for (const section of sections) {
		if (section.problem && section.summary === undefined && !section.problem.startsWith('No time was left')) {
			reportHere(new Error(`Loading the library section ${section.section} failed: ${section.problem}`), {
				code: 'source-library-load',
				place: 'the hourly source library run'
			});
		}
	}
	return json({ sections }, { headers: { 'cache-control': 'no-store' } });
};

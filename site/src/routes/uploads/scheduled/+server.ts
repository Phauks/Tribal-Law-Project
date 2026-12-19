import { error, json } from '@sveltejs/kit';
import { workerEnvironment } from '#lib/server/environment.ts';
import { isScheduledRun } from '#lib/server/scheduled-run.ts';
import { advanceCheckedUploads, settlePulledFiles } from '#lib/server/uploads.ts';
import type { RequestHandler } from './$types';

// The hourly round of the upload queue (docs/uploads.md). Files whose virus check is in move on, and Intake files the intake script has already filed or declined are settled, as when Uploads, Intake or Your uploads is opened. Until Dec. 18, 2026 that happened only when someone opened one of those pages, so 17 files filed on Dec. 15 still read "waiting for review" three days later. The Worker's scheduled handler (tools/add-scheduled-run.mjs) passes the run here with a token only that copy of the Worker holds; every other request is refused as if the address did not exist.
export const prerender = false;

export const POST: RequestHandler = async ({ request }) => {
	if (!isScheduledRun(request)) error(404, 'Not found.');
	const { database, sourceDocuments } = workerEnvironment();
	if (!database || !sourceDocuments) error(503, 'The database is not connected.');
	let moved = 0;
	// Each round moves up to 50 checked files on, as the Intake page does.
	for (let round = 0; round < 4; round++) {
		const count = await advanceCheckedUploads(database, sourceDocuments);
		moved += count;
		if (count === 0) break;
	}
	const settled = await settlePulledFiles(database, sourceDocuments);
	return json({ moved, settled }, { headers: { 'cache-control': 'no-store' } });
};

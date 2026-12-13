/**
 * The whole activity log with its seals, as JSON Lines (one entry per line),
 * for the lead author to keep a copy outside Cloudflare. A later check can
 * compare that copy with the database (src/lib/server/activity-seals.ts).
 * It is sent while it is read, a page of entries at a time (src/lib/server/activity-log.ts).
 */
import { sealNewEntries } from '#lib/server/activity-seals.ts';
import { activityLogLines } from '#lib/server/activity-log.ts';
import { requirePermission, storage } from '#lib/server/workspace.ts';
import { attachment, madeName } from '#lib/downloads.ts';
import type { RequestHandler } from './$types';

export const GET: RequestHandler = async (event) => {
	requirePermission(event, 'manage-people');
	const { database } = storage(event);
	await sealNewEntries(database);
	return new Response(activityLogLines(database), {
		headers: {
			'content-type': 'application/x-ndjson; charset=utf-8',
			'content-disposition': attachment(madeName('activity-log.jsonl')),
			'cache-control': 'no-store'
		}
	});
};

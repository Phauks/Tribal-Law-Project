/**
 * An argument day and its timed transcript, read once for the argument player
 * (src/routes/cases/[id]/argument/[date]/+page.server.ts) and for the
 * transcript files it offers (…/[date]/[file]/+server.ts). Only the file the
 * case's built data names is read, and only when its bytes and SHA-256 match.
 */
import { error } from '@sveltejs/kit';
import type { CasePage } from '#lib/server/case-pages.ts';
import type { ArgumentDay, TimedTranscript } from '#lib/case-arguments.ts';
import { builtPageData } from '#lib/server/page-data.ts';
import { workerEnvironment } from '#lib/server/environment.ts';
import { hexDigest } from '#lib/server/public-copy-serving.ts';

export interface ArgumentTranscriptRead {
	page: CasePage;
	day: ArgumentDay;
	transcript: TimedTranscript;
}

export async function readArgumentTranscript(id: string, date: string, url: URL): Promise<ArgumentTranscriptRead> {
	const page = await builtPageData<CasePage>('cases', id, url);
	const day = page.arguments?.find((argument) => argument.date === date);
	if (!day) error(404, 'This site has no recording of the case argued on that day.');
	const bucket = workerEnvironment().sourceDocuments;
	if (!bucket) error(503, 'The transcript cannot be read right now.');
	const stored = await bucket.get(day.timed.key);
	const bytes = stored ? await stored.arrayBuffer() : undefined;
	if (!bytes || bytes.byteLength !== day.timed.bytes || (await hexDigest(bytes)) !== day.timed.sha256) error(503, 'The transcript cannot be read right now.');
	const transcript = JSON.parse(new TextDecoder().decode(bytes)) as TimedTranscript;
	return { page, day, transcript };
}

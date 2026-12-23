/**
 * An argument recording the player does not play (src/lib/server/case-arguments.ts, otherRecordings): only a
 * file the case's built data names, from the bucket, with byte ranges so a browser can seek in it. The
 * recordings are the courts' and the National Archives' own, which no one may restrict.
 */
import { error } from '@sveltejs/kit';
import type { CasePage } from '#lib/server/case-pages.ts';
import { builtPageData } from '#lib/server/page-data.ts';
import { workerEnvironment } from '#lib/server/environment.ts';
import { servePublicCopy } from '#lib/server/public-copy-serving.ts';
import type { RequestHandler } from './$types';

export const prerender = false;

export const GET: RequestHandler = async ({ params, request, url }) => {
	const page = await builtPageData<CasePage>('cases', params.id, url);
	const recording = page.recordings?.find((candidate) => candidate.file === params.file);
	if (!recording) error(404, 'This site keeps no recording at this address.');
	const extension = recording.file.split('.').at(-1);
	const copy = {
		key: recording.key,
		mediaType: recording.mediaType,
		sha256: recording.sha256,
		bytes: recording.bytes,
		links: [recording.link],
		name: `${page.name} argued ${recording.date}.${extension}`.replace(/[^A-Za-z0-9 ._-]/g, '')
	};
	const bucket = workerEnvironment().sourceDocuments;
	if (!bucket) return new Response(null, { status: 302, headers: { Location: recording.link, 'Cache-Control': 'no-store' } });
	return servePublicCopy(request, copy, bucket);
};

/**
 * Every United States document this site holds, as one ZIP file, streamed from the private bucket
 * (src/lib/server/document-zips.ts). Trevor asked for it on Nov. 23, 2026.
 */
import { error } from '@sveltejs/kit';
import { citationDate } from '#lib/page-downloads.ts';
import { documentsReadme, documentsZip, keyOfCopyPath } from '#lib/server/document-zips.ts';
import { servedCopies } from '#lib/server/copy-list.ts';
import { workerEnvironment } from '#lib/server/environment.ts';
import type { DocumentSetList } from '#lib/offline-documents.ts';
import { attachment, madeName } from '#lib/downloads.ts';
import type { RequestHandler } from './$types';

export const prerender = false;

export const GET: RequestHandler = async ({ url }) => {
	const environment = workerEnvironment();
	const response = await environment.ASSETS?.fetch(new URL('/copies/offline/federal.json', url).toString());
	if (!environment.sourceDocuments || !response?.ok) error(503, 'The documents cannot be gathered right now.');
	const list = (await response.json()) as DocumentSetList;
	const now = new Date();
	const served = new Set((await servedCopies(list.files.map(([path]) => keyOfCopyPath(path)))).keys());
	const readme = documentsReadme(list.title, url.origin, citationDate(now));
	return new Response(documentsZip(list, environment.sourceDocuments, served, readme), {
		headers: {
			'content-type': 'application/zip',
			// Named for the day it was put together (src/lib/download-names.ts).
			'content-disposition': attachment(madeName('united-states-documents.zip', now)),
			'cache-control': 'no-store'
		}
	});
};

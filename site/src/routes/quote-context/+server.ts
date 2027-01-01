/**
 * A quotation in its paragraph, with the paragraph before and after, for the
 * "Show the paragraph" button under each quotation in an essay
 * (src/lib/essays/quote-context-view.ts). Only documents readers can open
 * at /copies/ are read (src/lib/server/quote-context.ts), so the answer is
 * the same for everyone and is kept in the Worker's cache for a day, or five
 * minutes, as at /copies/, when a nation could restrict a document it read.
 *
 * GET /quote-context?source=<record key>&quote=<the quoted words>
 */
import { error, json } from '@sveltejs/kit';
import { version as siteBuild } from '$app/env';
import { workerEnvironment } from '#lib/server/environment.ts';
import { sourceLibraryOf } from '#lib/server/source-library.ts';
import { openCopies } from '#lib/server/open-copies.ts';
import { findQuotation, isSourceKey, longestQuotation } from '#lib/server/quote-context.ts';
import type { RequestHandler } from './$types';

export const prerender = false;

const day = 24 * 60 * 60;
const fiveMinutes = 5 * 60;

export const GET: RequestHandler = async ({ url }) => {
	const source = url.searchParams.get('source') ?? '';
	const quote = (url.searchParams.get('quote') ?? '').normalize('NFC').trim();
	if (!isSourceKey(source)) error(400, 'Name the source by its key.');
	if (!quote || quote.length > longestQuotation) error(400, 'Send the quoted words.');
	const environment = workerEnvironment();
	const library = sourceLibraryOf(environment);
	if (library.length === 0) error(503, 'The source library is not connected.');

	const cache = (globalThis as { caches?: { default?: Cache } }).caches?.default;
	const cacheKey = `https://quote-context.invalid/${encodeURIComponent(siteBuild)}/${encodeURIComponent(source)}?${new URLSearchParams({ quote })}`;
	const cached = cache ? await cache.match(cacheKey).catch(() => /* expected: the cache is optional; a miss looks the quotation up */ undefined) : undefined;
	if (cached) return cached;

	const { found, documents, restrictable } = await findQuotation(library, source, quote, {
		publicOnly: true,
		openOf: (listed) => openCopies(environment.database, listed)
	});
	// When the words are not found, the copy looked in is still named, for the reader to read it whole.
	const answer = found ?? { document: documents[0] ?? null, context: null };
	const response = json(answer, { headers: { 'Cache-Control': `public, max-age=${restrictable ? fiveMinutes : day}` } });
	if (cache) await cache.put(cacheKey, response.clone()).catch(() => /* expected: the cache is optional; the quotation is looked up again next time */ undefined);
	return response;
};

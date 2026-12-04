/**
 * Our copy of an argument's transcript as Word, OpenDocument or Markdown
 * (src/lib/argument-document.ts), offered in the masthead's Download menu on
 * the argument player. Made from the same stored, checked file the player
 * reads (src/lib/server/argument-transcript.ts).
 */
import { error } from '@sveltejs/kit';
import { siteName } from '#lib';
import { transcriptDocument, transcriptFileName, transcriptFormats, transcriptSavedName } from '#lib/argument-document.ts';
import { pageOpenDocument, pageWord } from '#lib/office-documents.ts';
import { pageMarkdown } from '#lib/page-markdown.ts';
import { contentDisposition } from '#lib/readable-file-names.ts';
import { readArgumentTranscript } from '#lib/server/argument-transcript.ts';
import type { RequestHandler } from './$types';

export const prerender = false;

export const GET: RequestHandler = async ({ params, url }) => {
	const format = transcriptFormats.find((candidate) => params.file === transcriptFileName(params.id, params.date, candidate.extension));
	if (!format) error(404, 'This site keeps no file at this address.');
	const { page, day, transcript } = await readArgumentTranscript(params.id, params.date, url);
	const document = transcriptDocument({ name: page.name, day, transcript, address: `${url.origin}${day.path}`, siteName, made: new Date() });
	const body = format.extension === 'docx' ? pageWord(document) : format.extension === 'odt' ? pageOpenDocument(document) : pageMarkdown(document);
	return new Response(body as BodyInit, {
		headers: {
			'content-type': format.mediaType,
			'content-disposition': contentDisposition(transcriptSavedName(page.name, day.date, format.extension)),
			'cache-control': 'public, max-age=3600'
		}
	});
};

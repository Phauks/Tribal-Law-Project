/**
 * Which documents of the source library a reader can open whole at /copies/
 * now. The library's own `served` mark is set when the library is built, so
 * it cannot know what a nation has since chosen for its laws and opinions
 * (src/lib/server/nation-restrictions.ts), or that a copy was taken off the
 * list (src/lib/server/copy-list.ts). Anything that shows a document's words
 * to readers asks here first.
 */
import type { D1Database } from '@cloudflare/workers-types/index.ts';
import { servedCopies } from './copy-list.ts';
import { copyLevels } from './nation-restrictions.ts';

/** A library document's keys: its own, and those of other copies of the same file. */
export interface LibraryDocumentKeys {
	key: string;
	/** A JSON list, or null. */
	other_keys: string | null;
}

export interface OpenCopies {
	/** Whether readers can open this document: the site serves it, and no nation it belongs to has chosen Cite only or Hide. */
	isOpen(document: LibraryDocumentKeys): boolean;
	/** Whether a nation could restrict this document later, so an answer made from it is kept only a short time. */
	isRestrictable(document: LibraryDocumentKeys): boolean;
}

function keysOf(document: LibraryDocumentKeys): string[] {
	return [document.key, ...(document.other_keys ? (JSON.parse(document.other_keys) as string[]) : [])];
}

export async function openCopies(database: D1Database | undefined, documents: readonly LibraryDocumentKeys[]): Promise<OpenCopies> {
	const copies = await servedCopies(new Set(documents.flatMap(keysOf)));
	const levels = await copyLevels(database, [...copies.values()]);
	return {
		isOpen: (document) => copies.has(document.key) && keysOf(document).every((key) => !levels.has(key)),
		isRestrictable: (document) => keysOf(document).some((key) => copies.get(key)?.restrict !== undefined)
	};
}

import { readFileSync } from 'node:fs';
import path from 'node:path';
import { DatabaseSync } from 'node:sqlite';
import type { D1Database } from '@cloudflare/workers-types/index.ts';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import type { SourceLibrary } from '#lib/server/source-library.ts';
import { testDatabase } from './database.ts';

// The copies the site serves, as copy-list.ts reads them: a nation's law, which its choices apply to.
const copies = vi.hoisted(() => new Map<string, unknown>());
vi.mock('#lib/server/copy-list.ts', () => ({
	servedCopies: async (keys: Iterable<string>) => new Map([...keys].flatMap((key) => (copies.has(key) ? [[key, copies.get(key)]] : [])))
}));

const { openCopies } = await import('#lib/server/open-copies.ts');
const { checkQuotation, findQuotation, sourcesWithPublicText } = await import('#lib/server/quote-context.ts');

const lawKey = 'tribal-law/example-nation/code.html';
const quotation = 'the peacemaker shall hear every person';

function library(): SourceLibrary {
	const database = new DatabaseSync(':memory:');
	database.exec(readFileSync(path.resolve(import.meta.dirname, 'fixtures/source-library/first-build.sql'), 'utf8'));
	database.exec(`
		INSERT INTO documents (document_id, key, sha256, format, served, characters, text_status, title) VALUES (900, '${lawKey}', 'x', 'html', 1, 100, 'full', 'Example Code');
		INSERT INTO pages (passage_id, document_id, sequence, method, text) VALUES (9000, 900, 1, 'html', 'In each matter ${quotation} in turn.');
		INSERT INTO citing_records (record, document_id) VALUES ('example-code', 900);
	`);
	const prepare = (sql: string, values: (string | number | null)[] = []) => ({
		bind: (...bound: (string | number | null)[]) => prepare(sql, bound),
		all: async () => ({ results: database.prepare(sql).all(...values) })
	});
	return [{ name: 'cases', label: 'Cases', database: { prepare } as unknown as D1Database }] as SourceLibrary;
}

async function restrict(database: D1Database, level: 'cite' | 'hide') {
	await database
		.prepare(`INSERT INTO people (identifier, email, display_name, role, status, added_at) VALUES ('p', 'p@example.org', 'P', 'contributor', 'active', '2026-12-01T00:00:00Z')`)
		.run();
	const { saveSettings } = await import('#lib/server/nation-restrictions.ts');
	const { readSettings } = await import('#lib/nation-restrictions.ts');
	await saveSettings(database, 'example-nation', readSettings({ kinds: { laws: level } }), [], null, { identifier: 'p', displayName: 'P', email: 'p@example.org', role: 'contributor', nationIdentifier: null });
}

describe('quotations from a nation’s law', () => {
	let database: D1Database;
	beforeEach(() => {
		database = testDatabase();
		copies.clear();
		copies.set(lawKey, { key: lawKey, restrict: { kind: 'laws', nations: ['example-nation'] } });
	});
	const openOf = (listed: Parameters<typeof openCopies>[1]) => openCopies(database, listed);

	it('shows the paragraph while the nation lets the site show the law, and says it may change', async () => {
		const answer = await findQuotation(library(), 'example-code', quotation, { publicOnly: true, openOf });
		expect(answer.found?.document.path).toContain(lawKey);
		expect(answer.restrictable).toBe(true);
		expect(await sourcesWithPublicText(library(), ['example-code'], openOf)).toEqual(['example-code']);
	});

	it.each(['cite', 'hide'] as const)('shows nothing of it once the nation chooses %s', async (level) => {
		await restrict(database, level);
		const answer = await findQuotation(library(), 'example-code', quotation, { publicOnly: true, openOf });
		expect(answer).toMatchObject({ found: null, documents: [] });
		expect(await sourcesWithPublicText(library(), ['example-code'], openOf)).toEqual([]);
		const check = await checkQuotation(library(), { text: quotation, source: 'example-code', pinpoint: null, line: 1 }, openOf);
		expect(check).toMatchObject({ result: 'exact', readersCanOpen: false });
	});

	it('shows nothing of a copy that has been taken off the site', async () => {
		copies.clear();
		expect((await findQuotation(library(), 'example-code', quotation, { publicOnly: true, openOf })).found).toBeNull();
	});
});

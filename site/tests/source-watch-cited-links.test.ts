/**
 * The cited-links watcher (site/watch/watchers/cited-links.ts) run whole
 * against a test database: what it asks for, what a changed or dead link
 * becomes, and a link that cannot be read.
 */
import type { R2Bucket } from '@cloudflare/workers-types/index.ts';
import { afterEach, describe, expect, it, vi } from 'vitest';
import type { SourceRecord } from '../src/lib/server/content.ts';
import { knownSource } from '../src/lib/server/watch/known-build.ts';
import { emptyKnownIdentifiers, lookupFor, shortHash, type KnownSource } from '../src/lib/server/watch/known.ts';
import type { Desks } from '../src/lib/server/watch/polite-fetch.ts';
import { runWatcher, type RunSteps } from '../src/lib/server/watch/run.ts';
import { candidatesWithStatus, readCursor } from '../src/lib/server/watch/store.ts';
import { sha256Hex } from '../src/lib/hex-digest.ts';
import citedLinks from '../watch/watchers/cited-links.ts';
import { testDatabase } from './database.ts';

const openDesks: Desks = { ticket: async () => ({ go: true, waitMilliseconds: 0, modelMayRead: true }), report: async () => undefined };

function bucket(): R2Bucket {
	const texts = new Map<string, unknown>();
	return {
		head: async (key: string) => (texts.has(key) ? { key } : null),
		get: async (key: string) => (texts.has(key) ? { text: async () => String(texts.get(key)) } : null),
		put: async (key: string, value: unknown) => void texts.set(key, value)
	} as unknown as R2Bucket;
}

const page = (words: string) => new Response(`<main><p>${words}</p></main>`, { headers: { 'content-type': 'text/html' } });
const record = (key: string, link: string, more: Partial<KnownSource> = {}): KnownSource => ({ key, kind: 'web-page', title: `The page called ${key}`, link, ...more });

/** One database and bucket, run again and again with whatever each address answers. */
function watchOf(sources: KnownSource[], answers: Record<string, () => Response>, desks = openDesks) {
	const database = testDatabase();
	const kept = bucket();
	const asked: string[] = [];
	let runs = 0;
	const run = (steps?: RunSteps) =>
		runWatcher(
			citedLinks,
			`cited-links-${(runs += 1)}`,
			{
				database,
				bucket: kept,
				desks,
				known: async () => lookupFor({ ...emptyKnownIdentifiers, sources }),
				modelAvailable: true,
				fetcher: async (address) => {
					asked.push(String(address));
					const answer = answers[String(address)];
					if (!answer) throw new TypeError('fetch failed');
					return answer();
				},
				now: () => new Date(Date.UTC(2026, 11, 24, runs))
			},
			steps
		);
	return { database, asked, run };
}

afterEach(() => vi.restoreAllMocks());

describe('a cited link that changed or died', () => {
	it('goes to a person, though the link is the record’s own', async () => {
		const answers = { 'https://nation.example.org/code': () => page('One.') };
		const { database, run } = watchOf([record('code-page', 'https://nation.example.org/code')], answers);
		expect(await run()).toMatchObject({ outcome: 'finished', found: 0 });
		answers['https://nation.example.org/code'] = () => page('Two.');
		expect(await run()).toMatchObject({ found: 1, toReview: 1, closedByRules: 0 });
		answers['https://nation.example.org/code'] = () => new Response('', { status: 404 });
		expect(await run()).toMatchObject({ found: 1, toReview: 1, closedByRules: 0 });
		const [gone, changed] = await candidatesWithStatus(database, ['to-review']);
		expect(changed).toMatchObject({ kind: 'changed-file', matchKind: 'new-version', matchRecord: 'code-page', proposed: 'new-version', facts: { matchTitle: 'The page called code-page' } });
		expect(gone).toMatchObject({ kind: 'link-gone', matchKind: 'none', matchRecord: 'code-page', proposed: 'note' });
	});

	it('is closed when the file it now gives is one we hold', async () => {
		const file = new TextEncoder().encode('%PDF the amended code');
		const sources = [record('amended', 'https://other.example.org/amended.pdf', { checksum: shortHash(await sha256Hex(file)) }), record('code', 'https://nation.example.org/code.pdf', { checksum: shortHash('a'.repeat(64)) })];
		const answers = { 'https://other.example.org/amended.pdf': () => new Response(file), 'https://nation.example.org/code.pdf': () => new Response(file) };
		const { run } = watchOf(sources, answers);
		await run();
		expect(await run()).toMatchObject({ found: 1, closedByRules: 1, toReview: 0 });
	});
});

describe('the address asked for', () => {
	it('is the one the record cites, not the reduced one links are compared by', async () => {
		const source = knownSource({ key: 'code-page', kind: 'web-page', citation: { title: 'Code' }, original_link: 'http://www.nation.example.org/code/' } as SourceRecord);
		const { asked, run } = watchOf([source], { 'http://www.nation.example.org/code/': () => page('One.') });
		await run();
		expect(asked).toEqual(['http://www.nation.example.org/code/']);
	});
});

describe('a link that cannot be read', () => {
	// More than 8,640 links make two or more a run (60 days of runs every ten minutes).
	const many = (answering: string[]) => [...answering.map((link, place) => record(`a-${place}`, link)), ...Array.from({ length: 17_300 }, (_, place) => record(`b-${place}`, `https://rest.example.org/${place}`))];

	it('is passed over, so the rotation goes on and what else was found is kept', async () => {
		const answers: Record<string, () => Response> = { 'https://a.example.org/': () => page('One.'), 'https://b.example.org/': () => new Response('', { status: 403 }), 'https://c.example.org/': () => page('One.') };
		const { asked, run, database } = watchOf(many(Object.keys(answers)), answers);
		expect(await run()).toMatchObject({ outcome: 'finished' });
		expect(asked).toEqual(['https://a.example.org/', 'https://b.example.org/', 'https://c.example.org/']);
		expect(await readCursor(database, 'cited-links')).toBe('3');
		// The next three do not answer at all.
		expect(await run()).toMatchObject({ outcome: 'finished' });
		expect(await readCursor(database, 'cited-links')).toBe('6');
	});

	it('is passed over when its host says to wait', async () => {
		const desks: Desks = { ...openDesks, ticket: async (host) => (host === 'b.example.org' ? { go: false, retryAt: 0, reason: 'b.example.org asked us to wait' } : { go: true, waitMilliseconds: 0, modelMayRead: true }) };
		const { run, database } = watchOf(many(['https://a.example.org/', 'https://b.example.org/', 'https://c.example.org/']), { 'https://a.example.org/': () => page('One.'), 'https://c.example.org/': () => page('One.') }, desks);
		expect(await run()).toMatchObject({ outcome: 'finished' });
		expect(await readCursor(database, 'cited-links')).toBe('3');
	});

	it('is passed over when its file is too large to hold', async () => {
		const large = () => new Response(new Uint8Array(21 * 1024 * 1024));
		const { run, database } = watchOf([record('large', 'https://nation.example.org/large.pdf', { checksum: 'a'.repeat(20) })], { 'https://nation.example.org/large.pdf': large });
		expect(await run()).toMatchObject({ outcome: 'finished', found: 0 });
		expect(await readCursor(database, 'cited-links')).toBe('0');
	});

	it('is not taken for a change when it answers again', async () => {
		const answers = { 'https://nation.example.org/code': () => new Response('', { status: 403 }) };
		const { run } = watchOf([record('code-page', 'https://nation.example.org/code')], answers);
		await run();
		answers['https://nation.example.org/code'] = () => page('One.');
		expect(await run()).toMatchObject({ found: 0 });
		answers['https://nation.example.org/code'] = () => page('Two.');
		expect(await run()).toMatchObject({ found: 1, toReview: 1 });
	});
});

describe('a check', () => {
	it('stops asking before its step runs out of time, and goes on from there next run', async () => {
		let clock = Date.UTC(2026, 11, 24);
		vi.spyOn(Date, 'now').mockImplementation(() => (clock += 4 * 60_000));
		const sources = Array.from({ length: 20_000 }, (_, place) => record(`link-${String(place).padStart(5, '0')}`, `https://nation.example.org/${place}`));
		const { run, database } = watchOf(sources, {});
		expect(await run()).toMatchObject({ outcome: 'finished' });
		expect(await readCursor(database, 'cited-links')).toBe('1');
	});

	it('finds a change again when the run failed before storing it', async () => {
		const answers = { 'https://nation.example.org/code': () => page('One.') };
		const { run, database } = watchOf([record('code-page', 'https://nation.example.org/code')], answers);
		await run();
		answers['https://nation.example.org/code'] = () => page('Two.');
		expect(await run({ do: (name, work) => (name === 'items-0' ? Promise.reject(new Error('The database is busy.')) : work()) })).toMatchObject({ outcome: 'failed' });
		expect(await run()).toMatchObject({ outcome: 'finished', toReview: 1 });
		expect(await candidatesWithStatus(database, ['to-review'])).toHaveLength(1);
	});
});

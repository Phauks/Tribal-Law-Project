/**
 * The source watch's runs as Cloudflare Workflows runs them
 * (docs/source-watch.md, "How a run works"): the step object, a run that
 * fails after its check, and runs that died without writing their problem.
 */
import { serialize } from 'node:v8';
import type { R2Bucket } from '@cloudflare/workers-types/index.ts';
import { describe, expect, it } from 'vitest';
import { noteDeadRuns, runIdentifier, type RunInstances } from '../src/lib/server/watch/dead-runs.ts';
import { emptyKnownIdentifiers, lookupFor } from '../src/lib/server/watch/known.ts';
import { ComeBackLater, NotAllowed, type Desks } from '../src/lib/server/watch/polite-fetch.ts';
import { watchState, type WatchProgress } from '../src/lib/server/watch/progress.ts';
import { runWatcher, type RunSteps } from '../src/lib/server/watch/run.ts';
import { finishRun, latestRuns, readCursor, startRun } from '../src/lib/server/watch/store.ts';
import { defineWatcher } from '../src/lib/server/watch/watcher.ts';
import { workflowSteps } from '../src/lib/server/watch/workflow-steps.ts';
import { testDatabase } from './database.ts';

/** A step as Workflows gives it: a remote object, whose every property is a remote method, so `do` has no `bind` of its own. */
function remoteStep(): unknown {
	const method = (name: string) =>
		new Proxy(() => undefined, {
			get: (_target, property) => () => {
				throw new TypeError(`The RPC receiver does not implement the method "${String(property)}".`);
			},
			apply: (_target, _this, [, , work]: [string, unknown, () => Promise<unknown>]) => {
				if (name !== 'do') throw new TypeError(`The RPC receiver does not implement the method "${name}".`);
				return work();
			}
		});
	return new Proxy({}, { get: (_target, property) => method(String(property)) });
}

const watcher = defineWatcher({
	identifier: 'test-watcher',
	title: 'Test',
	tier: 1,
	feeds: ['federal-register-notices'],
	driver: 'api',
	schedule: '23 14 * * *',
	hosts: ['example.gov'],
	hosting: 'serve',
	documentation: ['https://example.gov/'],
	check: async () => ({ cursor: 'moved', items: [{ sourceIdentifier: 'one', kind: 'notice', title: 'A notice' }] })
});
const desks: Desks = { ticket: async () => ({ go: true, waitMilliseconds: 0, modelMayRead: true }), report: async () => undefined };
const dependencies = (database: ReturnType<typeof testDatabase>) => ({ database, bucket: {} as R2Bucket, desks, known: async () => lookupFor(emptyKnownIdentifiers), modelAvailable: false });

describe('steps backed by Workflows', () => {
	it('runs a whole watcher on a remote step object', async () => {
		const database = testDatabase();
		const report = await runWatcher(watcher, 'test-watcher-1', dependencies(database), workflowSteps(remoteStep()));
		expect(report).toMatchObject({ outcome: 'finished', newItems: 1 });
		expect(await readCursor(database, 'test-watcher')).toBe('moved');
	});

	it('carries a host that says wait, or no, out of the step instead of retrying it', async () => {
		const steps = workflowSteps(remoteStep());
		await expect(steps.do('check', async () => Promise.reject(new ComeBackLater('example.gov', 5, 'busy')))).rejects.toBeInstanceOf(ComeBackLater);
		await expect(steps.do('check', async () => Promise.reject(new NotAllowed('barred')))).rejects.toBeInstanceOf(NotAllowed);
	});
});

describe('a large answer', () => {
	it('stays under the 1 MiB Workflows keeps for a step', async () => {
		const items = Array.from({ length: 1000 }, (_, place) => ({ sourceIdentifier: `2026-${place}`, kind: 'notice', title: `Agency Information Collection Activities ${place}`, summary: `§ ${place} ${'The agency’s summary, in its own words. '.repeat(30)}` }));
		const large = { ...watcher, check: async () => ({ cursor: 'moved', items }) };
		let largest = 0;
		const steps: RunSteps = {
			do: async (_name, work) => {
				const value = await work();
				largest = Math.max(largest, serialize(value).length);
				return value;
			}
		};
		expect(await runWatcher(large, 'test-watcher-1', dependencies(testDatabase()), steps)).toMatchObject({ outcome: 'finished', newItems: 1000 });
		expect(largest).toBeLessThan(2 ** 20);
	});
});

describe('a run that fails', () => {
	it('writes its problem when storing an item fails, and leaves the cursor', async () => {
		const database = testDatabase();
		const steps: RunSteps = { do: (name, work) => (name === 'items-0' ? Promise.reject(new Error('The database is busy.')) : work()) };
		const report = await runWatcher(watcher, 'test-watcher-1', dependencies(database), steps);
		expect(report).toMatchObject({ outcome: 'failed', problem: 'The database is busy.' });
		expect((await latestRuns(database))[0]).toMatchObject({ outcome: 'failed', problem: 'The database is busy.' });
		expect(await readCursor(database, 'test-watcher')).toBeNull();
	});
});

describe('runs that died', () => {
	const due = new Date('2026-12-24T14:23:00Z');
	const fiveMinutesLater = new Date('2026-12-24T14:28:00Z');
	const instancesWith = (known: Record<string, { status: string; error?: { message: string } }>): RunInstances => ({
		get: async (identifier) => {
			if (!known[identifier]) throw new Error('instance.not_found');
			return { status: async () => known[identifier] };
		}
	});
	const name = runIdentifier('test-watcher', due);

	it('names a run by its watcher and minute', () => {
		expect(name).toBe('test-watcher-202612241423');
	});

	it('writes a failed run for one that stopped before its first step, so the watcher shows as failed', async () => {
		const database = testDatabase();
		const instances = instancesWith({ [name]: { status: 'errored', error: { message: 'no method "bind"' } } });
		expect(await noteDeadRuns(database, instances, watcher, new Date('2026-12-24T14:27:00Z'))).toEqual([]);
		expect(await noteDeadRuns(database, instances, watcher, fiveMinutesLater)).toEqual(['The run stopped before its first step: no method "bind"']);
		const [run] = await latestRuns(database);
		expect(run).toMatchObject({ watcher: 'test-watcher', startedAt: due.toISOString(), outcome: 'failed' });
		const progress = { lastTick: fiveMinutesLater.toISOString(), watchers: { 'test-watcher': { enabled: true, lastOutcome: run.outcome } }, models: {} } as unknown as WatchProgress;
		expect(watchState(progress, fiveMinutesLater).state).toBe('problem');
		expect(await noteDeadRuns(database, instances, watcher, fiveMinutesLater)).toEqual([]);
	});

	it('says when a run is still waiting to start', async () => {
		const database = testDatabase();
		expect(await noteDeadRuns(database, instancesWith({ [name]: { status: 'queued' } }), watcher, fiveMinutesLater)).toEqual(['The run has not started after 5 minutes (queued).']);
		expect(await latestRuns(database)).toEqual([]);
	});

	it('is quiet about a run that was never made or that wrote its row', async () => {
		const database = testDatabase();
		expect(await noteDeadRuns(database, instancesWith({}), watcher, fiveMinutesLater)).toEqual([]);
		await startRun(database, name, 'test-watcher', due);
		await finishRun(database, name, 'finished', { found: 0, newItems: 0, closedByRules: 0, toReview: 0 }, null, due);
		expect(await noteDeadRuns(database, instancesWith({ [name]: { status: 'complete' } }), watcher, fiveMinutesLater)).toEqual([]);
	});

	it('ends the row of a run that stopped part way, but not of one still going', async () => {
		const database = testDatabase();
		await startRun(database, name, 'test-watcher', due);
		const later = new Date('2026-12-24T14:40:00Z');
		expect(await noteDeadRuns(database, instancesWith({ [name]: { status: 'running' } }), watcher, later)).toEqual([]);
		expect(await noteDeadRuns(database, instancesWith({ [name]: { status: 'errored', error: { message: 'Worker exceeded memory limit.' } } }), watcher, later)).toEqual(['The run stopped part way: Worker exceeded memory limit.']);
		expect((await latestRuns(database))[0]).toMatchObject({ outcome: 'failed', problem: 'The run stopped part way: Worker exceeded memory limit.' });
	});
});

/**
 * Runs that died (docs/source-watch.md, "How a run works"). A run that fails
 * at a step writes its own problem (./run.ts). One that never reached its
 * first step, or whose Worker was stopped, cannot, so the watch Worker's
 * minute asks Workflows about it here and writes the problem for it. The
 * watcher then shows as failed on the progress page and on Service checks.
 */
import type { D1Database } from '@cloudflare/workers-types/index.ts';
import { messageOf } from '../../problems.ts';
import { isDue } from './schedule.ts';
import { finishRun, runsStillMarkedRunning, startRun } from './store.ts';
import type { WatcherDefinition } from './watcher.ts';

/** The part of the Workflows binding this reads. */
export interface RunInstances {
	get(identifier: string): Promise<{ status(): Promise<{ status: string; error?: { message: string } }> }>;
}

/** By now a run has written its row: its first step is tried three times in about two minutes. */
const minutesToStart = 5;
const nothingFound = { found: 0, newItems: 0, closedByRules: 0, toReview: 0 };

/** The name of the run a watcher starts in the minute of `date`. */
export function runIdentifier(watcher: string, date: Date): string {
	return `${watcher}-${date.toISOString().slice(0, 16).replace(/[-:T]/g, '')}`;
}

async function statusOf(instances: RunInstances, identifier: string): Promise<{ status: string; error?: { message: string } } | null> {
	try {
		return await (await instances.get(identifier)).status();
	} catch (problem) {
		// expected: no instance of that name, since the watcher was still running when it was due.
		if (/not[ ._]?found/i.test(messageOf(problem))) return null;
		throw problem;
	}
}

const hasEnded = (status: string) => ['errored', 'terminated', 'complete'].includes(status);

/** Writes the problem of each run of a watcher that died without writing it, and answers the problems. */
export async function noteDeadRuns(database: D1Database, instances: RunInstances, watcher: Pick<WatcherDefinition, 'identifier' | 'schedule'>, now: Date): Promise<string[]> {
	const problems: string[] = [];
	const due = new Date(now.getTime() - minutesToStart * 60_000);
	if (isDue(watcher.schedule, due)) {
		const identifier = runIdentifier(watcher.identifier, due);
		const written = await database.prepare('SELECT 1 AS found FROM watch_runs WHERE identifier = ?').bind(identifier).first<{ found: number }>();
		const instance = written ? null : await statusOf(instances, identifier);
		if (instance) {
			const problem = hasEnded(instance.status) ? `The run stopped before its first step${instance.error ? `: ${instance.error.message}` : '.'}` : `The run has not started after ${minutesToStart} minutes (${instance.status}).`;
			if (hasEnded(instance.status)) {
				await startRun(database, identifier, watcher.identifier, due);
				await finishRun(database, identifier, 'failed', nothingFound, problem, now);
			}
			problems.push(problem);
		}
	}
	for (const identifier of await runsStillMarkedRunning(database, watcher.identifier, new Date(due.getTime() - 86_400_000), due)) {
		const instance = await statusOf(instances, identifier);
		if (!instance || !hasEnded(instance.status)) continue;
		const problem = `The run stopped part way${instance.error ? `: ${instance.error.message}` : '.'}`;
		await finishRun(database, identifier, 'failed', nothingFound, problem, now);
		problems.push(problem);
	}
	return problems;
}

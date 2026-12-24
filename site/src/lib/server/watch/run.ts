/**
 * One run of one watcher (docs/source-watch.md, "How a run works"). The watch
 * Worker runs this as a Cloudflare Workflows instance, so each step (ask the
 * source; fetch, store and scan files; apply the rules; write the candidates)
 * is durable and retried on its own. Tests run it with steps that simply call
 * through.
 *
 * The cursor and the page memory are saved only after every item is written, so
 * a run that fails part way asks again from the same place next time; finding an
 * item twice does nothing.
 */
import { gunzipSync, gzipSync } from 'node:zlib';
import type { D1Database, R2Bucket } from '@cloudflare/workers-types/index.ts';
import { readSettings, restrictsAnything } from '../../nation-restrictions.ts';
import { isMissingTable, messageOf } from '../../problems.ts';
import { report } from '../report.ts';
import { storeCapture } from './capture.ts';
import { bucketPageTexts } from './drivers/page.ts';
import { matchKnown, nationsNamedIn, type KnownLookup, type MatchInput } from './known.ts';
import { bodyOf, ComeBackLater, NotAllowed, politeFetch, type Desks } from './polite-fetch.ts';
import { applyRules } from './rules.ts';
import { addCandidate, candidateExists, finishRun, heldPageMemory, pageMemory, readCursor, startRun, writeCursor, type PageState, type RunCounts } from './store.ts';
import type { CheckContext, FoundItem, WatcherDefinition } from './watcher.ts';

/** The part of a Workflows step a run uses. */
export interface RunSteps {
	do<Value>(name: string, work: () => Promise<Value>): Promise<Value>;
}

/** Steps that just call through, for tests and for running outside Workflows. */
const directSteps: RunSteps = { do: (_name, work) => work() };

export interface RunDependencies {
	database: D1Database;
	bucket: R2Bucket;
	desks: Desks;
	/** The known-identifiers index with its lookups (./known.ts), which the caller makes once and keeps. */
	known(): Promise<KnownLookup>;
	/** Whether a model will look at the middle band (./triage.ts). */
	modelAvailable: boolean;
	fetcher?: typeof fetch;
	now?: () => Date;
}

export interface RunReport extends RunCounts {
	outcome: 'finished' | 'come-back-later' | 'failed';
	problem: string | null;
	more: boolean;
}

const itemsPerStep = 10;

/** What a check found, as its step hands it on. */
interface Checked {
	items: FoundItem[];
	cursor: string | null;
	more: boolean;
	pages: [string, PageState][];
	notes: string[];
}

/** Nations whose newest choice restricts how the site shows their laws, opinions or agreements (decision record 0056). */
export async function restrictedNations(database: D1Database): Promise<Set<string>> {
	try {
		const { results } = await database
			.prepare(
				`SELECT nation_identifier, settings FROM nation_restriction_changes AS change
				 WHERE made_at = (SELECT MAX(made_at) FROM nation_restriction_changes WHERE nation_identifier = change.nation_identifier)`
			)
			.all<{ nation_identifier: string; settings: string }>();
		return new Set(results.filter((row) => restrictsAnything(readSettings(JSON.parse(row.settings)))).map((row) => row.nation_identifier));
	} catch (problem) {
		// Without the table (a fresh database), no nation restricts anything yet. Any other
		// failure is reported; whether it should hold every item instead is Trevor's to decide.
		if (!isMissingTable(problem)) report(problem, { code: 'radar.restrictions', source: 'radar', place: 'workflow:WatchRun', database });
		return new Set();
	}
}

/** A changed regulation section's title, part and section, from the facts the eCFR watcher gives (watch/watchers/ecfr.ts). */
export function regulationOf(item: FoundItem): MatchInput['regulation'] {
	if (!item.kind.startsWith('regulation-section')) return null;
	const { title, part, section } = item.facts ?? {};
	if ((typeof title !== 'number' && typeof title !== 'string') || typeof section !== 'string') return null;
	return { title, part: typeof part === 'string' && part ? part : section.split('.')[0], section };
}

export async function runWatcher(watcher: WatcherDefinition, runIdentifier: string, dependencies: RunDependencies, steps: RunSteps = directSteps): Promise<RunReport> {
	const now = () => dependencies.now?.() ?? new Date();
	const { database } = dependencies;
	const counts: RunCounts = { found: 0, newItems: 0, closedByRules: 0, toReview: 0 };
	await steps.do('start', async () => {
		await startRun(database, runIdentifier, watcher.identifier, now());
		return true;
	});
	try {
		return await findAndStore(watcher, runIdentifier, dependencies, steps, counts);
	} catch (problem) {
		const outcome = problem instanceof ComeBackLater ? 'come-back-later' : 'failed';
		await steps.do('finish', async () => {
			await finishRun(database, runIdentifier, outcome, counts, messageOf(problem), now());
			return true;
		});
		return { ...counts, outcome, problem: messageOf(problem), more: false };
	}
}

/** The run after its row is written: asks the source, stores what it answers, and moves the cursor. */
async function findAndStore(watcher: WatcherDefinition, runIdentifier: string, dependencies: RunDependencies, steps: RunSteps, counts: RunCounts): Promise<RunReport> {
	const now = () => dependencies.now?.() ?? new Date();
	const { database, bucket } = dependencies;
	const fetchPolitely = (address: string, options = {}) => politeFetch(dependencies.desks, address, options, dependencies.fetcher);

	// Packed, since Workflows keeps at most 1 MiB for a step and a thousand notices with their summaries are more.
	const packed = await steps.do('check', async () => {
		const notes: string[] = [];
		const { pages, held } = heldPageMemory(pageMemory(database, watcher.identifier));
		const context: CheckContext = {
			cursor: await readCursor(database, watcher.identifier),
			now: now(),
			fetch: fetchPolitely,
			known: async () => (await dependencies.known()).index,
			keep: (sourceIdentifier, file) => storeCapture(bucket, database, watcher.identifier, sourceIdentifier, file, now()),
			pages,
			pageTexts: bucketPageTexts(bucket),
			note: (line) => notes.push(line)
		};
		const result = await watcher.check(context);
		const found: Checked = { items: result.items, cursor: result.cursor, more: result.more ?? false, pages: held(), notes };
		return new Uint8Array(gzipSync(JSON.stringify(found)));
	});
	const checked = JSON.parse(gunzipSync(packed).toString('utf8')) as Checked;

	counts.found = checked.items.length;
	const restricted = await steps.do('restrictions', async () => [...(await restrictedNations(database))]);
	const restrictedSet = new Set(restricted);

	for (let start = 0; start < checked.items.length; start += itemsPerStep) {
		const batch = checked.items.slice(start, start + itemsPerStep);
		const result = await steps.do(`items-${start}`, async () => {
			const batchCounts = { newItems: 0, closedByRules: 0, toReview: 0, later: null as string | null };
			const lookup = await dependencies.known();
			for (const item of batch) {
				if (await candidateExists(database, watcher.identifier, item.sourceIdentifier)) continue;
				let capture = item.capture ?? null;
				let noModelText = item.noModelText ?? false;
				const federalRegisterNumber = typeof item.facts?.documentNumber === 'string' ? item.facts.documentNumber : null;
				const regulation = regulationOf(item);
				const record = typeof item.facts?.record === 'string' ? item.facts.record : null;
				const nations = nationsNamedIn(lookup, `${item.title} ${item.summary ?? ''}`);
				const decide = () => {
					const match = matchKnown(lookup, { title: item.title, link: item.link ?? item.fileAddress ?? null, federalRegisterNumber, sha256: capture?.sha256 ?? null, regulation, record });
					return { match, ruled: applyRules({ watcher, item: { ...item, noModelText }, match, nations, restrictedNations: restrictedSet, modelAvailable: dependencies.modelAvailable, now: now() }) };
				};
				let { match, ruled } = decide();
				// The file is fetched only for an item the rules did not close, so routine notices cost no download.
				if (!capture && item.fileAddress && ruled.status !== 'closed-by-rules') {
					try {
						const { response, modelMayRead } = await fetchPolitely(item.fileAddress);
						const bytes = response.ok ? await bodyOf(response) : null;
						if (bytes) {
							capture = await storeCapture(bucket, database, watcher.identifier, item.sourceIdentifier, { bytes, mediaType: response.headers.get('content-type') ?? 'application/octet-stream', address: item.fileAddress, entityTag: response.headers.get('etag'), lastModified: response.headers.get('last-modified') }, now());
							noModelText ||= !modelMayRead;
							({ match, ruled } = decide());
						} else {
							await response.body?.cancel();
						}
					} catch (problem) {
						// The host asked us to wait: leave this item and the rest for the next run, before the cursor moves.
						if (problem instanceof ComeBackLater) {
							batchCounts.later = messageOf(problem);
							break;
						}
						if (!(problem instanceof NotAllowed)) throw problem;
					}
				}
				const added = await addCandidate(
					database,
					{
						watcher: watcher.identifier,
						sourceIdentifier: item.sourceIdentifier,
						kind: item.kind,
						title: item.title.slice(0, 1000),
						publishedOn: item.date ?? null,
						link: item.link ?? null,
						feeds: ruled.feeds,
						nations,
						// The matched record's title, for the review page, which cannot read the records.
						facts: { ...(item.facts ?? {}), ...(match.record && lookup.titles.get(match.record) ? { matchTitle: lookup.titles.get(match.record) } : {}) },
						summary: item.summary?.slice(0, 8000) ?? null,
						captureKey: capture?.key ?? null,
						captureSha256: capture?.sha256 ?? null,
						previousCaptureKey: item.change?.previousKey ?? null,
						difference: item.change?.difference ?? null,
						matchKind: match.kind,
						matchRecord: match.record,
						proposed: ruled.proposed,
						relevance: ruled.relevance,
						triage: [ruled.step],
						sensitivity: ruled.sensitivity,
						noModelText,
						hosting: watcher.hosting,
						tier: watcher.tier,
						status: ruled.status
					},
					now()
				);
				if (!added) continue;
				batchCounts.newItems += 1;
				if (ruled.status === 'closed-by-rules') batchCounts.closedByRules += 1;
				if (ruled.status === 'to-review') batchCounts.toReview += 1;
			}
			return batchCounts;
		});
		counts.newItems += result.newItems;
		counts.closedByRules += result.closedByRules;
		counts.toReview += result.toReview;
		if (result.later) {
			await steps.do('finish', async () => {
				await finishRun(database, runIdentifier, 'come-back-later', counts, result.later, now());
				return true;
			});
			return { ...counts, outcome: 'come-back-later', problem: result.later, more: false };
		}
	}

	await steps.do('finish', async () => {
		for (const [address, state] of checked.pages) await pageMemory(database, watcher.identifier).write(address, state);
		await writeCursor(database, watcher.identifier, checked.cursor, now());
		await finishRun(database, runIdentifier, 'finished', counts, null, now());
		for (const line of checked.notes) console.log(`${watcher.identifier}: ${line}`);
		return true;
	});
	return { ...counts, outcome: 'finished', problem: null, more: checked.more };
}

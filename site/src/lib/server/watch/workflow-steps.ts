/**
 * Steps backed by Cloudflare Workflows (docs/source-watch.md, "How a run
 * works"). A host that asks us to wait, or a robots.txt that says no, is not
 * retried by Workflows: it is carried out of the step and thrown again, so
 * the run ends and the next one asks again.
 */
import { ComeBackLater, NotAllowed } from './polite-fetch.ts';
import type { RunSteps } from './run.ts';

type StepResult<Value> = { value: Value } | { later: { host: string; retryAt: number; reason: string } } | { refused: string };

/** The one Workflows step method a run uses. Its own type wants a serializable result; run.ts's steps return plain data, which is. */
interface DurableStep {
	do<Value>(name: string, settings: { retries: { limit: number; delay: '30 seconds'; backoff: 'exponential' }; timeout: '10 minutes' }, work: () => Promise<StepResult<Value>>): Promise<StepResult<Value>>;
}

export function workflowSteps(step: unknown): RunSteps {
	// The step is a remote object, whose every property is a remote method, so `do` is only ever called on it, never bound or passed on.
	const durable = step as DurableStep;
	return {
		async do<Value>(name: string, work: () => Promise<Value>): Promise<Value> {
			const result = await durable.do<Value>(name, { retries: { limit: 2, delay: '30 seconds', backoff: 'exponential' }, timeout: '10 minutes' }, async () => {
				try {
					return { value: await work() };
				} catch (problem) {
					if (problem instanceof ComeBackLater) return { later: { host: problem.host, retryAt: problem.retryAt, reason: problem.message } };
					if (problem instanceof NotAllowed) return { refused: problem.message };
					throw problem;
				}
			});
			if ('later' in result) throw new ComeBackLater(result.later.host, result.later.retryAt, result.later.reason);
			if ('refused' in result) throw new NotAllowed(result.refused);
			return result.value;
		}
	};
}

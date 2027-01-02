import { describe, expect, it } from 'vitest';
import { voteSide } from '#lib/vote-side.ts';

describe('voteSide', () => {
	it('reads the majority, concurrences and dissents', () => {
		expect(voteSide('majority')).toBe('majority');
		expect(voteSide('majority', 'majority')).toBe('majority');
		expect(voteSide('majority', 'plurality')).toBe('majority');
		expect(voteSide('majority', 'concurrence')).toBe('concurring');
		expect(voteSide('majority', 'special concurrence')).toBe('concurring');
		expect(voteSide('majority', 'concurrence in the result without opinion')).toBe('concurring');
		expect(voteSide('minority')).toBe('dissent');
		expect(voteSide('minority', 'dissent')).toBe('dissent');
		expect(voteSide('minority', 'coauthored dissent')).toBe('dissent');
	});

	it('shows a Justice who dissented in part as partly dissenting, whichever way the vote is recorded', () => {
		expect(voteSide('majority', 'concurrence in the judgment and dissent in part')).toBe('partly');
		expect(voteSide('minority', 'concurrence in part and dissent in part')).toBe('partly');
		expect(voteSide('minority', 'joining the dissent in part')).toBe('partly');
		expect(voteSide('minority', 'dissent in part')).toBe('partly');
	});

	it('keeps took no part, not recorded and in chambers apart', () => {
		expect(voteSide('none')).toBe('none');
		expect(voteSide('not recorded')).toBe('unknown');
		expect(voteSide(undefined)).toBe('unknown');
		expect(voteSide('in chambers', 'in chambers')).toBe('other');
	});
});

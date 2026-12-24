import { describe, expect, it, vi } from 'vitest';

// The lists of copies format citations through a module the site build makes; these tests don't need it.
vi.mock('virtual:source-citations', () => ({ sourceCitations: {} }));
import type { SourceRecord } from '#lib/server/content.ts';
import { citationOf } from '#lib/server/copy-lists.ts';

describe('the citation on a copy’s page', () => {
	it('gives a state section the year of its code, as the section’s own page does, not the year it was last amended', () => {
		const record = {
			key: 'a-section',
			citation: { type: 'legislation', title: 'Early learning trust fund', issued: { 'date-parts': [[2020]] } },
			state_law: { relevance: 'core', citation: 'Haw. Rev. Stat. § 304A-2356 (2025)' }
		} as unknown as SourceRecord;
		const { citation } = citationOf(record, new Map([['a-section', 'Haw. Rev. Stat. § 304A-2356 (2020).']]), 'Early learning trust fund');
		expect(citation).toBe('Haw. Rev. Stat. § 304A-2356 (2025).');
	});

	it('leaves out a case’s name where it is the page’s title', () => {
		const record = { key: 'a-case', citation: { type: 'legal_case', title: 'Fletcher v. Peck' } } as unknown as SourceRecord;
		expect(citationOf(record, new Map([['a-case', '<i>Fletcher v. Peck</i>, 10 U.S. 87 (1810).']]), 'Fletcher v. Peck')).toEqual({
			citation: '10 U.S. 87 (1810).',
			isCase: true,
			casePage: '/cases/a-case'
		});
	});
});

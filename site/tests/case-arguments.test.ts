import { describe, expect, it, vi } from 'vitest';
import { clock, initials, labelsWithRoom, partAt, turnAt } from '#lib/case-arguments.ts';
import { argumentDays } from '#lib/server/case-arguments.ts';
import { withArgumentLine } from '#lib/server/case-pages.ts';
import { sources } from '#lib/server/content.ts';
import { transcriptDocument, transcriptFileName, transcriptSavedName } from '#lib/argument-document.ts';
import { pageOpenDocument, pageWord } from '#lib/office-documents.ts';
import { pageMarkdown } from '#lib/page-markdown.ts';

vi.mock('virtual:source-citations', () => ({ sourceCitations: {} }));
vi.mock('virtual:essay-library', () => ({ essaysInGit: {} }));
vi.mock('$app/env', () => ({ version: 'test-build' }));
vi.mock('cloudflare:workers', () => ({ env: {}, waitUntil: () => undefined }));

describe('argument player helpers', () => {
	it('writes times as the player shows them', () => {
		expect(clock(9.6)).toBe('0:09');
		expect(clock(47 * 60 + 51)).toBe('47:51');
		expect(clock(3 * 3600 + 12 * 60 + 20)).toBe('3:12:20');
	});

	it('takes the first two initials, as the approved design draws them', () => {
		expect(initials('Matthew D. McGill')).toBe('MM');
		expect(initials('D. John Sauer')).toBe('DS');
		expect(initials('Judd E. Stone, II')).toBe('JS');
		expect(initials('Mr. Littell')).toBe('L');
	});

	it('finds the turn being spoken', () => {
		const turns = [{ t: 0.9 }, { t: 12.8 }, { t: 104 }];
		expect(turnAt(turns, 0)).toBe(-1);
		expect(turnAt(turns, 12.8)).toBe(1);
		expect(turnAt(turns, 500)).toBe(2);
	});

	it('finds the part of a recording that holds a moment', () => {
		const parts = [
			{ offset: 0, duration: 5664 },
			{ offset: 5664, duration: 1242 }
		];
		expect(partAt(parts, 100)).toEqual({ index: 0, within: 100 });
		expect(partAt(parts, 6000)).toEqual({ index: 1, within: 336 });
	});

	it('leaves off a name under the time bar that would print over another', () => {
		// Two advocates with room, then a rebuttal that starts under the second's name.
		expect(labelsWithRoom([{ left: 0, right: 60 }, { left: 200, right: 260 }, { left: 250, right: 300 }])).toEqual([true, true, false]);
		// "Earlier cases that day" gives way to the first advocate.
		expect(labelsWithRoom([{ left: 0, right: 140, yields: true }, { left: 40, right: 90 }, { left: 95, right: 150 }])).toEqual([false, true, false]);
		expect(labelsWithRoom([])).toEqual([]);
	});
});

describe('argument days from the records', () => {
	const withTiming = [...sources().values()].filter((record) => (record as { argument_timing?: unknown[] }).argument_timing?.length);

	it('gives each timed argument its page, recording and bench', () => {
		for (const record of withTiming) {
			const days = argumentDays(record);
			expect(days.length).toBeGreaterThan(0);
			for (const day of days) {
				expect(day.path).toBe(`/cases/${record.key}/argument/${day.date}`);
				expect(day.parts.length).toBeGreaterThan(0);
				expect(day.total).toBeGreaterThan(0);
				// Nine seats, or fewer during a vacancy; the Chief Justice first.
				expect(day.bench.length).toBeGreaterThanOrEqual(7);
				expect(day.bench.length).toBeLessThanOrEqual(9);
				expect(day.bench[0].chief).toBe(true);
				expect(day.span[0]).toBeLessThan(day.span[1]);
			}
		}
	});

	it('links each playable day from Key facts, after the days argued', () => {
		const record = withTiming[0];
		if (!record) return;
		const days = argumentDays(record);
		const facts = withArgumentLine([['Argued', 'December 1, 2015'], ['Decided', 'January 25, 2016']], days);
		expect(facts.map(([label]) => label)).toEqual(['Argued', 'Oral argument', 'Decided']);
		expect(facts[1][1]).toContain(`href="/cases/${record.key}/argument/`);
	});
});

describe('our copy of the transcript', () => {
	const day = { when: 'Apr. 1, 2026', date: '2026-04-01', made: 'official transcript' as const, model: 'Whisper small.en', source: 'Supreme Court', transcripts: [], counsel: [{ name: 'D. John Sauer', for: 'the Petitioners', parties: [], times: [5] }] };
	const transcript = {
		sections: [{ label: 'Argument', counsel: 'D. John Sauer', t: 5, turn: 1 }],
		turns: [
			{ t: 0, speaker: 'Chief Justice Roberts', role: 'justice' as const, text: 'We will hear argument first this morning.' },
			{ t: 5, speaker: 'General Sauer', role: 'counsel' as const, text: 'Mr. Chief Justice, and may it please the Court.' },
			{ t: 0, speaker: 'Justice Thomas', role: 'justice' as const, text: 'Gone.', missing: true }
		]
	};
	const document = transcriptDocument({ name: 'Trump v. Barbara', day, transcript, address: 'https://example.org/a', siteName: 'Tribal Law Project', made: new Date('2026-12-03T00:00:00Z') });

	it('gives each turn its speaker and time, under the counsel’s heading', () => {
		const markdown = pageMarkdown(document);
		expect(markdown).toContain('# *Trump v. Barbara*, oral argument, Apr. 1, 2026');
		expect(markdown).toContain('## Argument of D. John Sauer, for the Petitioners');
		expect(markdown).toContain('**General Sauer** (0:05)');
		expect(markdown).toContain('**Justice Thomas** (not in the recording)');
		expect(markdown).toContain('each turn timed against the Court’s recording by the Tribal Law Project');
		expect(markdown.indexOf('**Chief Justice Roberts**')).toBeLessThan(markdown.indexOf('## Argument of'));
	});

	it('names the file by the case and day', () => {
		expect(transcriptFileName('trump-v-barbara', '2026-04-01', 'docx')).toBe('trump-v-barbara-argument-2026-04-01-transcript.docx');
		expect(transcriptSavedName('Trump v. Barbara', '2026-04-01', 'md')).toBe('Trump v. Barbara argued 2026-04-01 transcript.md');
	});

	it('writes Word and OpenDocument files', () => {
		expect(pageWord(document).length).toBeGreaterThan(1000);
		expect(pageOpenDocument(document).length).toBeGreaterThan(1000);
	});
});

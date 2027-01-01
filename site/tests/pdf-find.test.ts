import { describe, expect, it } from 'vitest';
import { joinedWords, matchesIn } from '#lib/pdf-find.ts';

describe('finding words in a PDF page', () => {
	const page = joinedWords([
		{ text: 'The Eastern', endsLine: false },
		{ text: ' ', endsLine: false },
		{ text: 'Pequot', endsLine: true },
		{ text: 'asked for federal acknowl-', endsLine: true },
		{ text: 'edgment in a well-', endsLine: true },
		{ text: 'Known case', endsLine: true }
	]);

	it('finds a phrase that spans pieces and lines, in any case', () => {
		expect(matchesIn(page, 'eastern pequot')).toEqual([{ first: { piece: 0, offset: 4 }, last: { piece: 2, offset: 5 } }]);
		expect(matchesIn(page, 'PEQUOT  asked')).toHaveLength(1);
	});

	it('reads a word broken at the end of a line whole, and keeps other hyphens', () => {
		expect(matchesIn(page, 'acknowledgment')).toEqual([{ first: { piece: 3, offset: 18 }, last: { piece: 4, offset: 6 } }]);
		expect(matchesIn(page, 'well- known')).toHaveLength(1);
	});

	it('finds nothing for an empty search or a word that is not there', () => {
		expect(matchesIn(page, '  ')).toEqual([]);
		expect(matchesIn(page, 'loading page')).toEqual([]);
	});
});

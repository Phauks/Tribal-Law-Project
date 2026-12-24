import { expect, it } from 'vitest';
import { sentence } from '#lib/sentence.ts';
import { printedAnswer } from '#lib/printed-answers.ts';

it('ends a text with one period, and leaves one that has an end mark alone', () => {
	expect(sentence('Always')).toBe('Always.');
	expect(sentence('Tell the court your side.')).toBe('Tell the court your side.');
	expect(sentence('Is it safe?')).toBe('Is it safe?');
});

it('writes a date on paper in words and leaves an empty one empty', () => {
	expect(printedAnswer('date', '')).toBe('');
	expect(printedAnswer('date', '2026-03-04')).toBe('Mar. 4, 2026');
	expect(printedAnswer('text', 'He said "no" ')).toBe('He said "no"');
});

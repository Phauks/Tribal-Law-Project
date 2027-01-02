import { describe, expect, it } from 'vitest';
import { locate, matchingRun, scanPages, wordKey } from '#lib/text-scan-step.ts';

describe('keeping a text and its scan in step', () => {
	it('compares letters and digits only', () => {
		expect(wordKey('4.241(a) on newly—discovered, Evidence')).toBe('4241aonnewlydiscoveredevidence');
	});

	it('counts a text-from-the-scan copy page by page from the first page', () => {
		// The text's first part is page 1; its rules start at 2.
		expect(scanPages(['2', '3', '4'])).toEqual([2, 3, 4]);
	});

	it('counts printed pages on from where the document starts in the scan', () => {
		// A case printed from page 515, starting on the scan's 12th page.
		expect(scanPages(['516', '517', '518'], 12)).toEqual([13, 14, 15]);
	});

	it('keeps numbered pages in place after a missing mark', () => {
		expect(scanPages(['516', '518'], 12)).toEqual([13, 15]);
	});

	it('counts other page labels by their order', () => {
		expect(scanPages(['A-2', 'A-3'], 5)).toEqual([6, 7]);
	});

	it("finds the paragraph's run of lines on the scan", () => {
		const paragraph = 'In an order dated November 19, 1971, Judge Curran made findings that: the petitioner had appeared and testified in two hearings on this case.';
		const lines = ['Two signed statements of identical form were attached to the petition:', 'In an order dated November 19, 1971, Judge Curran made findings that:  the petitioner', ' ', 'had appeared and testified in two hearings on this case.', 'The Judge who presides over a hearing'];
		expect(matchingRun(paragraph, lines)).toEqual([1, 3]);
	});

	it('leaves out short lines that could be found anywhere', () => {
		expect(matchingRun('The order of the court was affirmed.', ['of the', 'court'])).toEqual([]);
	});

	it('takes the longest run when lines are found apart', () => {
		const paragraph = 'the Secretary of the Interior approved the will of Lucy Feathers in accordance with the regulations';
		const lines = ['the Secretary of the Interior', 'something else entirely here', 'another unrelated line of text', 'a third line not in it', 'approved the will of Lucy Feathers', 'in accordance with the regulations'];
		expect(matchingRun(paragraph, lines)).toEqual([4, 5]);
	});

	it('takes the short pieces of a justified line inside and at the ends of the run', () => {
		const paragraph = 'It is true, as the State asserts, that some of the later Indian tax cases turn, not on the Indian sovereignty doctrine, but on whether or not the State can be said to have imposed a forbidden tax on a federal instrumentality.';
		const lines = ['See also The New York Indians, 5 Wall. 761 (1867).', 'It', ' ', 'is true, as the State asserts, that some of the later', 'Indian tax cases turn, not on the Indian sovereignty doc-', 'trine, but on', 'whether', 'or not the State can be said to', 'have imposed', 'a', 'forbidden tax on a federal', 'instrumen-', 'tality.', 'See, e. g., Leahy v. State Treasurer of Oklahoma,'];
		expect(matchingRun(paragraph, lines)).toEqual([1, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12]);
	});

	it('stops at a footnote whose words the paragraph also has, out of their order', () => {
		const paragraph = 'See, e. g., United States v. Rickert, 188 U. S. 432 (1903). To the extent that the tax exemption rests on federal immunity from state taxation, it may well be inapplicable in a case such as this involving an individual';
		const lines = ['See, e. g., United States v. Rickert, 188 U. S.', '432 (1903).', 'To the extent that the tax exemption rests', 'on federal immunity from state taxation, it may well be', 'inapplicable in a case such as this involving an individual', '4', 'See', 'also', 'Williams', 'v.', 'United States,', '327 U. S. 711 (1946)'];
		expect(matchingRun(paragraph, lines)).toEqual([0, 1, 2, 3, 4]);
	});

	it('goes on past a long piece the scan misread', () => {
		const paragraph = 'on a federal instrumentality. See, e. g., Leahy v. State Treasurer of Oklahoma, 297 U. S. 420 (1936); United States v. Rickert, 188 U. S. 432 (1903). To the extent that the tax exemption rests on federal immunity from state taxation';
		const lines = ['a forbidden tax on a federal', 'instrumen-', 'tality.', 'See.', 'e. g., Leahy v. State Treasurerof Oklahomaa,', '297 U.', 'S.', '420 (1936);', 'United', 'States v. Rickert,', '188 U. S.', '432 (1903).', 'To the extent that the tax exemption rests', 'on federal imnninity from state taxation, it may well be'];
		expect(matchingRun(paragraph, lines)).toEqual([1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13]);
	});

	it('finds most of a misread piece in order, and not a piece that is not there', () => {
		const whole = wordKey('See, e. g., Leahy v. State Treasurer of Oklahoma, 297 U. S. 420');
		expect(locate(whole, wordKey('e. g., Leahy v. State Treasurerof Oklahomaa,'), 3, 40)).toEqual([3, 35]);
		expect(locate(whole, wordKey('Worcester v. Georgia, 31 U. S. 515'), 0, 40)).toBeUndefined();
	});

	it("goes on past a footnote number in the text and a misread word on the scan", () => {
		const paragraph = 'Although we have repeatedly addressed the question of state taxation of reservation Indians,1 the problems posed by a state income tax are apparently of first impression in this Court.2 The Arizona courts have held that such state taxation is permissible. 14 Ariz. App. 452, 484 P. 2d 221 (1971). We noted probable jurisdiction';
		const lines = ['Although we have re-', 'peatedly addressed the question of state taxation of res-', "ervation Indians,' the problems posed", 'by', 'a state income', 'tax', 'are apparently', 'of first impresion', 'in', 'this Court.', '2', 'The Arizona courts have held that such state taxation is', 'perniissible..', '14 Ariz.', 'App.', '452, 484 P.', '2d', '221', '(1971).', 'We noted probable jurisdiction, 40&'];
		expect(matchingRun(paragraph, lines)).toEqual(lines.map((_, index) => index));
	});
});

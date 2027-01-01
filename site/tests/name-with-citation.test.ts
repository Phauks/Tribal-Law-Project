import { describe, expect, it } from 'vitest';
import { copyPageName, nameWithCitation } from '#lib/name-with-citation.ts';
import { withArticle } from '#lib/word-forms.ts';

describe('nameWithCitation', () => {
	it('tells apart records that share a name', () => {
		expect(nameWithCitation('United States v. Washington', '853 F.3d 946 (2017)')).toBe('United States v. Washington, 853 F.3d 946 (2017)');
	});
	it('says a name once when the citation holds it, or the other way around', () => {
		expect(nameWithCitation('§ 12523', 'Cal. Gov’t Code § 12523 (2026)')).toBe('Cal. Gov’t Code § 12523 (2026)');
		expect(nameWithCitation('Executive Order 8473', 'Executive Order 8473')).toBe('Executive Order 8473');
	});
	it('leaves a record with no citation as its name', () => {
		expect(nameWithCitation('Micmac Indians', undefined)).toBe('Micmac Indians');
		expect(nameWithCitation('Micmac Indians', '')).toBe('Micmac Indians');
	});
});

describe('copyPageName', () => {
	it('names the nation whose document it is, once', () => {
		const nations = [{ name: 'Ponca Tribe of Nebraska' }];
		expect(copyPageName({ key: 'tribal-law/a.pdf', title: 'Constitution', citation: 'Constitution.', nations })).toBe('Constitution, Ponca Tribe of Nebraska');
		expect(copyPageName({ key: 'tribal-law/a.pdf', title: 'Constitution of the Ponca Tribe of Nebraska', nations })).toBe('Constitution of the Ponca Tribe of Nebraska');
	});
	it('gives a Federal Register page with no citation its document number', () => {
		expect(copyPageName({ key: 'federal-register/1991/91-11.pdf', title: 'Indian Gaming' })).toBe('Indian Gaming, FR Doc. 91-11');
		expect(copyPageName({ key: 'federal-register/04-21891.pdf', title: 'Indian Gaming', citation: '69 Fed. Reg. 58446 (2004)' })).toBe('Indian Gaming, 69 Fed. Reg. 58446 (2004)');
	});
});

describe('withArticle', () => {
	it('gives a format the article it is said with', () => {
		expect(['PDF', 'ODT', 'HTML', 'EPUB', 'Word', 'Markdown', 'Excel'].map(withArticle)).toEqual(['a PDF', 'an ODT', 'an HTML', 'an EPUB', 'a Word', 'a Markdown', 'an Excel']);
	});
});

import { describe, expect, it } from 'vitest';
import { nameWithCitation } from '#lib/name-with-citation.ts';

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

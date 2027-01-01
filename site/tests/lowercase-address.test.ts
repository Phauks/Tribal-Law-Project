import { describe, expect, it } from 'vitest';
import { lowercaseAddress } from '#lib/lowercase-address.ts';

describe('lowercaseAddress', () => {
	it('gives the address in lower case for one typed with capitals', () => {
		expect(lowercaseAddress('/About')).toBe('/about');
		expect(lowercaseAddress('/glossary/ADR')).toBe('/glossary/adr');
	});
	it('gives nothing for an address already in lower case, a file, a copy or another site', () => {
		for (const path of ['/about', '/', '/Search/Index.json', '/copies/view/govinfo/STATUTE-84', '//Example', '/a%2FB']) expect(lowercaseAddress(path)).toBeUndefined();
	});
});

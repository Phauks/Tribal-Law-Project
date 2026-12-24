import { describe, expect, it } from 'vitest';
import { readableWhere, whereInSource } from '#lib/server/source-uses.ts';

describe('where in a source a fact is', () => {
	it('writes the day a source was read as the site’s dates are', () => {
		expect(whereInSource({ locator: '91 Fed. Reg. 4104', as_of: '2026-01-30' })).toBe('91 Fed. Reg. 4104, as of Jan. 30, 2026');
		expect(whereInSource({ as_of: '2020' })).toBe('as of 2020');
	});

	it('says what a data file holds, not the file’s name', () => {
		expect(readableWhere('tab20_aiannh20_county20_natl.txt rows for GEOID_AIANNH_20 2430')).toBe('rows for Census area number 2430');
		expect(readableWhere('tab20_aiannh20_county20_natl.txt rows for GEOID_AIANNH_20 1750, 2430')).toBe('rows for Census area numbers 1750, 2430');
		expect(readableWhere('usgeo2020.npl, summary level 250, GEOID 2500000US0325, field POP100')).toBe('the list of Native areas, area 2500000US0325, total population');
	});

	it('leaves other places as they are', () => {
		expect(readableWhere('Article IV, Section 1')).toBe('Article IV, Section 1');
	});
});

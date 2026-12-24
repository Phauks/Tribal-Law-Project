import { describe, expect, it } from 'vitest';
import type { SourceRecord } from '#lib/server/content.ts';
import { knownName } from '#lib/server/law-records.ts';

const act = (key: string, title: string, short?: string) => ({ key, kind: 'federal-statute', citation: { title, ...(short ? { 'title-short': short } : {}) } }) as unknown as SourceRecord;

describe('the name a law is known by', () => {
	it('is its own name where a short title has one', () => {
		expect(knownName(act('public-law-83-280', 'An Act To confer jurisdiction', 'Act of Aug. 15, 1953'))).toBe('Public Law 280');
		expect(knownName(act('x', 'An Act For the protection of the people of the Indian Territory', 'Curtis Act'))).toBe('Curtis Act');
	});

	it('is never only a date or a number when the title says more', () => {
		expect(knownName(act('x', 'Jicarilla Apache Tribe Water Rights Settlement Act', 'Act of Oct. 23, 1992'))).toBe('Jicarilla Apache Tribe Water Rights Settlement Act');
		expect(knownName(act('x', 'An Act To authorize loans for Indians', 'Act of May 7, 1948, ch. 266'))).toBeUndefined();
		expect(knownName(act('x', 'Public Law 103-150, Joint Resolution to acknowledge', 'Pub. L. No. 103-150'))).toBeUndefined();
	});

	it('keeps the date for an act whose official title is a paragraph', () => {
		expect(knownName(act('x', `An Act Making appropriations ${'and for other purposes '.repeat(12)}`, 'Act of Mar. 3, 1893'))).toBe('Act of Mar. 3, 1893');
	});
});

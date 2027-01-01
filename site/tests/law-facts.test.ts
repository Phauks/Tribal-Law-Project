import { describe, expect, it } from 'vitest';
import { treatyStatus } from '#lib/server/law-facts.ts';

describe('whether a treaty was ratified', () => {
	it('gives the dates its header prints', () => {
		expect(treatyStatus('Indigo Book citation: Treaty with the Creeks', { proclaimed: '1790-08-13' })).toEqual([{ field: 'proclaimed', label: 'Proclaimed', items: [{ text: 'Aug. 13, 1790' }] }]);
	});

	it('says who does not count it ratified, and nothing when the record does not say', () => {
		expect(treatyStatus("Unratified treaty or related paper, not in Kappler's list of ratified treaties. Header: x")[0].items[0].text).toBe('Not in Kappler’s list of ratified treaties');
		expect(treatyStatus('Agreement, marked not ratified in the database. Listed in')[0].items[0].text).toContain('Not ratified');
		expect(treatyStatus('Agreement. Listed in the Oklahoma State University Tribal Treaties Database')).toEqual([]);
		expect(treatyStatus("Not in Kappler's list of ratified treaties, but the database marks it ratified")).toEqual([]);
		expect(treatyStatus(undefined)).toEqual([]);
	});
});

import { describe, expect, it, vi } from 'vitest';
import { crumbOf, type BrowseCollection } from '#lib/collection-browser.ts';
import { neighborLink, placedList } from '#lib/server/law-places.ts';
import { casesByPage } from '#lib/server/cases-citing-law.ts';
import { treatyPageKey } from '#lib/server/law-facts.ts';
import type { SourceRecord } from '#lib/server/content.ts';

vi.mock('virtual:source-citations', () => ({ sourceCitations: {} }));

const collection = {
	identifier: 'treaties',
	title: 'Treaties and Agreements',
	path: '/laws/treaties',
	itemPath: '/laws',
	facets: [],
	groupings: [],
	defaultGroup: 'none',
	columns: [{ key: 'date', label: 'Date' }],
	pageSize: 250,
	ownLinks: true,
	items: [
		{ key: 'navaho-1868', title: 'Treaty with the Navaho, 1868', date: '1868-06-01', values: {} },
		{ key: 'crow-1868', title: 'Treaty with the Crows, 1868', date: '1868-05-07', values: {} },
		{ key: 'undated', title: 'An undated paper', values: {} },
		{ key: 'cheyenne-1868', title: 'Treaty with the Northern Cheyenne, 1868', date: '1868-05-10', values: {} },
		{ key: 'other-1868', title: 'Another agreement of the same day', date: '1868-06-01', values: {} }
	]
} as unknown as BrowseCollection;

describe('A law’s place in its list', () => {
	it('is by date, oldest first, with undated laws last', () => {
		expect(placedList(collection, false).map((item) => item.key)).toEqual(['crow-1868', 'cheyenne-1868', 'navaho-1868', 'other-1868', 'undated']);
	});

	it('is by number in a manual', () => {
		const manual = { ...collection, items: ['3 IAM 10', '3 IAM 2', '1 IAM 1'].map((title) => ({ key: title, title, date: '2020', values: {} })) };
		expect(placedList(manual, true).map((item) => item.title)).toEqual(['1 IAM 1', '3 IAM 2', '3 IAM 10']);
	});

	it('names a neighbor by its date, or by its title when the date is the same', () => {
		const [, cheyenne, navaho, other] = placedList(collection, false);
		expect(neighborLink(collection, cheyenne, navaho, false)).toEqual({ label: 'May 10, 1868', href: '/laws/cheyenne-1868' });
		expect(neighborLink(collection, other, navaho, false)).toEqual({ label: 'Another agreement of the same day', href: '/laws/other-1868' });
		expect(neighborLink(collection, undefined, navaho, false)).toBeUndefined();
	});

	it('keeps the capitals of names in the trail', () => {
		expect(crumbOf('Federal Register Notices')).toBe('Federal Register notices');
		expect(crumbOf('Interior Board of Indian Appeals')).toBe('Interior Board of Indian Appeals');
		expect(crumbOf('Water Rights Settlements')).toBe('Water rights settlements');
		expect(crumbOf('25 C.F.R. Sections')).toBe('25 C.F.R. sections');
	});
});

describe('The cases that cite a law', () => {
	it('are counted by the page each citation leads to', () => {
		const pages = { 'stat:15:667': '/laws/navaho-1868', 'cfr:25:83.1': '/laws/cfr-25-part-83#sec-83-1', 'cfr:25:83.7': '/laws/cfr-25-part-83#sec-83-7' };
		const rows = [
			{ case: 'williams-v-lee', law: 'stat:15:667', times: '2' },
			{ case: 'one', law: 'cfr:25:83.1', times: '1' },
			{ case: 'one', law: 'cfr:25:83.7', times: '3' },
			{ case: 'one', law: 'stat:1:1', times: '1' }
		];
		expect(Object.fromEntries([...casesByPage(rows, pages)].map(([page, cases]) => [page, Object.fromEntries(cases)]))).toEqual({
			'/laws/navaho-1868': { 'williams-v-lee': 2 },
			'/laws/cfr-25-part-83': { one: 4 }
		});
	});
});

describe('The Statutes at Large page a treaty’s record cites', () => {
	const treaty = (title: string, notes = '') => ({ key: 'x', kind: 'intergovernmental-agreement', citation: { title }, notes }) as unknown as SourceRecord;

	it('is read from its citation, and from none when it names two', () => {
		expect(treatyPageKey(treaty('Treaty with the Navaho, 1868', 'Citation: Treaty with the Navaho, 1868, 15 Stat. 667.'))).toBe('stat:15:667');
		expect(treatyPageKey(treaty('Treaty with the Iowa, 7 Stat. 547', 'See also 7 Stat. 568.'))).toBeUndefined();
		expect(treatyPageKey(treaty('Brunot Agreement, 1873'))).toBeUndefined();
	});
});

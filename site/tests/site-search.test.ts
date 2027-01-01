import { describe, expect, it } from 'vitest';
import { matchNote, otherNameToShow, searchEntries, type SearchEntry } from '../src/lib/site-search.ts';

const entries: SearchEntry[] = [
	{ kind: 'nation', title: 'Big Pine Paiute Tribe of the Owens Valley', detail: 'California', link: '/nations/big-pine' },
	{ kind: 'nation', title: 'Paiute Indian Tribe of Utah', detail: 'Utah', link: '/nations/paiute-utah' },
	{ kind: 'nation', title: 'Cherokee Nation', also: ['ᏣᎳᎩᎯ ᎠᏰᎵ'], detail: 'Oklahoma', link: '/nations/cherokee' },
	{ kind: 'nation', title: 'Native Village of Ekwok', detail: 'Alaska', link: '/nations/ekwok' },
	{ kind: 'law', title: '25 U.S.C. § 1901. Congressional findings', detail: 'Chapter 21', link: '/laws/usc-25-chapter-21#sec-1901' },
	{ kind: 'law', title: 'Indian Child Welfare Act of 1978', also: ['ICWA'], detail: '25 USC 1901', link: '/laws/indian-child-welfare-act-1978' },
	{ kind: 'term', title: 'Peacemaking', detail: 'A process of talking through a dispute', link: '/glossary/peacemaking' }
];

describe('searchEntries', () => {
	it('finds nothing for an empty search', () => {
		expect(searchEntries(entries, '  ')).toEqual([]);
	});

	it('ranks a name that starts with the words above one that only contains them', () => {
		expect(searchEntries(entries, 'paiute').map((result) => result.link)).toEqual(['/nations/paiute-utah', '/nations/big-pine']);
	});

	it('needs every word, in any order', () => {
		expect(searchEntries(entries, 'owens paiute').map((result) => result.link)).toEqual(['/nations/big-pine']);
	});

	it('finds a nation by another name and says which name matched', () => {
		const [result] = searchEntries(entries, 'ᏣᎳᎩᎯ');
		expect(result.link).toBe('/nations/cherokee');
		expect(result.matchedName).toBe('ᏣᎳᎩᎯ ᎠᏰᎵ');
	});

	it('falls back to the detail line, such as a state', () => {
		expect(searchEntries(entries, 'alaska').map((result) => result.link)).toEqual(['/nations/ekwok']);
	});

	it('ignores case and accents', () => {
		expect(searchEntries(entries, 'PEÁCEMAKING').map((result) => result.link)).toEqual(['/glossary/peacemaking']);
	});

	it('reads initialisms with or without their periods', () => {
		expect(searchEntries(entries, '25 usc 1901').map((result) => result.link)).toEqual(['/laws/usc-25-chapter-21#sec-1901', '/laws/indian-child-welfare-act-1978']);
		expect(searchEntries(entries, '25 U.S.C. 1901').map((result) => result.link)).toEqual(['/laws/usc-25-chapter-21#sec-1901', '/laws/indian-child-welfare-act-1978']);
	});

	it('finds a name however it is typed or pasted', () => {
		const list: SearchEntry[] = [
			{ kind: 'nation', title: 'Tohono O’odham Nation of Arizona', link: '/nations/tohono-oodham' },
			{ kind: 'case', title: 'United States v. Kagama', also: ['118 U.S. 375'], detail: 'Court case · 118 U.S. 375 (1886)', link: '/cases/united-states-v-kagama' },
			{ kind: 'law', title: 'Indian Child Welfare Act of 1978', also: ['Pub. L. No. 95-608'], link: '/laws/indian-child-welfare-act-1978' },
			{ kind: 'law', title: '25 U.S.C. § 1911. Jurisdiction', link: '/laws/usc-25/1911' },
			{ kind: 'law', title: 'Executive Order 13175', link: '/laws/executive-order-13175' }
		];
		const first = (query: string) => searchEntries(list, query)[0]?.link;
		for (const query of ['tohono oodham', "Tohono O'odham", 'TOHONO O’ODHAM', 'tohono oʼodham']) expect(first(query), query).toBe('/nations/tohono-oodham');
		for (const query of ['U.S. v. Kagama', 'us vs kagama', '“United States v. Kagama,”', 'united states versus kagama', '118 U.S. 375', '118 us 375', 'United States v. Kagama, 118 U.S. 375 (1886)', 'united sta', 'u.s. v. kag']) expect(first(query), query).toBe('/cases/united-states-v-kagama');
		for (const query of ['Pub. L. No. 95-608', 'P.L. 95-608', 'PL 95-608', 'public law 95-608']) expect(first(query), query).toBe('/laws/indian-child-welfare-act-1978');
		for (const query of ['25 U.S.C. § 1911(b)', '25 usc 1911']) expect(first(query), query).toBe('/laws/usc-25/1911');
		for (const query of ['E.O. 13175', 'EO 13175']) expect(first(query), query).toBe('/laws/executive-order-13175');
	});

	it('finds a few letters only where a word starts, and digits anywhere', () => {
		const list: SearchEntry[] = [
			{ kind: 'law', title: 'Agricultural leasing', link: '/laws/agricultural' },
			{ kind: 'nation', title: 'Gila River Indian Community', also: ['GRIC'], link: '/nations/gila-river' },
			{ kind: 'law', title: 'Self-Determination Act', also: ['Pub. L. No. 93-638'], link: '/laws/self-determination' }
		];
		expect(searchEntries(list, 'GRIC').map((result) => result.link)).toEqual(['/nations/gila-river']);
		expect(searchEntries(list, '638').map((result) => result.link)).toEqual(['/laws/self-determination']);
		expect(searchEntries(list, 'cultural').map((result) => result.link)).toEqual(['/laws/agricultural']);
	});

	it('ranks whole names over parts, reads past a first “The” and a year at the end, and takes the best of an entry’s names', () => {
		const list: SearchEntry[] = [
			{ kind: 'law', title: 'Regulations for Indian Child Welfare Act proceedings', link: '/regulation' },
			{ kind: 'law', title: 'Indian Child Welfare Act guidelines', link: '/guidelines' },
			{ kind: 'law', title: 'Indian Child Welfare Act of 1978', also: ['ICWA'], link: '/act' },
			{ kind: 'nation', title: 'Jena Band of Choctaw Indians', link: '/jena' },
			{ kind: 'nation', title: 'The Choctaw Nation of Oklahoma', link: '/choctaw' },
			{ kind: 'page', title: 'Forms and letters', also: ['Letters'], link: '/letters' }
		];
		expect(searchEntries(list, 'indian child welfare act').map((result) => result.link)).toEqual(['/act', '/guidelines', '/regulation']);
		expect(searchEntries(list, 'choctaw')[0].link).toBe('/choctaw');
		expect(searchEntries(list, 'the choctaw nation')[0].link).toBe('/choctaw');
		expect(searchEntries(list, 'letters')[0]).toMatchObject({ link: '/letters', matchedName: 'Letters' });
	});

	it('does not repeat a citation the result already gives', () => {
		expect(otherNameToShow({ title: 'United States v. Kagama', matchedName: '118 U.S. 375', detail: 'Court case · 118 U.S. 375 (1886)' })).toBeUndefined();
		expect(otherNameToShow({ title: '25 U.S.C. § 1903. Definitions', matchedName: 'Definitions', detail: 'Chapter 21' })).toBeUndefined();
		expect(otherNameToShow({ title: 'Indian Child Welfare Act of 1978', matchedName: 'ICWA', detail: 'Statute · 1978' })).toBe('ICWA');
	});

	it('says why a result matched, and calls a former name former', () => {
		const [nation] = searchEntries([{ kind: 'nation', title: 'Hopi Tribe', also: ['Hopitu', 'Moqui Pueblo'], former: ['Moqui Pueblo'], groups: [['Hopi', 'Moki']], link: '/hopi' }], 'moqui');
		expect(matchNote(nation)).toBe('formerly called Moqui Pueblo');
		expect(matchNote({ ...nation, matchedName: 'Hopitu' })).toBe('also called Hopitu');
		expect(matchNote({ ...nation, matchedName: undefined, matchedGroup: 'Hopi' })).toBe('Hopi');
		expect(matchNote({ ...nation, matchedName: undefined })).toBeUndefined();
	});

	it('gives the same answers when the same index is searched again', () => {
		const first = searchEntries(entries, 'icwa');
		expect(first.map((result) => [result.link, result.matchedName])).toEqual([['/laws/indian-child-welfare-act-1978', 'ICWA']]);
		expect(searchEntries(entries, 'icwa')).toEqual(first);
		expect(searchEntries(entries, 'paiute').map((result) => result.link)).toEqual(['/nations/paiute-utah', '/nations/big-pine']);
	});
});

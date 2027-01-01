import { readFileSync } from 'node:fs';
import path from 'node:path';
import { describe, expect, it } from 'vitest';
import { citingOpinionCount, inOrder, shownCount, withoutRestricted, type CitedByTribalCourts } from '#lib/cited-by-tribal-courts.ts';
import { parseCsv } from '#lib/csv.ts';
import type { SiteRestrictions } from '#lib/restricted-files.ts';
import { byOpinion, casesCitedByTribalCourts, citedByTribalCourts } from '#lib/server/cited-by-tribal-courts.ts';
import { repositoryRoot } from '#lib/server/content.ts';
import { tribalCourtOpinions } from '#lib/server/tribal-court-opinions.ts';
import { abbreviatedTribalCourt } from '#lib/tribal-court-abbreviations.ts';

describe('a Tribal court’s name in a citation', () => {
	it('puts the nation first and shortens the court', () => {
		expect(abbreviatedTribalCourt('Navajo Nation Supreme Court')).toBe('Navajo Nation Sup. Ct.');
		expect(abbreviatedTribalCourt('Court of Appeals of the Confederated Tribes of the Grand Ronde Community')).toBe('Grand Ronde Ct. App.');
		expect(abbreviatedTribalCourt('Tribal Court of the Confederated Tribes of the Grand Ronde Community')).toBe('Grand Ronde Tribal Ct.');
		expect(abbreviatedTribalCourt('Court of Appeals of the Confederated Salish and Kootenai Tribes')).toBe('Confederated Salish & Kootenai Ct. App.');
		expect(abbreviatedTribalCourt('Tribal Appellate Court of the Little Traverse Bands of Odawa Indians')).toBe('Little Traverse Bay Bands Tribal App. Ct.');
		expect(abbreviatedTribalCourt('Leech Lake Band of Ojibwe Tribal Court, Appellate Division')).toBe('Leech Lake Band Tribal Ct. App. Div.');
		expect(abbreviatedTribalCourt('Council of Elders of the Mohegan Tribe')).toBe('Mohegan Council of Elders');
		expect(abbreviatedTribalCourt('Cherokee Nation Judicial Appeals Tribunal')).toBe('Cherokee Nation Jud. App. Trib.');
	});

	it('shortens every court whose opinions the site shows', () => {
		for (const court of new Set(tribalCourtOpinions().map((opinion) => opinion.court))) {
			expect(abbreviatedTribalCourt(court), court).not.toMatch(/Court|Tribunal|System| of the /);
		}
	});
});

describe('the Tribal court opinions that cite a case', () => {
	const lists = casesCitedByTribalCourts().map((key) => ({ key, list: citedByTribalCourts(key)! }));

	it('groups Santa Clara Pueblo v. Martinez by nation, most opinions first, newest first', () => {
		const list = citedByTribalCourts('santa-clara-pueblo-v-martinez')!;
		const counts = list.groups.map((group) => group.opinions.length);
		expect(counts.length).toBeGreaterThanOrEqual(15);
		expect(counts).toEqual([...counts].sort((one, other) => other - one));
		const grandRonde = list.groups.find((group) => group.nations[0].id === 'confederated-tribes-of-the-grand-ronde-community-of-oregon')!;
		expect(grandRonde.nations[0].link).toBe('/nations/confederated-tribes-of-the-grand-ronde-community-of-oregon');
		// Several opinions of one month with the same defendant are each their own, not printings of one.
		expect(grandRonde.opinions.filter((opinion) => opinion.decided.startsWith('2001-07')).length).toBeGreaterThan(5);
		const dates = grandRonde.opinions.map((opinion) => opinion.decided);
		expect(dates).toEqual([...dates].sort().reverse());
	});

	it('lists an opinion printed in both reporters once, the nation’s own reporter first', () => {
		const navajo = citedByTribalCourts('montana-v-united-states')!.groups.find((group) => group.nations[0].id === 'navajo-nation')!;
		const nicholson = navajo.opinions.filter((opinion) => opinion.name.includes('Nicholson Trust'));
		expect(nicholson.map((opinion) => opinion.printings.map((printing) => printing.citation))).toEqual([['8 Navajo Rptr. 417', '5 Am. Tribal Law 365']]);
	});

	it('finds the printings of one opinion that the full reading found', () => {
		const read = parseCsv(readFileSync(path.join(repositoryRoot, 'research/tribal-court-opinions/readings/readings.csv'), 'utf8')).filter((row) => row.other_copy_key);
		const shown = new Map(tribalCourtOpinions().map((opinion) => [opinion.key, opinion]));
		const pairs = read.filter((row) => shown.has(row.copy_key) && shown.has(row.other_copy_key));
		expect(pairs.length).toBeGreaterThan(50);
		// The reading counts 112 in all; opinions held or taken down since can only lower that.
		const printedTwice = byOpinion(tribalCourtOpinions()).filter((printings) => printings.length > 1).length;
		expect(printedTwice).toBeGreaterThan(100);
		expect(printedTwice).toBeLessThanOrEqual(112);
		for (const row of pairs) expect(byOpinion([shown.get(row.copy_key)!, shown.get(row.other_copy_key)!]), row.citation).toHaveLength(1);
	});

	it('has only opinions the site shows, each once, and no case without one', () => {
		const shown = new Set(tribalCourtOpinions().map((opinion) => opinion.key));
		expect(lists.length).toBeGreaterThan(290);
		for (const { key, list } of lists) {
			const copies = list.groups.flatMap((group) => group.opinions.flatMap((opinion) => opinion.printings.map((printing) => printing.key)));
			expect(copies.length, key).toBeGreaterThan(0);
			expect(new Set(copies).size, key).toBe(copies.length);
			for (const copy of copies) expect(shown.has(copy), copy).toBe(true);
		}
		expect(citedByTribalCourts('no-such-case')).toBeUndefined();
	});
});

describe('what a nation asked the site not to show', () => {
	const printing = (key: string, citation: string) => ({ key, citation, link: `/copies/view/${key}`, original: `https://static.case.law/${key}` });
	const list: CitedByTribalCourts = {
		years: ['1969', '2017'],
		groups: inOrder([
			{
				nations: [{ id: 'one', name: 'One' }],
				opinions: [
					{ name: 'A v. B', court: 'One Ct.', decided: '2001-01-01', printings: [printing('a', '1 R. 1'), printing('a2', '2 S. 2')] },
					{ name: 'C v. D', court: 'One Ct.', decided: '2003-01-01', printings: [printing('c', '1 R. 3')] }
				]
			},
			{ nations: [{ id: 'two', name: 'Two' }], opinions: [{ name: 'E v. F', court: 'Two Ct.', decided: '2002-01-01', printings: [printing('e', '1 R. 5')] }] }
		])
	};
	const restrict = (levels: Record<string, 'cite' | 'hide'>): SiteRestrictions => ({
		stamp: 's',
		levels: new Map(Object.entries(levels).map(([key, level]) => [`copy:${key}`, level])),
		items: new Map(),
		hiddenDocuments: new Set()
	});

	it('leaves hidden opinions out and uncounted, and a nation with none left', () => {
		const left = withoutRestricted(list, restrict({ c: 'hide', e: 'hide' }))!;
		expect(citingOpinionCount(left)).toBe(1);
		expect(left.groups.map((group) => group.nations[0].id)).toEqual(['one']);
		expect(withoutRestricted(list, restrict({ a: 'hide', a2: 'hide', c: 'hide', e: 'hide' }))).toBeUndefined();
	});

	it('keeps the printing that is not hidden', () => {
		const left = withoutRestricted(list, restrict({ a: 'hide' }))!;
		expect(left.groups[0].opinions[1].printings.map((one) => one.citation)).toEqual(['2 S. 2']);
	});

	it('links one to cite only to its original', () => {
		const left = withoutRestricted(list, restrict({ c: 'cite' }))!;
		expect(left.groups[0].opinions[0].printings[0].link).toBe('https://static.case.law/c');
	});

	it('leaves the list alone when nothing is restricted', () => {
		expect(withoutRestricted(list, undefined)).toBe(list);
	});
});

describe('how many of a nation’s opinions show at first', () => {
	it('is five when there are more than six', () => {
		expect([1, 6, 7, 23].map(shownCount)).toEqual([1, 6, 5, 5]);
	});
});

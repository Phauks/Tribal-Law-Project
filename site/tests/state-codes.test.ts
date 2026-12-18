import { describe, expect, it } from 'vitest';
import { stateCodePage, stateCodeSlugs, statutePlace } from '#lib/server/state-codes.ts';

describe('A state statute’s place in its code', () => {
	const place = statutePlace('delaware-code-title-7-section-5411')!;

	it('names the section as the code heads it', () => {
		expect(place.name).toBe('§ 5411. Rules, regulations, standards, and guidelines');
		expect(place.crumb).toBe('§ 5411');
	});

	it('runs its trail from State law down through the code’s title and chapter', () => {
		expect(place.trail.map((step) => step.label)).toEqual(['State law', 'Statutes', 'Delaware Code', 'Title 7', 'Chapter 54']);
		expect(place.trail[2].href).toBe('/state-law/statutes/delaware');
		expect(statutePlace('alaska-statutes-25-25-101')!.trail.slice(3).map((step) => step.label)).toEqual(['Title 25', 'Chapter 25', 'Article 1']);
		expect(place.placed.map((level) => level.label)).toEqual(['Title 7. Conservation', 'Part VI. Archaeological and Geological Resources', 'Chapter 54. Unmarked Human Burials and Human Skeletal Remains']);
	});

	it('lists every section of its chapter in the side column, ours linked here', () => {
		const items = place.family.tree.items;
		expect(items.map((item) => item.number)).toContain('§ 5401');
		expect(items.find((item) => item.number === '§ 5411')?.link).toBe('/laws/delaware-code-title-7-section-5411');
		expect(place.family.tree.up?.label).toBe('All chapters');
	});

	it('steps to the state’s next Indian law section, naming its chapter when it is another', () => {
		expect(place.next?.where).toBe('Chapter 91');
	});

	it('links a section we have no page for to the official site', () => {
		const alaska = statutePlace('alaska-statutes-25-25-101')!;
		const rows = alaska.family.tree.items.flatMap((item) => item.children ?? [item]);
		const outside = rows.find((row) => row.number === '§ 25.25.102');
		expect(outside?.external).toBe(true);
		expect(outside?.link).toMatch(/^https:\/\/www\.akleg\.gov\//);
	});
});

describe('A state code’s page', () => {
	it('exists for each code with an outline', () => {
		expect(stateCodeSlugs()).toEqual(expect.arrayContaining(['alaska', 'delaware']));
	});

	it('lists every Indian law section under its chapter', () => {
		const page = stateCodePage('delaware')!;
		expect(page.count).toBe(page.groups.reduce((total, group) => total + group.sections.length, 0));
		expect(page.groups.find((group) => group.anchor === 'title-7-part-vi-chapter-54')?.sections.map((section) => section.label)).toContain('§ 5411');
	});
});

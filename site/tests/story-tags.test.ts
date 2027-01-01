import { describe, expect, it, vi } from 'vitest';
import { creditLine, storyTags } from '#lib/server/stories.ts';
import { storyTagPage } from '#lib/server/story-tag-pages.ts';

vi.mock('virtual:source-citations', () => ({ sourceCitations: {} }));

describe('a telling’s credit', () => {
	it('names each nation and office once', () => {
		expect(creditLine(['Betty Mae Jumper', 'storyteller; second chairperson of the Seminole Tribe of Florida', 'Seminole Tribe of Florida', 'Seminole Tribe of Florida'])).toBe(
			'Betty Mae Jumper, storyteller; second chairperson of the Seminole Tribe of Florida'
		);
		expect(creditLine(['Jewell Praying Wolf James', 'writer, Lummi Culture Protection Committee', 'Lummi Nation', 'Lummi Nation (Lummi Culture Protection Committee)'])).toBe(
			'Jewell Praying Wolf James, writer, Lummi Culture Protection Committee, Lummi Nation'
		);
		expect(creditLine([undefined, 'Lummi Nation (Lummi Culture Protection Committee)'])).toBe('Lummi Nation (Lummi Culture Protection Committee)');
	});
});

describe('the pages a story’s method and topic badges open', () => {
	it('lists each method with its stories, linked from the badge', () => {
		const tags = storyTags('methods');
		expect(tags.length).toBeGreaterThan(0);
		for (const tag of tags) {
			expect(tag.link).toBe(`/stories/methods/${tag.id}`);
			expect(tag.stories.length).toBeGreaterThan(0);
		}
	});

	it('lists each topic once per story', () => {
		for (const tag of storyTags('topics')) {
			const ids = tag.stories.map((story) => story.id);
			expect(new Set(ids).size).toBe(ids.length);
		}
	});

	it('refuses a topic no story has', () => {
		expect(() => storyTagPage('topics', 'no-such-topic')).toThrow();
	});
});

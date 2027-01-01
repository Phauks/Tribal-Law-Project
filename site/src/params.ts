/**
 * The site's address matchers (SvelteKit's defineParams). Each matches the
 * collections browsed under one section, such as /laws/executive-orders or
 * /nations/codes, ahead of the item pages at the same depth
 * (src/lib/browse-identifiers.ts).
 */
import { defineParams } from '@sveltejs/kit/params';
import { browseIdentifierAt, type BrowseSection } from '#lib/browse-identifiers.ts';

const browsedIn = (section: BrowseSection) => (parameter: string): string | undefined => (browseIdentifierAt(section, parameter) ? parameter : undefined);

export const params = defineParams({
	browse: browsedIn('laws'),
	browseNations: browsedIn('nations'),
	browseStateLaw: browsedIn('state-law'),
	browseCases: browsedIn('cases')
});

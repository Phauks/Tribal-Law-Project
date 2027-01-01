import { describe, expect, it } from 'vitest';
import { asksSomething } from '#lib/address-questions.ts';

describe('asksSomething', () => {
	it('sees a list’s filters and search', () => {
		expect(asksSomething('?q=Fort+Laramie')).toBe(true);
		expect(asksSomething('?show=1000&x-sveltekit-invalidated=01')).toBe(true);
	});
	it('ignores what SvelteKit adds to a page’s data request', () => {
		expect(asksSomething('')).toBe(false);
		expect(asksSomething('?x-sveltekit-invalidated=01')).toBe(false);
		expect(asksSomething('?x-sveltekit-trailing-slash=1&x-sveltekit-invalidated=001')).toBe(false);
	});
});

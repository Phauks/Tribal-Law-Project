import { readdirSync, readFileSync } from 'node:fs';
import path from 'node:path';
import { describe, expect, it } from 'vitest';
import { browsePaths, movedStatisticsList } from '#lib/browse-identifiers.ts';

function sourceFiles(folder: string): string[] {
	return readdirSync(folder, { withFileTypes: true }).flatMap((entry) => {
		const full = path.join(folder, entry.name);
		return entry.isDirectory() ? sourceFiles(full) : /\.(ts|svelte)$/.test(entry.name) ? [full] : [];
	});
}

describe('lists that moved off the Statistics page', () => {
	it('sends an old address to the collection’s own page', () => {
		expect(movedStatisticsList('/stats/state-statutes')).toBe('/state-law/statutes');
		expect(movedStatisticsList('/stats/treaties/')).toBe('/laws/treaties');
	});
	it('leaves the lists still there, and every other address, alone', () => {
		expect(movedStatisticsList('/stats/justices')).toBeUndefined();
		expect(movedStatisticsList('/stats')).toBeUndefined();
		expect(movedStatisticsList('/stats/constructor')).toBeUndefined();
		expect(movedStatisticsList('/laws/treaties')).toBeUndefined();
	});
	it('no page links to an old address', () => {
		const old = new Set(Object.keys(browsePaths).map((identifier) => `/stats/${identifier}`));
		const found = sourceFiles('src').flatMap((file) => [...readFileSync(file, 'utf8').matchAll(/['"`](\/stats\/[a-z0-9-]+)['"`?#]/g)].filter(([, address]) => old.has(address)).map(([, address]) => `${file}: ${address}`));
		expect(found).toEqual([]);
	});
});

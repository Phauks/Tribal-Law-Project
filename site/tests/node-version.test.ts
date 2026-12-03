// One Node.js version and one Bun version everywhere. Cloudflare's Workers
// Builds reads .node-version from each Worker's root directory (site,
// site/live, site/scanner, site/wayback, site/watch), the checks read the copy
// at the top of the repository, and both package.json files name the Node they
// need. Bun installs the packages; Workers Builds and the checks take its
// version from packageManager. This keeps the copies, the engines fields and
// the Bun version from drifting apart.
import { existsSync, readFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { describe, expect, it } from 'vitest';

const repository = join(dirname(fileURLToPath(import.meta.url)), '..', '..');
const read = (path: string) => readFileSync(join(repository, path), 'utf8');

const nodeVersion = read('.node-version').trim();
const packages = ['site/package.json', 'pdf/package.json'].map((path) => ({
	path,
	json: JSON.parse(read(path)) as { engines?: { node?: string }; packageManager?: string }
}));

describe('Node.js and Bun versions', () => {
	it('names a whole major version at the top of the repository', () => {
		expect(nodeVersion).toMatch(/^\d+$/);
	});

	it.each(['site', 'site/live', 'site/scanner', 'site/wayback', 'site/watch'])(
		'%s/.node-version matches the top of the repository',
		(folder) => {
			expect(read(`${folder}/.node-version`).trim()).toBe(nodeVersion);
		}
	);

	it.each(packages)('$path requires that Node.js version or later', ({ json }) => {
		expect(json.engines?.node).toBe(`>=${nodeVersion}`);
	});

	it('both package.json files name the same Bun', () => {
		const [site, pdf] = packages.map(({ json }) => json.packageManager);
		expect(site).toMatch(/^bun@\d+\.\d+\.\d+$/);
		expect(pdf).toBe(site);
	});

	it.each(['site', 'pdf'])('%s keeps bun.lock and no npm lockfile', (folder) => {
		expect(existsSync(join(repository, folder, 'bun.lock'))).toBe(true);
		expect(existsSync(join(repository, folder, 'package-lock.json'))).toBe(false);
	});
});

import { describe, expect, it, vi } from 'vitest';

vi.mock('virtual:source-citations', () => ({ sourceCitations: {} }));

const { textLinkIndex } = await import('#lib/server/text-link-index.ts');

describe('textLinkIndex', () => {
	const index = textLinkIndex();

	it('links a section of Title 25 of the Code to its own page', () => {
		expect(index['usc:25:1302']).toBe('/laws/usc-25/1302');
		expect(index['usc:25:5123']).toBe('/laws/usc-25/5123');
		expect(Object.keys(index).filter((key) => key.startsWith('usc:25:')).length).toBeGreaterThan(2000);
	});

	it('links a 25 C.F.R. section to its place on its part’s page, and a part to its page', () => {
		expect(index['cfr:25:83.1']).toBe('/laws/cfr-25-part-83#sec-83-1');
		expect(index['cfr:25:83']).toBe('/laws/cfr-25-part-83');
	});

	it('links a public law to the Act, not to a hearing or a notice about it', () => {
		expect(index['pl:93-638']).toBe('/laws/indian-self-determination-and-education-assistance-act-1975');
	});

	it('links a treaty’s page in the Statutes at Large to the treaty', () => {
		expect(index['stat:15:667']).toBe('/laws/treaty-with-the-navaho-1868');
	});
});

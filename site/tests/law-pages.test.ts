import { describe, expect, it, vi } from 'vitest';
import { presidentOn } from '#lib/president-terms.ts';
import { sources } from '#lib/server/content.ts';
import { nationsCiting, orderNumber, orderPresident } from '#lib/server/law-facts.ts';
import { lawPage, type LawPage } from '#lib/server/law-pages.ts';
import { isLawRecord, recordName } from '#lib/server/law-records.ts';
import { formatSource } from '#lib/server/markdown.ts';
import { joinedCopyLines } from '#lib/server/record-document.ts';
import { mediaLabel, servedMediaTypes } from '#lib/public-copies.ts';

vi.mock('virtual:source-citations', () => ({ sourceCitations: {} }));
vi.mock('virtual:essay-library', () => ({ essaysInGit: {} }));
vi.mock('$app/env', () => ({ version: 'test-build' }));
vi.mock('cloudflare:workers', () => ({ env: {}, waitUntil: () => undefined }));

const jemez = 'executive-order-1906-12-19-537';

describe('An executive order’s page', () => {
	const orders = () => [...sources().values()].filter((record) => record.kind === 'executive-order');

	it('every executive order has one', () => {
		expect(orders().length).toBeGreaterThan(560);
		expect(orders().filter((record) => !isLawRecord(record)).map((record) => record.key)).toEqual([]);
	});

	it('gives the order’s number and the President who signed it', () => {
		const record = sources().get(jemez)!;
		expect(orderNumber(record)).toBe('537');
		expect(orderPresident(record)).toMatchObject({ name: 'Theodore Roosevelt', key: 'theodore-roosevelt' });
		expect(orderNumber(sources().get('executive-order-14053')!)).toBe('14053');
	});

	it('writes a date in its title as the style guide does', () => {
		expect(recordName(jemez).name).toBe('Executive Order No. 537 of Dec. 19, 1906');
	});

	it('lists the nation pages that cite it, with what each cites it for', () => {
		expect(nationsCiting(jemez)).toEqual([{ id: 'pueblo-of-jemez', name: 'Pueblo of Jemez', what: ['Jemez Pueblo additional lands, New Mexico'] }]);
	});

	it('serves the order’s saved text', () => {
		expect(servedMediaTypes.has('text/plain')).toBe(true);
		expect(mediaLabel('text/plain')).toBe('text');
	});

	it('names the President for every order with a full date', () => {
		const missing = orders().filter((record) => (record.citation.issued?.['date-parts']?.[0]?.length ?? 0) === 3 && !orderPresident(record));
		expect(missing.map((record) => record.key)).toEqual([]);
	});

	it('takes the President its record names over the one its date gives, where the record’s date is off', () => {
		// The database dates Exec. Order No. 8358 to 1925 from a date in its text; Franklin D. Roosevelt signed it in 1940.
		expect(orderPresident(sources().get('executive-order-8358')!)?.key).toBe('franklin-d-roosevelt');
	});
});

describe('A treaty’s page', () => {
	it('links the photographs of its signed original, and not when they are its own copy', () => {
		expect(joinedCopyLines(sources().get('treaty-with-the-creeks-1790')!)).toEqual([expect.stringMatching(/^<a href="\/[^"]+">Photographs of the signed original<\/a> \(PDF, \d+ pages\)$/)]);
		expect(joinedCopyLines(sources().get('treaty-with-the-five-nations-1722')!)).toEqual([]);
	});
});

describe('A court case’s page', () => {
	it('links the court’s other papers in the case, each by its own heading and date', () => {
		const lines = joinedCopyLines(sources().get('native-village-of-nuiqsut-v-bureau-of-land-management-2020')!);
		expect(lines).toEqual(expect.arrayContaining([expect.stringMatching(/^<a href="\/[^"]+">Order of Dismissal, Oct\. 20, 2021<\/a> \(PDF, 1 page\)$/)]));
	});
});

describe('Who was President on a day', () => {
	it('goes to the incoming President on inauguration day and to the successor on the day of the oath', () => {
		expect(presidentOn('1906-12-19')?.key).toBe('theodore-roosevelt');
		expect(presidentOn('1913-03-04')?.key).toBe('woodrow-wilson');
		expect(presidentOn('1913-03-03')?.key).toBe('william-h-taft');
		expect(presidentOn('1865-04-15')?.key).toBe('andrew-johnson');
		expect(presidentOn('1886-01-01')?.name).toBe('Grover Cleveland');
		expect(presidentOn('2025-02-01')?.key).toBe('donald-j-trump');
	});

	it('names nobody for a year alone or a day before 1789', () => {
		expect(presidentOn('1906')).toBeUndefined();
		expect(presidentOn('1788-12-31')).toBeUndefined();
	});
});

describe('A reference to a law with its own page', () => {
	it('links the law’s title to the page', () => {
		expect(formatSource(sources().get(jemez), jemez)).toContain(`<a class="source-page" href="/laws/${jemez}">`);
	});

	it('leaves a source without a page as it was', () => {
		const other = [...sources().values()].find((record) => record.kind === 'web-page')!;
		expect(formatSource(other, other.key)).not.toContain('source-page');
	});
});

describe('Title 25 of the Code and of the regulations', () => {
	it('lists a chapter’s sections, each linking into our copy of the chapter at its page', async () => {
		const { sectionsOf } = await import('#lib/server/title-25-sections.ts');
		const chapter = sectionsOf('usc-25-chapter-45')!;
		expect(chapter.kind).toBe('code');
		const reorganization = chapter.inForce.find((section) => section.label === '§ 5123')!;
		expect(reorganization).toMatchObject({ anchor: 'sec-5123', heading: expect.stringMatching(/^Organization of Indian tribes/) });
		expect(reorganization.link).toMatch(/^\/copies\/united-states-code\/2024\/title-25-chapter-45\.pdf#page=\d+$/);
		expect(reorganization.act).toMatchObject({ link: '/laws/indian-reorganization-act-1934' });
	});

	it('lists a part’s sections, linking to the eCFR', async () => {
		const { sectionsOf } = await import('#lib/server/title-25-sections.ts');
		const part = sectionsOf('cfr-25-part-11-courts-of-indian-offenses')!;
		expect(part.kind).toBe('regulations');
		expect(part.inForce.find((section) => section.label === '§ 11.100')?.link).toBe('https://www.ecfr.gov/current/title-25/section-11.100');
	});

	it('gives an Act the sections it enacted, linking to each section’s own page', async () => {
		const { sectionsEnactedBy } = await import('#lib/server/title-25-sections.ts');
		const enacted = sectionsEnactedBy('indian-reorganization-act-1934');
		expect(enacted.map((section) => section.label)).toContain('25 U.S.C. § 5123');
		expect(enacted.find((section) => section.label === '25 U.S.C. § 5123')?.link).toBe('/laws/usc-25/5123');
	});

	it('lets a section’s side column open the title’s chapters, its own chapter marked', async () => {
		const { sectionPage } = await import('#lib/server/code-outline.ts');
		const up = sectionPage('4352').family.tree?.up;
		expect(up?.label).toBe('All chapters');
		expect(up?.title).toBe('Title 25. Indians');
		expect(up?.items.length).toBeGreaterThan(50);
		expect(up?.items.filter((item) => item.current).map((item) => item.link)).toEqual(['/laws/usc-25-chapter-44a']);
	});

	it('gives every Act a Title 25 section names a record, and every Act record a page', () => {
		const acts = [...sources().values()].filter((record) => (record as { found_in?: string[] }).found_in?.includes('2026-11-26-title-25-acts'));
		expect(acts.length).toBeGreaterThan(250);
		expect(acts.filter((record) => !isLawRecord(record)).map((record) => record.key)).toEqual([]);
	});
});

describe('A state statute section’s page', () => {
	const tribalCourts = 'oklahoma-statutes-title-12-section-728';

	it('every Oklahoma section the state statutes pilot found has one, labeled core or incidental', () => {
		const statutes = [...sources().values()].filter((record) => record.kind === 'state-statute' && record.state_law);
		expect(statutes.filter((record) => !isLawRecord(record))).toEqual([]);
		const oklahoma = statutes.filter((record) => ((record as typeof record & { jurisdictions?: { state?: string }[] }).jurisdictions ?? []).some((place) => place.state === 'OK'));
		expect(oklahoma.length).toBe(381);
		expect(oklahoma.filter((record) => record.state_law!.relevance === 'core').length).toBe(101);
	});

	it('is named by its citation, with no year after it', () => {
		expect(recordName(tribalCourts).name).toBe('Okla. Stat. tit. 12, § 728');
	});

	it('gives its citation, its place in the code and its label, and links the official text', async () => {
		const { lawPage } = await import('#lib/server/law-pages.ts');
		const page = lawPage(tribalCourts);
		if ('movedTo' in page) throw new Error('A state statute is not a Title 25 section.');
		expect(page.citation).toBe('Okla. Stat. tit. 12, § 728 (2026)');
		// Oklahoma's code is outlined (content/law/state-codes/ok.json): the page reads like a Title 25 section, its trail and "In …"
		// line saying where Key facts said it.
		expect(page.name).toBe('§ 728. Standards for recognizing records and proceedings of tribal courts - Reciprocity');
		expect(page.trail?.map((crumb) => crumb.label)).toEqual(['State law', 'Statutes', 'Oklahoma Statutes', 'Title 12']);
		expect(page.statute?.placed.map((level) => level.label)).toEqual(['Title 12. Civil Procedure']);
		expect(page.statute?.relevance).toBe('core');
		expect(page.readingHtml).toContain('href="https://www.oklegislature.gov/OK_Statutes/CompleteTitles/os12.pdf#page=160"');
	});
});

describe('A state statute’s stored text (decision record 0068)', () => {
	// Four South Carolina sections link the same chapter page; a Rhode Island section links its own page.
	const sharedPage = 'https://www.scstatehouse.gov/code/t56c003.php';
	const licensePlates = 'south-carolina-code-56-3-780';
	const rhodeIsland = 'rhode-island-general-laws-11-37-1-2';

	it('shows in the Text card, found by the record even when sections share one page', async () => {
		const { lawPage } = await import('#lib/server/law-pages.ts');
		for (const key of [licensePlates, rhodeIsland]) {
			const page = lawPage(key);
			if ('movedTo' in page) throw new Error('A state statute is not a Title 25 section.');
			expect(page.text).toMatchObject({ key: `state-statutes/${key.startsWith('south') ? 'sc' : 'ri'}/${key}.txt`, shown: 'text', extension: '.txt' });
			// The legislature's page stays the first place to read it.
			expect(page.readingHtml).toContain('data-reading-site="original"');
		}
	});

	it('is not opened by a link that several sections share, and is by a section’s own link', async () => {
		const { publicCopyFor, storedStatuteText } = await import('#lib/server/content.ts');
		expect(publicCopyFor(sharedPage)).toBeUndefined();
		expect(storedStatuteText(licensePlates)?.links).toEqual([sharedPage]);
		expect(publicCopyFor(sources().get(rhodeIsland)?.original_link)?.key).toBe(`state-statutes/ri/${rhodeIsland}.txt`);
	});
});

describe('A Federal Register notice’s stored file', () => {
	// Every notice cut from one day's issue links the whole issue.
	it('is found by its record’s own file, never by the address it shares with the rest of the issue', async () => {
		const { publicCopyFor, publicCopyWithDigest } = await import('#lib/server/content.ts');
		const { savedCopyFor } = await import('#lib/server/markdown.ts');
		const wrong: string[] = [];
		let served = 0;
		let withheld = 0;
		for (const record of sources().values()) {
			const file = (record as typeof record & { file?: { checksum?: string; storage_key?: string } }).file;
			if (!file?.checksum || !file.storage_key?.startsWith('federal-register/')) continue;
			const own = publicCopyWithDigest(file.checksum);
			if (own) served += 1;
			else withheld += 1;
			const shown = savedCopyFor(record);
			if (shown?.sha256 !== own?.sha256) wrong.push(record.key);
			const linked = publicCopyFor(record.original_link);
			if (linked?.topic === 'federal-register' && linked.sha256 !== file.checksum) wrong.push(`${record.key} (by its link)`);
		}
		expect(wrong).toEqual([]);
		expect(served).toBeGreaterThan(5000);
		expect(withheld).toBeGreaterThan(0);
	});
});

describe('Title 25 as an outline', () => {
	it('gives every section its own page, with its place, status and neighbors', async () => {
		const { sectionPage, titleTwentyFiveSectionLink } = await import('#lib/server/code-outline.ts');
		expect(titleTwentyFiveSectionLink('5321')).toBe('/laws/usc-25/5321');
		expect(titleTwentyFiveSectionLink('13–1')).toBe('/laws/usc-25/13-1');
		expect(titleTwentyFiveSectionLink('99999')).toBeUndefined();
		const page = sectionPage('5321');
		expect(page.name).toBe('§ 5321. Self-determination contracts');
		expect(page.status).toBe('in force');
		expect(page.trail.map((crumb) => crumb.label)).toEqual(['Federal law', 'U.S. Code, Title 25', 'Chapter 46', 'Subchapter I']);
		expect(page.previous?.number).toBe('§ 5310');
		expect(page.next?.number).toBe('§ 5322');
		expect(page.movedFrom.map((from) => from.label)).toContain('§ 450f');
	});

	it('says where a moved section went', async () => {
		const { sectionPage } = await import('#lib/server/code-outline.ts');
		const page = sectionPage('450f');
		expect(page.status).toBe('moved');
		expect(page.movedTo).toEqual({ label: '§ 5321', link: '/laws/usc-25/5321' });
	});

	it('sends an older record of one section to the section’s page', async () => {
		const { lawPage } = await import('#lib/server/law-pages.ts');
		expect(lawPage('us-code-title-25-section-232')).toEqual({ movedTo: '/laws/usc-25/232' });
		expect(lawPage('usc-25-5329-c-model-agreement-disputes')).toEqual({ movedTo: '/laws/usc-25/5329' });
	});

	it('shows each section’s own official words from GovInfo, with its PDF as the scan', async () => {
		const { sectionPageData } = await import('#lib/server/law-pages.ts');
		// A section with an older record, whose copy is a PDF: the section's own words come first.
		expect(sectionPageData('1911').text).toMatchObject({
			shown: 'page',
			extension: '.html',
			codeTitle: '25',
			trust: { kind: 'official' },
			scan: { file: '/copies/united-states-code/2024/title-25-section-1911.pdf' }
		});
		// A section with no older record.
		expect(sectionPageData('5321').text).toMatchObject({
			key: 'united-states-code/2024/title-25-section-5321.html',
			shown: 'page',
			scan: { file: '/copies/united-states-code/2024/title-25-section-5321.pdf' }
		});
		expect(sectionPageData('13d-1').text?.key).toBe('united-states-code/2024/title-25-section-13d-1.html');
		// A section no longer in force has no text of its own.
		expect(sectionPageData('450f').text).toBeUndefined();
	});

	it('lists a chapter’s contents under its subchapters', async () => {
		const { contentsOf } = await import('#lib/server/code-outline.ts');
		const groups = contentsOf('6');
		expect(groups.map((group) => group.label)).toEqual(['Subchapter I', 'Subchapter II', 'Subchapter III']);
		expect(groups[0].rows[1]).toMatchObject({ label: '§§ 212–215', status: 'repealed', note: 'June 25, 1948, ch. 645, §21, 62 Stat. 862' });
	});
});

describe('A congressional document’s page and a law’s legislative history', () => {
	it('gives every hearing, report, print and Congressional Research Service product a page', () => {
		const documents = [...sources().values()].filter((record) => record.kind === 'congressional-document');
		expect(documents.length).toBeGreaterThan(5000);
		expect(documents.filter((record) => !isLawRecord(record)).map((record) => record.key)).toEqual([]);
	});

	it('names the report’s committee, Congress and the law it is the history of', async () => {
		const { lawPage } = await import('#lib/server/law-pages.ts');
		const page = lawPage('senate-report-100-157');
		if ('movedTo' in page) throw new Error('A Senate report is not a Title 25 section.');
		const facts = Object.fromEntries(page.glance.map((group) => [group.field, group.items.map((item) => item.text)]));
		expect(facts.kind).toEqual(['Senate report']);
		expect(facts.committee).toEqual(['Permanent Select Committee on Indian Affairs']);
		expect(facts.congress).toEqual(['100th Congress, 1st session']);
		expect(page.glance.find((group) => group.field === 'laws')?.items[0]).toMatchObject({ link: '/laws/public-law-100-139' });
	});

	it('lists the reports on the bill under the law’s Legislative history, oldest first', async () => {
		const { lawPage } = await import('#lib/server/law-pages.ts');
		const page = lawPage('public-law-100-139');
		if ('movedTo' in page) throw new Error('A public law is not a Title 25 section.');
		const history = page.legislativeHistory;
		expect(history).toContainEqual({ name: 'S. Rep. No. 100-157', link: '/laws/senate-report-100-157', detail: 'Senate report, 1987' });
	});
});

describe('A notice that names many nations', () => {
	it('keeps every nation, with the first eight before "Show all"', () => {
		const key = 'federal-register-2025-22899';
		const nations = (lawPage(key) as LawPage).glance.find((group) => group.field === 'nations');
		expect(nations?.items).toHaveLength(sources().get(key)!.tribes!.length);
		expect(nations?.items.at(-1)?.link).toBe('/nations/tuscarora-nation');
		expect(nations?.shown).toBe(8);
	});
});

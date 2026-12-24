import { describe, expect, it } from 'vitest';
import { documentFile, isOpinionCopy, pageSpan, pinpointCitation, publisherName, readingPath, trustOf } from '#lib/document-text.ts';

describe('pinpointCitation', () => {
	it('puts the pinpoint after a reporter’s first page', () => {
		expect(pinpointCitation('Tracy v. Superior Court, 168 Ariz. 23 (1991)', '30', '31')).toBe('Tracy v. Superior Court, 168 Ariz. 23, 30–31 (1991).');
	});

	it('cites a page "at" for a document without a reporter', () => {
		expect(pinpointCitation('Exec. Order No. 13175 (2000)', '2')).toBe('Exec. Order No. 13175, at 2 (2000).');
	});
});

describe('pageSpan', () => {
	it('drops repeated digits, as the Indigo Book does', () => {
		expect(pageSpan('132', '133')).toBe('132–33');
		expect(pageSpan('99', '101')).toBe('99–101');
		expect(pageSpan('7', '7')).toBe('7');
	});
});

describe('trustOf', () => {
	it('labels where a copy came from', () => {
		expect(trustOf({ mediaType: 'text/html', links: ['https://static.case.law/x'] }).kind).toBe('ocr');
		expect(trustOf({ mediaType: 'application/pdf', links: ['https://www.govinfo.gov/x.pdf'] })).toMatchObject({ kind: 'official', verified: true });
		expect(trustOf({ mediaType: 'application/pdf', links: ['https://narf.org/x.pdf'] }).kind).toBe('publisher');
		expect(trustOf({ mediaType: 'text/html', links: ['https://treaties.okstate.edu/x'] }).kind).toBe('transcription');
	});

	it('calls a nation’s own website the nation’s own, whatever its address ends in', () => {
		const label = trustOf({ key: 'tribal-law/nation-sites/ho-chunk-nation-of-wisconsin/fb.pdf', mediaType: 'application/pdf', links: ['https://ho-chunknation.com/code.pdf'] });
		expect(label).toMatchObject({ kind: 'official', verified: true });
		expect(label.detail).toContain('The nation’s own published file');
		expect(trustOf({ key: 'constitutions/x/1.pdf', mediaType: 'application/pdf', links: ['https://www.saulttribe.com/c.pdf'] }).detail).not.toContain('not the government');
	});

	it('never calls a text this site took from an official page or scan the official file', () => {
		expect(trustOf({ key: 'state-statutes/va/a.txt', mediaType: 'text/plain', links: ['https://law.lis.virginia.gov/vacode/1/'] })).toMatchObject({ kind: 'extract', verified: false });
		expect(trustOf({ key: 'treaties/a.txt', mediaType: 'text/plain', links: ['https://www.govinfo.gov/content/pkg/S/pdf/S.pdf#page=94'] })).toMatchObject({ kind: 'ocr', verified: false });
	});

	it('never calls a text taken from a government scan official', () => {
		expect(trustOf({ mediaType: 'text/plain', links: ['https://www.govinfo.gov/link/statute/9/842'], derivedFrom: 'treaties/a.pdf' })).toMatchObject({ kind: 'ocr', verified: false, label: 'Text from the scan, unchecked' });
		// A Federal Register PDF from 1994 on is a digital file, so its text is not called a scan's.
		const notice = (year: number) => trustOf({ mediaType: 'text/plain', links: [`https://www.govinfo.gov/content/pkg/FR-${year}-04-29/pdf/a.pdf`], derivedFrom: 'federal-register/a.pdf' });
		expect(notice(2010)).toMatchObject({ kind: 'pdf-text', verified: false, label: 'Text from the PDF' });
		expect(notice(1985)).toMatchObject({ kind: 'ocr', label: 'Text from the scan, unchecked' });
	});
});

describe('isOpinionCopy', () => {
	const copy = (key: string, mediaType: string, link = `https://${key}`) => ({ key, mediaType, links: [link] });
	it('takes a copy of one opinion', () => {
		expect(isOpinionCopy(copy('supremecourt.gov/opinions/22pdf/21-376_7l48.pdf', 'application/pdf'))).toBe(true);
		expect(isOpinionCopy(copy('cited-pages/t/teague-v-bad-river-band-2000.html', 'text/html', 'https://www.wicourts.gov/html/sc/98/98-3484.htm'))).toBe(true);
	});
	it('leaves out a whole volume, a page that may hold no opinion, and our own page with none in it', () => {
		expect(isOpinionCopy(copy('supremecourt.gov/opinions/boundvolumes/587bv.pdf', 'application/pdf'))).toBe(false);
		expect(isOpinionCopy(copy('supremecourt.gov/opinions/preliminaryprint/591US2PP_web.pdf', 'application/pdf'))).toBe(false);
		expect(isOpinionCopy(copy('cited-pages/v/vi-whyte-v-bockino-2018.html', 'text/html', 'https://supreme.vicourts.org/court_opinions/x'))).toBe(false);
		expect(isOpinionCopy(copy('federal-court-opinions/f-cas/2/0770-01.html', 'text/html', 'https://static.case.law/f-cas/2/html/0770-01.html'))).toBe(false);
	});
});

describe('documentFile', () => {
	it('shows a PDF in the viewer with no reading version', () => {
		const file = documentFile({ key: 'govinfo/a.pdf', mediaType: 'application/pdf', sha256: 'ab', bytes: 2048, links: ['https://www.govinfo.gov/a.pdf'] }, { title: 'T' });
		expect(file).toMatchObject({ shown: 'pdf', extension: '.pdf', size: '2 KB', verify: '/verify?sha256=ab&name=a.pdf', title: 'T' });
		expect(file.reading).toBeUndefined();
	});

	it('gives a text a reading version', () => {
		const file = documentFile({ key: 'okstate/b.txt', mediaType: 'text/plain', sha256: 'ab', bytes: 10, links: ['https://treaties.okstate.edu/b'] }, { title: 'T' });
		expect(file.reading).toEqual({ path: readingPath('okstate/b.txt'), name: 'b' });
	});

	it('offers the scan beside a text for download, with its size and SHA-256', () => {
		const file = documentFile(
			{ key: 'okstate/b.txt', mediaType: 'text/plain', sha256: 'ab', bytes: 10, links: ['https://treaties.okstate.edu/b'] },
			{ title: 'T', scan: { key: 'govinfo/b.pdf', pages: 3, bytes: 4096, sha256: 'cd', name: 'Treaty B.pdf' } }
		);
		expect(file.scan).toMatchObject({ name: 'Treaty B.pdf', pages: 3, size: '4 KB', sha256: 'cd' });
		expect(file.fromScan).toBeUndefined();
	});

	it('marks a text taken from the words of the scan beside it', () => {
		const file = documentFile(
			{ key: 'scan-texts/b.txt', mediaType: 'text/plain', sha256: 'ab', bytes: 10, links: ['https://www.govinfo.gov/b.pdf'], derivedFrom: 'govinfo/b.pdf' },
			{ title: 'T', scan: { key: 'govinfo/b.pdf', pages: 3 } }
		);
		expect(file.fromScan).toBe(true);
		expect(file.scan?.name).toBe('b.pdf');
	});

	it('names a publisher, not its address', () => {
		expect(publisherName('https://www.govinfo.gov/x')).toBe('GovInfo');
	});
});

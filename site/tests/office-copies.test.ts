/**
 * Word and Excel files (Trevor chose "PDF to read, original to download",
 * Dec. 18, 2026): the site shows a PDF made from each file, offers the file
 * itself only when it passed every check (scripts/captures/office_copies.py,
 * research/office-copies/checks.csv), and serves it only as a sandboxed
 * attachment.
 */
import { describe, expect, it } from 'vitest';
import { documentFile } from '../src/lib/document-text.ts';
import { isOfficeFile, officeFileName } from '../src/lib/public-copies.ts';
import { officeChecks, officeOriginals, publicCopies } from '../src/lib/server/content.ts';
import { servePublicCopy, type ServableCopy } from '../src/lib/server/public-copy-serving.ts';
import { sha256Hex } from '#lib/hex-digest.ts';

describe('Word and Excel files', () => {
	it('names an original after its PDF without doubling the extension', () => {
		const word = 'application/msword';
		expect(officeFileName('p8c15_ex_a.doc (a file the Indian Health Manual links).pdf', word)).toBe('p8c15_ex_a (a file the Indian Health Manual links).doc');
		expect(officeFileName('a1b2c3.docx.pdf', 'application/vnd.openxmlformats-officedocument.wordprocessingml.document')).toBe('a1b2c3.docx');
		expect(officeFileName('Tribal Code Title 4.pdf', 'application/vnd.ms-excel')).toBe('Tribal Code Title 4.xls');
	});

	const renderings = publicCopies().filter((copy) => copy.madeFrom);
	const checks = officeChecks();

	it('lists the PDF made from each file, never the file itself', () => {
		expect(publicCopies().some((copy) => isOfficeFile(copy.mediaType))).toBe(false);
		if (checks.size === 0) return;
		expect(renderings.length).toBeGreaterThan(0);
		for (const copy of renderings) {
			expect(copy.mediaType).toBe('application/pdf');
			expect(copy.key).toBe(`${copy.madeFrom?.key}.pdf`);
		}
	});

	it('offers only originals that passed every check', () => {
		for (const original of officeOriginals()) expect(checks.get(original.key)?.verdict).toBe('original');
		for (const copy of renderings) {
			const verdict = checks.get(copy.madeFrom?.key ?? '')?.verdict;
			if (verdict === 'pdf-only') expect(copy.madeFrom?.keptPrivate).toBeTruthy();
		}
	});

	it('serves nothing made from a refused file', () => {
		const refused = [...checks].filter(([, check]) => check.verdict === 'refused').map(([key]) => key);
		for (const key of refused) {
			expect(publicCopies().some((copy) => copy.key === `${key}.pdf` || copy.key === key)).toBe(false);
			expect(officeOriginals().some((original) => original.key === key)).toBe(false);
		}
	});

	it('says in the Download menu why a file is kept private', () => {
		const kept = renderings.find((copy) => copy.madeFrom?.keptPrivate);
		if (!kept) return;
		const file = documentFile(kept, { title: kept.title });
		expect(file.madeFrom?.file).toBeUndefined();
		expect(file.madeFrom?.keptPrivate).toMatch(/^it /);
		expect(file.trust.label).toBe('PDF made from the original');
	});

	it('serves an original as a sandboxed attachment, never inline', async () => {
		const bytes = new TextEncoder().encode('PK\u0003\u0004 a Word file').buffer as ArrayBuffer;
		const original: ServableCopy = {
			key: 'constitutions/sample-nation/0123456789abcdef.docx',
			mediaType: 'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
			sha256: await sha256Hex(bytes),
			bytes: bytes.byteLength,
			links: ['https://sample-nation.example/constitution.docx'],
			name: 'Constitution - Sample Nation.docx'
		};
		const bucket = {
			async get(key: string) {
				if (key !== original.key) return null;
				return { body: new Blob([bytes]).stream(), size: bytes.byteLength, httpEtag: '"etag-1"', customMetadata: { sha256: original.sha256 } };
			},
			async head() {
				return null;
			},
			async put() {
				return null;
			}
		};
		const response = await servePublicCopy(new Request('https://site.test/copies/x'), original, bucket as never, (async () => new Response(null, { status: 404 })) as typeof fetch);
		expect(response.status).toBe(200);
		expect(response.headers.get('content-disposition')).toBe('attachment; filename="Constitution - Sample Nation.docx"');
		expect(response.headers.get('content-security-policy')).toBe("default-src 'none'; sandbox");
		expect(response.headers.get('x-content-type-options')).toBe('nosniff');
	});
});

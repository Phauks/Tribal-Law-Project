import { describe, expect, it } from 'vitest';
import { attachment, checksumFileAddress, downloadExtension, fileExtension, formatName, madeName, savedName, verifyDownload } from '../src/lib/downloads.ts';

const built = new Date('2026-11-23T17:13:44Z');

describe('one download workflow', () => {
	it('saves a file under the name given, its dated address name, or leaves it to the Worker', () => {
		expect(savedName({ address: '/nations/recourse/provisions.csv' }, built)).toBe('dispute-resolution-provisions-2026-11-23.csv');
		expect(savedName({ address: '/help/forms/proof-of-service.docx', name: 'proof-of-service.docx' }, built)).toBe('proof-of-service.docx');
		expect(savedName({ address: '/account/data/download', name: null }, built)).toBeNull();
	});

	it('dates a file made when asked for with the day it was made', () => {
		expect(madeName('stubs.csv', built)).toBe('stubs-2026-11-23.csv');
	});

	it('shows the extension, from the name, the address or as given', () => {
		expect(fileExtension('/a/b.DOCX?x=1')).toBe('.docx');
		expect(downloadExtension({ address: '/nations/recourse/provisions.json' })).toBe('.json');
		expect(downloadExtension({ address: '/events/a/materials/1', name: 'Slides.pdf' })).toBe('.pdf');
		expect(downloadExtension({ address: '/account/data/download', name: null, extension: '.json' })).toBe('.json');
		expect(downloadExtension({ address: '/workspace/uploads/1/file', name: null })).toBe('');
	});

	it('names the format for screen readers', () => {
		expect(formatName({ address: '/copies/list.csv' })).toBe('CSV');
		expect(formatName({ address: '/help/forms/a.docx' })).toBe('Word document');
		expect(formatName({ address: '/events/calendar.ics' })).toBe('Calendar');
		expect(formatName({ address: '/x.json', format: 'CSL JSON' })).toBe('CSL JSON');
		expect(formatName({ address: '/x.odd' })).toBe('ODD');
	});

	it('writes the .sha256 file and Verify File for the saved name', () => {
		const hash = 'a'.repeat(64);
		expect(decodeURIComponent(checksumFileAddress(hash, 'provisions-2026-11-23.csv'))).toBe(`data:text/plain;charset=utf-8,${hash}  provisions-2026-11-23.csv\n`);
		expect(verifyDownload(hash, 'provisions-2026-11-23.csv', '/nations/recourse/provisions.csv')).toBe(`/verify?sha256=${hash}&name=provisions-2026-11-23.csv`);
		expect(verifyDownload(hash, null, '/copies/list.csv')).toBe(`/verify?sha256=${hash}&name=list.csv`);
	});

	it('names a file the Worker hands out the same way', () => {
		expect(attachment('credits-2026-11-23.md')).toBe('attachment; filename="credits-2026-11-23.md"');
		expect(attachment('Diné.pdf')).toBe(`attachment; filename="Dine.pdf"; filename*=UTF-8''Din%C3%A9.pdf`);
	});
});

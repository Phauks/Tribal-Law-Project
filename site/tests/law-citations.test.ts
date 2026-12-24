import { describe, expect, it, vi } from 'vitest';
import { sources } from '#lib/server/content.ts';
import { lawCitation, writtenCitation } from '#lib/server/law-pages.ts';
import { isLawRecord } from '#lib/server/law-records.ts';

vi.mock('virtual:source-citations', () => ({ sourceCitations: {} }));
vi.mock('virtual:essay-library', () => ({ essaysInGit: {} }));
vi.mock('$app/env', () => ({ version: 'test-build' }));
vi.mock('cloudflare:workers', () => ({ env: {}, waitUntil: () => undefined }));

const citationOf = (key: string) => lawCitation(sources().get(key)!);

describe('A law’s citation', () => {
	it('ends with its sentence, not at an abbreviation', () => {
		expect(citationOf('attorney-general-opinion-12-op-atty-gen-132')).toBe("Choctaw Cotton, 12 Op. Att'y Gen. 132 (1867)");
		expect(citationOf('private-law-70-268')).toBe('Act of May 29, 1928, Priv. L. No. 70-268, 45 Stat. 2021 (1928)');
		expect(citationOf('treaty-with-the-navaho-1868')).toMatch(/15 Stat\. 667, reprinted in 2 Charles J\. Kappler, .* 1015 \(1904\)$/);
		expect(writtenCitation('Indigo Book citation: Indian Health Serv., Sample Asset List. Indian Health Service circular, not shown.')).toBe('Indian Health Serv., Sample Asset List');
		expect(writtenCitation('Read on GovInfo.')).toBeUndefined();
	});

	it('gives the year once and the reporter in its short form', () => {
		expect(citationOf('serial-set-02171-00-00-092-0119-0000')).toBe('S. Misc. Doc. No. 119, 48th Cong., 1st Sess. (1884)');
		expect(citationOf('congressional-record-crecb-1973-pt13-5-1')).toBe('119 Cong. Rec. 16652 (1973)');
		expect(citationOf('federal-register-2024-05558')).toBe('89 Fed. Reg. 18963 (2024)');
	});

	it('is never cut off and never repeats its year, for any law', () => {
		const wrong = [...sources().values()].filter(isLawRecord).flatMap((record) => {
			const citation = lawCitation(record);
			return /\b(?:Op|Hum|Rsch|Priv|Nev|Me|Wis|Cal|Ste)$/.test(citation) || /\((\d{4})\) \1$/.test(citation) ? [`${record.key}: ${citation}`] : [];
		});
		expect(wrong).toEqual([]);
	});
});

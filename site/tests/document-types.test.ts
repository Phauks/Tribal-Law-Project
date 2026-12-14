import { readFileSync } from 'node:fs';
import path from 'node:path';
import { describe, expect, it } from 'vitest';
import { documentTypeLabels } from '../src/lib/document-types.ts';

const schema = JSON.parse(readFileSync(path.resolve(__dirname, '../../schemas/source.schema.json'), 'utf8'));

describe('Serial Set document types', () => {
	it('labels every type the schema allows, and no other', () => {
		const allowed: string[] = schema.properties.legislative.properties.document_type.enum;
		expect(Object.keys(documentTypeLabels).sort()).toEqual([...allowed].sort());
	});
});

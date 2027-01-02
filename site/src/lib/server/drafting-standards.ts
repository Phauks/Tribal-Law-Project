/**
 * The drafting standards for the model code, content/drafting-standards/standards.yaml, for the page at /drafting-standards.
 * The Word document and the PDF offered there are written from the same file by scripts/drafting_standards/build_documents.py.
 */
import { readFileSync } from 'node:fs';
import path from 'node:path';
import { parse } from 'yaml';
import { escapeHtml } from '../escape-html.ts';
import { repositoryRoot } from './content.ts';

export interface DraftingRule {
	number: string;
	/** A few words that name the rule, such as "Deadlines". */
	title: string;
	rule: string;
	/** Two asterisks on each side mark bold type, which one rule shows as wording to avoid. */
	avoid?: string;
	use?: string;
	/** Who decides: a script, a reader, or both. */
	test: 'Script' | 'Reader' | 'Both';
	source: string;
}

export interface DraftingStandards {
	title: string;
	author: string;
	revised: string;
	lead: string;
	sections: {
		id: string;
		title: string;
		paragraphs: string[];
		steps?: string[];
		table?: { columns: string[]; rows: string[][] };
		after?: string[];
	}[];
	parts: { number: number; title: string; rules: DraftingRule[] }[];
	/** One invented section, set out the way part 10 asks. */
	sample: { title: string; introduction: string; blocks: ({ kind: 'heading' | 'label' | 'text'; text: string } | { level: 1 | 2 | 3; label: string; text: string })[] };
	/** Each citation is HTML, its title in italics and linked. */
	sources: { name: string; citation: string; link: string }[];
}

/** Straight quotation marks become printed ones. The file keeps the straight ones, which the checker reads. */
export function printedQuotes(text: string): string {
	return text
		.replace(/(^|[\s([])"/g, '$1\u201C')
		.replace(/"/g, '\u201D')
		.replace(/(^|[\s([\u201C])'/g, '$1\u2018')
		.replace(/'/g, '\u2019')
		.replace(/(§+|Rule|Section) (?=\d)/g, '$1\u00A0');
}

function printed<Value>(value: Value): Value {
	if (typeof value === 'string') return printedQuotes(value) as Value;
	if (Array.isArray(value)) return value.map(printed) as Value;
	if (value && typeof value === 'object') return Object.fromEntries(Object.entries(value).map(([key, entry]) => [key, key === 'link' ? entry : printed(entry)])) as Value;
	return value;
}

export function draftingStandards(): DraftingStandards {
	const standards = printed(parse(readFileSync(path.join(repositoryRoot, 'content/drafting-standards/standards.yaml'), 'utf8')) as DraftingStandards);
	return {
		...standards,
		sources: standards.sources.map((source) => ({
			...source,
			citation: escapeHtml(source.citation).replace(/\*([^*]+)\*/, `<a href="${escapeHtml(source.link)}"><cite>$1</cite></a>`)
		}))
	};
}

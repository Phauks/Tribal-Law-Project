/**
 * The site search (Trevor asked on Nov. 22, 2026 for one search box at the
 * top of every page, in place of a search box on each list). The index is a
 * JSON file built with the site, /search/index.json, so search works without
 * a server and offline once the file is saved. Matching follows the tables'
 * rules (src/lib/tables/table-definition.ts): case and accents are ignored,
 * and every word typed must appear, a word of one to four letters only where
 * a word starts, so "GRIC" does not find "agricultural".
 */
import type { RecognitionBadge } from './recognition-badges.ts';
import { foldForSearch } from './tables/table-definition.ts';

export type SearchKind = 'nation' | 'law' | 'state-law' | 'case' | 'person' | 'story' | 'term' | 'reference' | 'page';

export interface SearchEntry {
	kind: SearchKind;
	/** What the result is called, such as a nation's official name. */
	title: string;
	/** Other names that should find it: self-designations, former names, aliases, acronyms. */
	also?: string[];
	/** Those of them it no longer goes by, which a result calls former. */
	former?: string[];
	/**
	 * The sets it belongs to, such as the Marshall Trilogy (content/search/names.yaml)
	 * or what a nation's people are called (content/search/nation-names.yaml),
	 * each as its names: the name shown first, then other names for the set. Any of them finds every member.
	 */
	groups?: string[][];
	/** One line shown under the title, such as the states or a summary. */
	detail?: string;
	/** A nation's recognition badges (src/lib/recognition-badges.ts); none for no federal recognition. */
	badges?: RecognitionBadge[];
	/** A small picture for the result: a nation's seal or logo, where its page may show one. */
	image?: string;
	link: string;
}

export const searchKindLabels: Record<SearchKind, string> = {
	nation: 'Nations and communities',
	law: 'Federal law',
	'state-law': 'State law',
	case: 'Courts and cases',
	person: 'People',
	story: 'Stories',
	term: 'Glossary',
	reference: 'Reference',
	page: 'Pages'
};

export interface SearchResult extends SearchEntry {
	/** The other name that matched, when the title did not. */
	matchedName?: string;
	/** The set whose name matched, by the name shown, when neither the title nor another name did. */
	matchedGroup?: string;
	score: number;
}

/**
 * Folds text for the site search, the names in the index and the words typed alike, so that how a
 * name is typed or pasted does not decide whether it is found:
 *
 * - Apostrophes and the ʻokina are left out: "O’odham", "O'odham" and "Oodham" are one word.
 * - Initialisms lose their periods, so "USC" finds "U.S.C.".
 * - "U.S." is written "united states", "vs." and "versus" "v", "&" "and", "E.O. 13175" "executive
 *   order 13175", and "P.L.", "PL" or "Pub. L. No." before a number "public law". The longer form is
 *   kept because each letter typed is searched: "united sta" must go on finding "United States".
 * - A subsection after a section's number is left out, so "25 U.S.C. § 1911(b)" finds the section.
 * - Other punctuation parts words, except a period or hyphen between digits ("95-608", "2.5").
 */
export function foldForSiteSearch(text: string): string {
	return foldForSearch(text)
		.replace(/[ʻʼʽ‘’'`]/g, '')
		.replace(/(?<![\p{L}\p{N}])(?:\p{L}\.){2,}/gu, (letters) => letters.replaceAll('.', ''))
		.replace(/&/g, ' and ')
		.replace(/\b(?:pub\.?\s*l|public law|p\.?\s*l)\b\.?\s*(?:no\.?\s*)?(?=\d)/g, 'public law ')
		.replace(/\be\.?\s?o\.?\s+(?=\d{4,5}\b)/g, 'executive order ')
		.replace(/\b(?:versus|vs)\b/g, 'v')
		.replace(/\bu\.?\s?s\b/g, 'united states')
		.replace(/(\d[a-z]?)(?:\([a-z0-9]{1,4}\))+/g, '$1')
		.replace(/[^\p{L}\p{N}.-]+/gu, ' ')
		.replace(/(?<!\d)[.-]|[.-](?!\d)/g, ' ')
		.replace(/\s+/g, ' ')
		.trim();
}

/** A first "the" says nothing about a name, so "The Choctaw Nation of Oklahoma" starts with "Choctaw", typed with it or without. */
const withoutFirstThe = (folded: string): string => folded.replace(/^the (?=.)/, '');

/** The words typed, folded as names are, in the order typed. */
export function wordsOf(query: string): string[] {
	return withoutFirstThe(foldForSiteSearch(query)).split(' ').filter(Boolean);
}

/** Whether a typed word is looked for only where a word starts. Inside other words, a few letters find mostly accidents: "map" in "roadmap", "Lara" in "Clara". Digits are looked for anywhere, so "638" finds "93-638". */
export const onlyAtWordStart = (word: string): boolean => /^[a-z]{1,4}$/.test(word);

/** The words typed, as names are searched for them. */
export interface TypedWords {
	/** Each word, with a space before it when it counts only where a word starts. */
	needles: string[];
	words: string[];
	phrase: string;
}

export function typedWords(words: string[]): TypedWords {
	return { needles: words.map((word) => (onlyAtWordStart(word) ? ` ${word}` : word)), words, phrase: words.join(' ') };
}

/** A name folded once, so typing does not fold it again. */
export interface FoldedName {
	name: string;
	/** The folded name with a space before and after, so " word " finds a whole word and " word" the start of one. */
	folded: string;
}

/** An entry with its names folded, made once per index (folding every name on every keystroke made typing lag). */
export interface PreparedEntry {
	entry: SearchEntry;
	title: FoldedName;
	also: FoldedName[];
	groups: { shown: string; names: FoldedName[] }[];
	/** The title, other names and detail line folded together, with a space before and after; empty when there is no detail line. */
	everything: string;
}

function foldName(name: string): FoldedName {
	return { name, folded: ` ${withoutFirstThe(foldForSiteSearch(name))} ` };
}

/** An entry with its names folded: what the search on the device keeps, and what the server's search tables hold (src/lib/server/search-tables.ts). */
export function prepare(entry: SearchEntry): PreparedEntry {
	return {
		entry,
		title: foldName(entry.title),
		also: (entry.also ?? []).map(foldName),
		groups: (entry.groups ?? []).map((names) => ({ shown: names[0], names: names.map(foldName) })),
		everything: entry.detail ? ` ${foldForSiteSearch(`${entry.title} ${(entry.also ?? []).join(' ')} ${entry.detail}`)} ` : ''
	};
}

/** The prepared entries for each index, made the first time it is searched. */
const preparedIndexes = new WeakMap<SearchEntry[], PreparedEntry[]>();

function prepared(entries: SearchEntry[]): PreparedEntry[] {
	let list = preparedIndexes.get(entries);
	if (!list) {
		list = entries.map(prepare);
		preparedIndexes.set(entries, list);
	}
	return list;
}

/** Entries folded between pauses, so preparing a large index never holds the page still for long. */
const entriesPerStep = 1000;

/**
 * Folds an index's names ahead of its first search, a part at a time with a
 * pause between parts, so typing stays smooth while it runs. The masthead's
 * panel keeps showing the server's answers until it is done.
 */
export async function prepareSearchIndex(entries: SearchEntry[]): Promise<void> {
	if (preparedIndexes.has(entries)) return;
	const list: PreparedEntry[] = [];
	for (let start = 0; start < entries.length; start += entriesPerStep) {
		for (const entry of entries.slice(start, start + entriesPerStep)) list.push(prepare(entry));
		await new Promise((resolve) => setTimeout(resolve, 0));
	}
	preparedIndexes.set(entries, list);
}

/** What an other name, a set's name and the detail line take off, or score. The server's search uses the same numbers (src/lib/server/search-tables.ts). */
export const otherNamePenalty = 2;
export const setPenalty = 8;
export const detailScore = 10;

/**
 * How well folded text matches the words typed, 0 when a word is missing. From best to least: the whole
 * name, a year after it aside ("Indian Child Welfare Act" for the act "of 1978"); its first words; the
 * same words together inside it; all of them as whole words; its first letters, while a word is still
 * being typed; the start of some word for each; and letters inside words. The server's search scores by
 * the same rules in SQL (src/lib/server/search-tables.ts), so a change here is a change there.
 */
export function matchScore(folded: string, { needles, words, phrase }: TypedWords): number {
	if (!needles.every((needle) => folded.includes(needle))) return 0;
	const together = folded.indexOf(` ${phrase} `);
	if (together === 0) return /^(?:(?:of )?\d{4} )?$/.test(folded.slice(phrase.length + 2)) ? 100 : 80;
	if (together > 0) return 70;
	if (words.every((word) => folded.includes(` ${word} `))) return 65;
	if (folded.startsWith(` ${phrase}`)) return 62;
	if (words.every((word) => folded.includes(` ${word}`))) return 60;
	return 25;
}

/**
 * The entries that match, best first. Each takes the score of the name that
 * matches best: a match on another name counts a little less than one on the
 * title, and one on the name of a set the entry belongs to less again; a
 * match on the detail line alone comes last. Ties keep the index's order,
 * which puts what more readers look for first within each kind
 * (src/lib/server/search-index.ts). The names are folded the first time an
 * index is searched, so an index must not be changed after it is first
 * searched.
 */
export function searchEntries(entries: SearchEntry[], query: string): SearchResult[] {
	const words = wordsOf(query);
	if (words.length === 0) return [];
	const typed = typedWords(words);
	const results: SearchResult[] = [];
	for (const item of prepared(entries)) {
		let score = matchScore(item.title.folded, typed);
		let matchedName: string | undefined;
		let matchedGroup: string | undefined;
		for (const name of item.also) {
			const alsoScore = matchScore(name.folded, typed) - otherNamePenalty;
			if (alsoScore > score) {
				score = alsoScore;
				matchedName = name.name;
			}
		}
		for (const group of item.groups) {
			for (const name of group.names) {
				const groupScore = matchScore(name.folded, typed) - setPenalty;
				if (groupScore > score) {
					score = groupScore;
					matchedName = undefined;
					matchedGroup = group.shown;
				}
			}
		}
		if (score <= 0 && item.everything && typed.needles.every((needle) => item.everything.includes(needle))) score = detailScore;
		if (score > 0) results.push({ ...item.entry, matchedName, matchedGroup, score });
	}
	return results.sort((first, second) => second.score - first.score);
}

/** The other name to show beside a result found by one, unless the result's title or own line already gives it, as the line gives a citation. */
export function otherNameToShow(result: Pick<SearchResult, 'title' | 'matchedName' | 'detail'>): string | undefined {
	return result.matchedName && !result.detail?.includes(result.matchedName) && !result.title.includes(result.matchedName) ? result.matchedName : undefined;
}

/** Why a result matches when its title doesn't show it: the other name that found it, or what its set is called. */
export function matchNote(result: Pick<SearchResult, 'title' | 'matchedName' | 'matchedGroup' | 'former' | 'detail'>): string | undefined {
	const name = otherNameToShow(result);
	if (!name) return result.matchedGroup;
	return `${result.former?.includes(name) ? 'formerly' : 'also'} called ${name}`;
}

let indexRequest: Promise<SearchEntry[]> | undefined;

/**
 * The search index, fetched once per visit and shared by the masthead's
 * search panel and the search page. A failed fetch is forgotten so the next
 * try fetches again.
 */
export function loadSearchIndex(): Promise<SearchEntry[]> {
	indexRequest ??= fetch('/search/index.json')
		.then((response) => {
			if (!response.ok) throw new Error(`${response.status}`);
			return response.json() as Promise<SearchEntry[]>;
		})
		.catch((problem: unknown) => {
			indexRequest = undefined;
			throw problem;
		});
	return indexRequest;
}

/**
 * Finding words in a PDF for "Find in this document" (DocumentText.svelte,
 * PdfViewer.svelte). The viewer draws only the pages near the screen, so a
 * search of the page's own text missed every word on a page not drawn yet,
 * and said "No matches" for a name printed 71 times (Dec. 23, 2026). Each
 * page's words are read from the file instead.
 *
 * A PDF gives a line as several pieces, so a phrase is looked for across
 * them: pieces are joined, a line's end reads as a space, and a word the
 * printer broke with a hyphen at a line's end is read whole.
 */

/** One piece of a page's words, as pdf.js gives it. */
export interface WordPiece {
	text: string;
	/** A line of the page ends after it. */
	endsLine: boolean;
}

/** A page's words joined for searching, each character with the piece and place it came from. */
export interface JoinedWords {
	text: string;
	places: { piece: number; offset: number }[];
}

/** Where a match starts, and the last character in it. */
export interface WordMatch {
	first: { piece: number; offset: number };
	last: { piece: number; offset: number };
}

/** A page's pieces as one searchable text, in lower case with single spaces. */
export function joinedWords(pieces: WordPiece[]): JoinedWords {
	const characters: string[] = [];
	const places: JoinedWords['places'] = [];
	const add = (character: string, piece: number, offset: number) => {
		characters.push(character);
		places.push({ piece, offset });
	};
	for (const [piece, { text, endsLine }] of pieces.entries()) {
		for (let offset = 0; offset < text.length; offset++) {
			if (/\s/.test(text[offset])) {
				if (characters.length > 0 && characters.at(-1) !== ' ') add(' ', piece, offset);
				continue;
			}
			// A letter that becomes two in lower case keeps its one place for both.
			for (const letter of text[offset].toLocaleLowerCase('en-US')) add(letter, piece, offset);
		}
		if (!endsLine || characters.length === 0 || characters.at(-1) === ' ') continue;
		const next = pieces.slice(piece + 1).find((other) => other.text.trim());
		if (characters.at(-1) === '-' && /\p{L}/u.test(characters.at(-2) ?? '') && /^\s*\p{Ll}/u.test(next?.text ?? '')) {
			characters.pop();
			places.pop();
		} else add(' ', piece, Math.max(0, text.length - 1));
	}
	return { text: characters.join(''), places };
}

/** Every place a page's words hold what the reader typed. */
export function matchesIn(words: JoinedWords, term: string): WordMatch[] {
	const wanted = term.toLocaleLowerCase('en-US').replace(/\s+/g, ' ').trim();
	if (!wanted) return [];
	const found: WordMatch[] = [];
	for (let at = words.text.indexOf(wanted); at >= 0; at = words.text.indexOf(wanted, at + wanted.length)) {
		found.push({ first: words.places[at], last: words.places[at + wanted.length - 1] });
	}
	return found;
}

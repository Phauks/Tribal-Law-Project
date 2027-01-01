/** The text with its first letter a capital and the rest as given: "court of appeals" reads "Court of appeals". */
export function capitalized(text: string): string {
	return text.charAt(0).toLocaleUpperCase('en-US') + text.slice(1);
}

/** A count with its noun: "1 page", "2,400 pages". */
export function counted(count: number, one: string, many: string): string {
	return `${count.toLocaleString('en-US')} ${count === 1 ? one : many}`;
}

/** A file format or other name with "a" or "an", as it is said aloud: "a PDF", "an ODT", "an HTML", "a Markdown". */
export function withArticle(name: string): string {
	const spelledOut = /^[A-Z]{2,}\b/.test(name);
	return `${(spelledOut ? /^[AEFHILMNORSX]/ : /^[AEIO]/i).test(name) ? 'an' : 'a'} ${name}`;
}

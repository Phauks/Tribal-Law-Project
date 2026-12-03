/** The text with its first letter a capital and the rest as given: "court of appeals" reads "Court of appeals". */
export function capitalized(text: string): string {
	return text.charAt(0).toLocaleUpperCase('en-US') + text.slice(1);
}

/** A count with its noun: "1 page", "2,400 pages". */
export function counted(count: number, one: string, many: string): string {
	return `${count.toLocaleString('en-US')} ${count === 1 ? one : many}`;
}

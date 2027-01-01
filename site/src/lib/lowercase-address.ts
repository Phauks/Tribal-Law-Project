/**
 * The site's addresses are in lower case, so /About and /glossary/ADR open no
 * page. This gives the address to try instead for one that opened nothing:
 * the same address in lower case, or undefined when it has no capitals, or
 * when it names a file or a copy, whose names keep their capitals.
 */
export function lowercaseAddress(path: string): string | undefined {
	if (!/^\/[A-Za-z0-9/_-]+$/.test(path) || path.startsWith('/copies/')) return undefined;
	const lower = path.toLowerCase();
	return lower === path || lower.startsWith('//') ? undefined : lower;
}

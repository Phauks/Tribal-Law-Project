/**
 * A law's or case's name with its citation, for the browser's title and the page's description. Many records share a name
 * ("Indian Gaming", "United States v. Washington"), so the name alone does not say which page a tab or a bookmark holds
 * (WCAG 2.2, 2.4.2). Whichever of the two already holds the other stands alone.
 */
export function nameWithCitation(name: string, citation: string | undefined): string {
	if (!citation || name.includes(citation)) return name;
	return citation.includes(name) ? citation : `${name}, ${citation}`;
}

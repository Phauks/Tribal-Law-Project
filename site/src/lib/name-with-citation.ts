/**
 * A law's or case's name with its citation, for the browser's title and the page's description. Many records share a name
 * ("Indian Gaming", "United States v. Washington"), so the name alone does not say which page a tab or a bookmark holds
 * (WCAG 2.2, 2.4.2). Whichever of the two already holds the other stands alone.
 */
export function nameWithCitation(name: string, citation: string | undefined): string {
	if (!citation || name.includes(citation)) return name;
	return citation.includes(name) ? citation : `${name}, ${citation}`;
}

/**
 * A source document's name for its page's title, told apart from others of
 * the same name: with its citation, with the nation whose document it is
 * ("Constitution, Ponca Tribe of Nebraska"), or, for a page of the Federal
 * Register that has neither, with the document number its file is named by.
 */
export function copyPageName(copy: { key: string; title: string; citation?: string; nations?: { name: string }[] }): string {
	// A citation that only repeats the title ends in a period of its own, as "Constitution." does.
	const name = copy.citation === `${copy.title}.` ? copy.title : nameWithCitation(copy.title, copy.citation);
	const [nation, ...others] = copy.nations ?? [];
	if (nation && others.length === 0) return name.includes(nation.name) ? name : `${name}, ${nation.name}`;
	const document = copy.citation ? undefined : /^federal-register\/(?:\d{4}\/)?([A-Za-z0-9-]+)\.pdf$/.exec(copy.key)?.[1];
	return document ? `${name}, FR Doc. ${document}` : name;
}

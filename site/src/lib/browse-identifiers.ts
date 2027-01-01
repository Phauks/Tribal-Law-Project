/**
 * The collections with a browsing page of their own (src/lib/server/browse-collections.ts),
 * by the section whose address they sit under and their last part of the
 * address: /laws/executive-orders, /nations/codes, /state-law/statutes,
 * /cases/federal-courts. Each is the Statistics registry's collection of
 * that identifier (src/lib/server/collections.ts), so its card opens it
 * (Trevor, Dec. 18, 2026: a card should open the collection's own page, and
 * "if no page exists, we should create that page"). Kept plain, for the
 * address matchers (src/params.ts), which run in the browser too.
 */
export const browsePages = {
	laws: {
		'executive-orders': 'executive-orders',
		treaties: 'treaties',
		statutes: 'federal-statutes',
		'concurrent-resolutions': 'concurrent-resolutions',
		'water-rights-settlements': 'water-rights-settlements',
		regulations: 'federal-regulations',
		'regulation-sections': 'regulation-sections',
		'federal-register': 'federal-register-notices',
		'repatriation-notices': 'repatriation-notices',
		acknowledgment: 'federal-acknowledgment',
		'solicitor-opinions': 'solicitor-opinions',
		'attorney-general-opinions': 'attorney-general-opinions',
		'gaming-commission': 'national-indian-gaming-commission',
		'indian-affairs-manual': 'indian-affairs-manual',
		'indian-health-manual': 'indian-health-manual',
		'commissioner-reports': 'commissioner-reports',
		'accountability-office-reports': 'accountability-office-reports',
		'inspector-general-reports': 'inspector-general-reports',
		films: 'indian-affairs-films',
		'serial-set': 'serial-set',
		'floor-debate': 'floor-debate',
		hearings: 'congressional-hearings',
		'committee-reports': 'committee-reports',
		'committee-prints': 'committee-prints',
		'research-service-reports': 'congressional-research-service-reports',
		'american-state-papers': 'american-state-papers'
	},
	nations: {
		constitutions: 'tribal-constitutions',
		codes: 'tribal-codes',
		compacts: 'intergovernmental-agreements',
		'oklahoma-agreements': 'oklahoma-state-tribal-agreements',
		'approved-laws': 'approved-nation-laws',
		'historic-laws': 'historic-nation-laws',
		'document-histories': 'governing-documents'
	},
	'state-law': {
		statutes: 'state-statutes',
		regulations: 'state-regulations',
		'attorney-general-opinions': 'state-attorney-general-opinions',
		'indian-affairs-reports': 'state-indian-affairs-reports',
		territories: 'territorial-laws'
	},
	cases: {
		'supreme-court': 'supreme-court-cases',
		'supreme-court-recordings': 'supreme-court-recordings',
		'federal-courts': 'federal-court-opinions',
		'appeals-court-recordings': 'appeals-court-recordings',
		'state-courts': 'state-court-opinions',
		'tribal-courts': 'tribal-court-opinions',
		'indian-claims-commission': 'indian-claims-commission',
		'indian-appeals': 'interior-board-of-indian-appeals',
		'land-appeals': 'interior-board-of-land-appeals',
		'interior-decisions': 'interior-decisions',
		'other-courts': 'other-court-cases'
	}
} as const;

export type BrowseSection = keyof typeof browsePages;

type PagesOf<Section extends BrowseSection> = (typeof browsePages)[Section];

export type BrowseIdentifier = { [Section in BrowseSection]: PagesOf<Section>[keyof PagesOf<Section>] }[BrowseSection];

/** Every browsed collection's identifier, with the address of its page. */
export const browsePaths: Record<BrowseIdentifier, string> = Object.fromEntries(
	Object.entries(browsePages).flatMap(([section, pages]) => Object.entries(pages).map(([segment, identifier]) => [identifier, `/${section}/${segment}`]))
) as Record<BrowseIdentifier, string>;

/**
 * Where a browsed collection's old list on the Statistics page moved to
 * (/stats/treaties to /laws/treaties), or undefined for any other address.
 * The Worker sends the reader on itself (src/hooks.server.ts): a redirect
 * built as a file reaches only another built file, and these pages are drawn
 * by the Worker, so readers of the old address got "Page not found".
 */
export function movedStatisticsList(pathname: string): string | undefined {
	const identifier = /^\/stats\/([a-z0-9-]+)\/?$/.exec(pathname)?.[1];
	return identifier !== undefined && Object.hasOwn(browsePaths, identifier) ? browsePaths[identifier as BrowseIdentifier] : undefined;
}

export const browseIdentifiers = Object.keys(browsePaths) as BrowseIdentifier[];

/** The collection browsed at /<section>/<segment>, if any. */
export function browseIdentifierAt(section: BrowseSection, segment: string): BrowseIdentifier | undefined {
	const pages = browsePages[section] as Record<string, BrowseIdentifier>;
	return Object.hasOwn(pages, segment) ? pages[segment] : undefined;
}

/** The last parts of the addresses browsed under /nations/, which are not nations' own pages (src/lib/restricted-pages.ts, tools/nation-page-changes-worker.js). */
export const nationsBrowseSegments = Object.keys(browsePages.nations);

/** The collection a law page's record kind is browsed in, for the page's previous and next. */
const browsedKinds: Record<string, BrowseIdentifier> = { 'executive-order': 'executive-orders' };

export const browseCollectionOfKind = (kind: string): BrowseIdentifier | undefined => browsedKinds[kind];

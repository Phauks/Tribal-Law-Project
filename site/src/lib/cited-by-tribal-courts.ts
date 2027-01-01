/**
 * The Tribal court opinions that cite a case, as its page lists them under
 * "Cited by Tribal courts" (Trevor chose the list grouped by nation on Jan. 1,
 * 2027, design/cited-by-tribal-courts/, A). The list is worked out when the
 * site is built (src/lib/server/cited-by-tribal-courts.ts). What nations have
 * since asked the site not to show is taken off when a reader opens the page
 * (src/routes/cases/[id]/+page.server.ts).
 */
import { levelOf, type SiteRestrictions } from './restricted-files.ts';

/** One printing of an opinion in a reporter. Some Navajo opinions are in both reporters. */
export interface OpinionPrinting {
	/** The copy's key in the bucket (src/lib/public-copies.ts). */
	key: string;
	citation: string;
	/** The opinion's page on this site, or where the original is kept for one the nation asked to cite only. Empty when there is nothing to link to. */
	link: string;
	/** The Caselaw Access Project's own page of it. Empty for a redacted opinion. */
	original: string;
}

export interface CitingOpinion {
	name: string;
	/** The court as a citation shortens it: "Navajo Nation Sup. Ct.". */
	court: string;
	/** YYYY-MM-DD, or less when the opinion does not show the day. */
	decided: string;
	printings: OpinionPrinting[];
}

/** The opinions of the courts of one nation, or of nations that share a court. */
export interface CitingNations {
	nations: { id: string; name: string; /** Its page, when it has one. */ link?: string }[];
	opinions: CitingOpinion[];
}

export interface CitedByTribalCourts {
	groups: CitingNations[];
	/** The years of the oldest and newest opinion the site has to look in, for the line under the list. */
	years: [first: string, last: string];
}

const nationsName = (group: CitingNations) => group.nations.map((nation) => nation.name).join(', ');

/** Nations with the most opinions first, then by name. Each nation's opinions newest first. */
export function inOrder(groups: CitingNations[]): CitingNations[] {
	return groups
		.map((group) => ({ ...group, opinions: [...group.opinions].sort((one, other) => other.decided.localeCompare(one.decided) || one.name.localeCompare(other.name)) }))
		.sort((one, other) => other.opinions.length - one.opinions.length || nationsName(one).localeCompare(nationsName(other)));
}

export function citingOpinionCount(list: CitedByTribalCourts | undefined): number {
	return (list?.groups ?? []).reduce((sum, group) => sum + group.opinions.length, 0);
}

/** A nation with more opinions than this shows the newest few, with a button for the rest. */
const shownWhole = 6;
const shownAtFirst = 5;

/** How many of a nation's opinions show before a reader asks for all. */
export function shownCount(total: number): number {
	return total > shownWhole ? shownAtFirst : total;
}

/** The list without the opinions nations hid. One a nation asked to cite only links to its original. Undefined when nothing is left. */
export function withoutRestricted(list: CitedByTribalCourts | undefined, restrictions: SiteRestrictions | undefined): CitedByTribalCourts | undefined {
	if (!list || !restrictions) return list;
	const groups = list.groups
		.map((group) => ({
			...group,
			opinions: group.opinions.flatMap((opinion) => {
				const printings = opinion.printings.flatMap((printing) => {
					const level = levelOf(restrictions, `copy:${printing.key}`);
					if (level === 'hide') return [];
					return [level === 'cite' ? { ...printing, link: printing.original } : printing];
				});
				return printings.length > 0 ? [{ ...opinion, printings }] : [];
			})
		}))
		.filter((group) => group.opinions.length > 0);
	return groups.length > 0 ? { ...list, groups: inOrder(groups) } : undefined;
}

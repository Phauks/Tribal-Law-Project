/**
 * Which side a Justice took in a case, for the colored vote tags in the
 * Supreme Court tables (Trevor, Dec. 18, 2026: "color cordination to the
 * tables ... it will be easier to identify their standing on the issues").
 * Read from a case record's supreme_court.justices[] vote and opinion.
 *
 * Each side has its own mark (VoteTag.svelte), the same marks the Justice
 * timelines draw (VoteMark.svelte): a dot for the majority, a cross for a
 * dissent, a dash for took no part and a dotted ring where the record does
 * not say. A concurrence is a vote with the majority, so it keeps the dot in
 * its own color; a Justice who dissented in part shows both the dot and the
 * cross. The words always stand beside the mark, so no reader needs the
 * color (DESIGN.md, "Color vision").
 */
export type VoteSide = 'majority' | 'concurring' | 'partly' | 'dissent' | 'none' | 'unknown' | 'other';

/** The key above each table, in this order. */
export const voteSideLabels: Record<Exclude<VoteSide, 'unknown' | 'other'>, string> = {
	majority: 'Majority',
	concurring: 'Concurring',
	partly: 'Partly dissenting',
	dissent: 'Dissent',
	none: 'Took no part or not recorded'
};

/** The side from a record's vote ("majority", "minority", "none", "not recorded") and opinion type. */
export function voteSide(vote: string | undefined, opinion?: string): VoteSide {
	if (opinion === 'in chambers') return 'other';
	if (opinion?.includes('dissent in part')) return 'partly';
	if (vote === 'minority') return 'dissent';
	if (opinion?.includes('concurrence')) return 'concurring';
	if (vote === 'majority') return 'majority';
	if (vote === 'none') return 'none';
	return 'unknown';
}

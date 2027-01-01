/**
 * The shapes of a code's outline as pages and the side column show it: Title
 * 25 of the United States Code today, and meant for 25 C.F.R. and the model
 * codes later (Trevor chose on Nov. 27, 2026 to browse Title 25 with its
 * outline in the side column, design/title-25-navigation, option A, and said
 * its structure may become the basis for the model codes' navigation).
 *
 * Plain types only: shared by the server (src/lib/server/code-outline.ts),
 * the pages and the side column.
 */

/** Where a section stands in the current edition. */
export type SectionStatus = 'in force' | 'repealed' | 'moved' | 'omitted' | 'renumbered' | 'vacant' | 'reserved';

/** The word a status shows as, on a label that does not rely on color. */
export const statusLabels: Record<SectionStatus, string> = {
	'in force': 'In force',
	repealed: 'Repealed',
	moved: 'Moved',
	omitted: 'Omitted',
	renumbered: 'Renumbered',
	vacant: 'Vacant',
	reserved: 'Reserved'
};

/** One row of a code's outline in the side column: a subchapter that folds, or a section. */
export interface CodeTreeItem {
	/** "§ 5321", "§§ 212–228", "Subchapter I" */
	number: string;
	/** The section's heading, or the subchapter's name; for a run no longer in force, its status. */
	label: string;
	link?: string;
	/** Not in force: shown quieter. */
	gone?: boolean;
	/** The page being read. */
	current?: boolean;
	/** For a subchapter or part: how many of its sections are in force. */
	count?: number;
	/** For a subchapter or part: open when the page is in it. */
	open?: boolean;
	/** A section with no page here, such as a state statute that is not Indian law: the link opens the official site. */
	external?: boolean;
	children?: CodeTreeItem[];
}

/**
 * The level above the outline, which its first row opens in the side column
 * the way a file list opens the folder above (Trevor chose on Dec. 3, 2026,
 * design/left-nav-title-25/file-row): on a chapter's page or a section's
 * page, the title's chapters.
 */
export interface CodeLevelUp {
	/** The first row's words: "All chapters". */
	label: string;
	/** The level's name, which heads the column while it is open: "Title 25. Indians". */
	title: string;
	/** Its rows; the one holding the page being read is `current`, and opens the outline again. Groups fold, as in the outline. */
	items: CodeTreeItem[];
	/** Rows end with an arrow into the level (Title 25's chapters); a state code's rows, which may leave the site, have none. */
	drill?: boolean;
}

/** The outline the side column shows in place of a family's flat pages. */
export interface CodeTree {
	/** The box at the top that finds a section by number or words. */
	find: { label: string; link: string };
	items: CodeTreeItem[];
	up?: CodeLevelUp;
	/** Numbers too long for a column of their own ("§ 25.25.101"): each row reads as one line, its name wrapping under the number. */
	flow?: boolean;
}

/** The page before or after, for the previous and next links. */
export interface Neighbor {
	/** "§ 5310", "Chapter 5" */
	number: string;
	heading: string;
	link: string;
	/** The level it is in, when that is not the page's own: "Chapter 91". */
	where?: string;
}

/** One row of a chapter's contents on its page, under its subchapter or part. */
export interface ContentsRow {
	label: string;
	heading: string;
	link?: string;
	status: SectionStatus;
	/** The law that repealed it, where it moved, or why it was omitted, in the Code's own words. */
	note?: string;
	movedTo?: { label: string; link?: string };
}

export interface ContentsGroup {
	/** "Subchapter I", "Part A"; empty for the sections before the first subchapter. */
	label: string;
	heading: string;
	/** Its anchor on the chapter's page. */
	anchor?: string;
	inForce: number;
	/** A part within a subchapter: shown one step in. */
	part?: boolean;
	rows: ContentsRow[];
}

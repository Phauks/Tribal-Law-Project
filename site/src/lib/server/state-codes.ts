/**
 * Where each state statute sits in its state's code (Trevor approved the
 * design on Dec. 18, 2026, design/state-statute-outline): the same layout as
 * a Title 25 section's page (code-outline.ts), with the code's levels in the
 * trail, the whole chapter in the side column (sections without a page of
 * their own open the official site), the title's parts and chapters one row
 * up, and the state's Indian law sections before and after.
 *
 * Read from content/law/state-codes/<state>.json, which
 * scripts/law/state_statutes/outline.py writes from a whole reading of each
 * code. A state with no outline yet keeps the plain law page.
 */
import { existsSync, readdirSync, readFileSync } from 'node:fs';
import path from 'node:path';
import type { CodeTree, CodeTreeItem, Neighbor, SectionStatus } from '../code-outline.ts';
import type { SectionReferences } from '../reading-text.ts';
import type { PageFamily } from '../site-sections.ts';
import { repositoryRoot } from './content.ts';

interface CodeLevel {
	kind: string;
	number: string;
	name: string;
	count: number;
	/** The official page of the level's first section, for a level without Indian law. */
	url?: string;
	children?: CodeEntry[];
}

interface CodeSection {
	kind: 'Section';
	/** The number as the adapter keeps it: "7:5411", "25.25.101". */
	number: string;
	/** "§ 5411" */
	label: string;
	heading: string;
	status: string;
	url: string;
	/** The record of an Indian law section, which has a page here. */
	key?: string;
}

type CodeEntry = CodeLevel | CodeSection;

export interface StateCode {
	state: string;
	name: string;
	/** "Delaware Code" */
	code: string;
	short: string;
	edition: number;
	author: string;
	/** The level the side column lists whole: "Chapter", or "Chapter" and "Article". */
	unit: string[];
	/** How the code's text cites its sections (the adapter's REFERENCE), for links in a section's text. */
	reference?: { pattern: string; official: string };
	records: number;
	placed: number;
	children: CodeEntry[];
}

/** One Indian law section as placed: its code, the levels above it, and its place among the state's Indian law sections. */
interface Placed {
	code: StateCode;
	levels: CodeLevel[];
	section: CodeSection;
	order: number;
}

const isSection = (entry: CodeEntry): entry is CodeSection => entry.kind === 'Section';

let cache: { codes: StateCode[]; byKey: Map<string, Placed>; byState: Map<string, Placed[]> } | undefined;

function load() {
	if (cache) return cache;
	const folder = path.join(repositoryRoot, 'content/law/state-codes');
	const codes: StateCode[] = existsSync(folder)
		? readdirSync(folder)
				.filter((name) => name.endsWith('.json'))
				.sort()
				.map((name) => JSON.parse(readFileSync(path.join(folder, name), 'utf8')) as StateCode)
		: [];
	const byKey = new Map<string, Placed>();
	const byState = new Map<string, Placed[]>();
	for (const code of codes) {
		const placed: Placed[] = [];
		const walk = (entries: CodeEntry[], levels: CodeLevel[]) => {
			for (const entry of entries) {
				if (isSection(entry)) {
					if (entry.key && !byKey.has(entry.key)) {
						const item = { code, levels, section: entry, order: placed.length };
						placed.push(item);
						byKey.set(entry.key, item);
					}
				} else if (entry.children) walk(entry.children, [...levels, entry]);
			}
		};
		walk(code.children, []);
		byState.set(code.state, placed);
	}
	cache = { codes, byKey, byState };
	return cache;
}

const slug = (text: string) => text.toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, '');

/** The code's own page, which lists its Indian law sections under their titles and chapters. */
export const stateCodeLink = (code: Pick<StateCode, 'name'>) => `/state-law/statutes/${slug(code.name)}`;
/** A level's anchor on its code's page: "title-7-chapter-54". */
const anchorOf = (levels: CodeLevel[]) => levels.map((level) => slug(`${level.kind} ${level.number || level.name}`)).join('-');
/** "Title 7", or for a level the code names without a number, its name as cited: Maryland's "Family Law Article". */
const levelLabel = (level: CodeLevel) =>
	level.number ? `${level.kind} ${level.number}` : level.name ? (level.name.endsWith(level.kind) ? level.name : `${level.name} ${level.kind}`) : level.kind;
const shortKinds: Record<string, string> = { Article: 'Art.', Chapter: 'Ch.', Subchapter: 'Subch.', Part: 'Pt.', Subtitle: 'Subt.', Title: 'Tit.' };
const shortLabel = (level: CodeLevel) => (level.number ? `${shortKinds[level.kind] ?? level.kind} ${level.number}` : levelLabel(level));
/** A row's name beside its label, unless the label already is the name. */
const rowName = (level: CodeLevel) => (level.number ? level.name : '');
const levelName = (level: CodeLevel) => (level.name && level.number ? `${levelLabel(level)}. ${level.name}` : levelLabel(level));
const sectionLink = (section: CodeSection) => (section.key ? `/laws/${section.key}` : section.url);
const plural = (kind: string) => (kind.endsWith('y') ? `${kind.slice(0, -1)}ies` : kind.endsWith('s') ? kind : `${kind}s`);
const statusOf = (status: string): SectionStatus => (status === 'live' ? 'in force' : status === 'reserved' ? 'reserved' : 'repealed');
const isLive = (section: CodeSection) => section.status === 'live';
/** Levels the trail leaves to the "In …" line: a subtitle or part between title and chapter, and a group of chapters. */
const between = new Set(['Subtitle', 'Part', 'Subpart']);
const trailSkips = new Set(['Chapters']);

/** The level the side column lists whole: the deepest level named as the code's unit, or the level just above the section. */
function unitIndex(code: StateCode, levels: CodeLevel[]): number {
	const units = new Set(code.unit.map((kind) => kind.toLowerCase()));
	for (let index = levels.length - 1; index >= 0; index--) if (units.has(levels[index].kind.toLowerCase())) return index;
	return levels.length - 1;
}

/** A unit's rows for the side column: its own levels fold, its sections list in order, runs of repealed sections read as one row. */
function unitRows(entries: CodeEntry[], current: CodeSection | undefined, levels: CodeLevel[], code: StateCode): CodeTreeItem[] {
	const rows: (CodeTreeItem & { run?: CodeSection[] })[] = [];
	for (const entry of entries) {
		if (isSection(entry)) {
			const here = entry === current;
			if (isLive(entry) || here || entry.key) {
				rows.push({ number: entry.label, label: isLive(entry) ? entry.heading || '' : 'Repealed', link: sectionLink(entry), current: here || undefined, gone: !isLive(entry) || undefined, external: !entry.key || undefined });
			} else {
				const last = rows.at(-1);
				if (last?.run) last.run.push(entry);
				else rows.push({ number: '', label: '', gone: true, link: entry.url, external: true, run: [entry] });
			}
		} else {
			const inside = current !== undefined && contains(entry, current);
			rows.push({
				number: levelLabel(entry),
				label: rowName(entry),
				link: `${stateCodeLink(code)}#${anchorOf([...levels, entry])}`,
				count: entry.count || undefined,
				open: inside || undefined,
				children: unitRows(entry.children ?? [], current, [...levels, entry], code)
			});
		}
	}
	return rows.map(({ run, ...row }) => {
		if (!run) return row;
		// "§ 5411" or, in Louisiana's Children's Code, "Art. 1019".
		const article = /^Art\.\s*/.test(run[0].label);
		const bare = (label: string) => label.replace(/^(?:§+|Art\.)\s*/, '');
		const first = bare(run[0].label);
		const last = bare(run.at(-1)!.label);
		// "§§ 25.25.010–100", as a code prints a run, when both ends share all but the last part.
		const stem = first.slice(0, first.lastIndexOf('.') + 1);
		const end = stem && last.startsWith(stem) ? last.slice(stem.length) : last;
		const [one, many] = article ? ['Art.', 'Arts.'] : ['§', '§§'];
		return { ...row, number: first === last ? `${one} ${first}` : `${many} ${first}–${end}`, label: 'Repealed', external: undefined };
	});
}

/**
 * The unit as its sections' numbers cite it, for the side column's heading: the Alaska Statutes number a chapter within its
 * title (Chapter 15 of Title 23), but its sections are 23.15.xxx, so the column reads "Chapter 23.15. Employment Services".
 */
function citedUnit(unit: CodeLevel, title: CodeLevel | undefined, section: CodeSection): CodeLevel {
	if (!title || title === unit) return unit;
	const cited = `${title.number}.${unit.number}`;
	return section.label.replace(/^§+\s*/, '').startsWith(`${cited}.`) ? { ...unit, number: cited } : unit;
}

/** The sections with a page here under a level, by number: a title's, for the links in one of its sections. */
function oursIn(level: CodeLevel | undefined): Record<string, string> {
	const ours: Record<string, string> = {};
	const walk = (entries: CodeEntry[]) => {
		for (const entry of entries) {
			if (isSection(entry)) {
				if (entry.key) ours[entry.number] = `/laws/${entry.key}`;
			} else walk(entry.children ?? []);
		}
	};
	walk(level?.children ?? []);
	return ours;
}

/** Whether the level is the unit or holds it. */
function holds(level: CodeLevel, unit: CodeLevel): boolean {
	return level === unit || (level.children ?? []).some((child) => !isSection(child) && holds(child, unit));
}

function contains(level: CodeLevel, section: CodeSection): boolean {
	return (level.children ?? []).some((child) => (isSection(child) ? child === section : contains(child, section)));
}

/** The level above the unit for the column's first row: the unit's siblings and their groups, with counts; the current unit is marked. */
function upRows(parent: Pick<CodeLevel, 'children'>, unit: CodeLevel, levels: CodeLevel[], code: StateCode, units: Set<string>): CodeTreeItem[] {
	return (parent.children ?? []).flatMap((entry): CodeTreeItem[] => {
		if (isSection(entry)) return [];
		const here = [...levels, entry];
		if (units.has(entry.kind.toLowerCase()) || !(entry.children ?? []).some((child) => !isSection(child))) {
			return [
				{
					number: entry.kind === 'Chapter' ? `Ch. ${entry.number}` : levelLabel(entry),
					label: rowName(entry),
					link: entry.count ? `${stateCodeLink(code)}#${anchorOf(here)}` : entry.url,
					count: entry.count || undefined,
					current: entry === unit || undefined,
					external: (!entry.count && Boolean(entry.url)) || undefined
				}
			];
		}
		return [
			{
				number: levelLabel(entry),
				label: rowName(entry),
				link: `${stateCodeLink(code)}#${anchorOf(here)}`,
				count: entry.count || undefined,
				open: holds(entry, unit) || undefined,
				children: upRows(entry, unit, here, code, units)
			}
		];
	});
}

export interface StatutePlace {
	/** "§ 5411. Rules, regulations, standards, and guidelines" */
	name: string;
	/** "§ 5411" */
	crumb: string;
	status: SectionStatus;
	/** "In Title 7. Conservation › Part VI. … › Chapter 54. …" */
	placed: { label: string; link: string }[];
	trail: { label: string; href: string }[];
	family: PageFamily & { tree: CodeTree };
	previous?: Neighbor;
	next?: Neighbor;
	/** The code's references to its own sections in this text: ours in the same title link here, the rest to the official site. */
	references?: SectionReferences;
}

/** The previous or next Indian law section of the state, with the unit it is in when that is another. */
function neighbor(from: Placed, step: 1 | -1): Neighbor | undefined {
	const other = load().byState.get(from.code.state)?.[from.order + step];
	if (!other) return undefined;
	const unit = other.levels[unitIndex(other.code, other.levels)];
	const ownUnit = from.levels[unitIndex(from.code, from.levels)];
	// The highest level that differs: "Title 22" for a section in another title, "Chapter 91" for one in another chapter of this title.
	const elsewhere = other.levels[0] && other.levels[0] !== from.levels[0] ? levelLabel(other.levels[0]) : unit && unit !== ownUnit ? levelLabel(unit) : undefined;
	return { number: other.section.label, heading: other.section.heading, link: `/laws/${other.section.key}`, ...(elsewhere ? { where: elsewhere } : {}) };
}

/** Where a state statute's record sits in its code, or nothing when its state has no outline yet or the reading did not find it. */
export function statutePlace(key: string): StatutePlace | undefined {
	const placed = load().byKey.get(key);
	if (!placed) return undefined;
	const { code, levels, section } = placed;
	const unitAt = unitIndex(code, levels);
	const unit = levels[unitAt];
	const codeLink = stateCodeLink(code);
	const units = new Set(code.unit.map((kind) => kind.toLowerCase()));
	// The up view lists the whole title: its parts or subtitles fold, the one holding this unit open (as the mockup has it). A code with
	// no titles over its chapters (Hawaii, Wisconsin) lists the whole code.
	const up = unit
		? unitAt > 0
			? { label: `All ${plural(unit.kind.toLowerCase())}`, title: levelName(levels[0]), items: upRows(levels[0], unit, levels.slice(0, 1), code, units), drill: false }
			: { label: `All ${plural(unit.kind.toLowerCase())}`, title: code.code, items: upRows(code, unit, [], code, units), drill: false }
		: undefined;
	const items = unit ? unitRows(unit.children ?? [], section, levels.slice(0, unitAt + 1), code) : [];
	const longest = (rows: CodeTreeItem[]): number => Math.max(0, ...rows.map((row) => (row.children ? longest(row.children) : row.number.length)));
	return {
		name: section.heading ? `${section.label}. ${section.heading}` : section.label,
		crumb: section.label,
		status: statusOf(section.status),
		placed: levels.map((level, index) => ({ label: levelName(level), link: `${codeLink}#${anchorOf(levels.slice(0, index + 1))}` })),
		trail: [
			{ label: 'State law', href: '/state-law' },
			{ label: 'Statutes', href: '/stats/state-statutes' },
			{ label: code.code, href: codeLink },
			// The title, then the chapter and what is under it: a part between them is in the "In …" line (as the mockup has it), and so is
			// a group of chapters that is no level of the code's own (Minnesota's "Chapters 3–3E").
			...levels.flatMap((level, index) => (!trailSkips.has(level.kind) && (index === 0 || index >= unitAt || !between.has(level.kind)) ? [{ label: levelLabel(level), href: `${codeLink}#${anchorOf(levels.slice(0, index + 1))}` }] : []))
		],
		family: {
			title: unit ? levelName(citedUnit(unit, levels[0], section)) : code.code,
			// The phone strip names the deepest level, shortened as the mockup has it: "§ 25.25.101 · Art. 1".
			short: levels.length ? `${section.label} · ${shortLabel(levels.at(-1)!)}` : section.label,
			link: unit ? `${codeLink}#${anchorOf(levels.slice(0, unitAt + 1))}` : codeLink,
			pages: [],
			tree: {
				find: { label: 'Find in this code', link: codeLink },
				items,
				...(up ? { up } : {}),
				...(longest(items) > 8 ? { flow: true } : {})
			}
		},
		previous: neighbor(placed, -1),
		next: neighbor(placed, 1),
		...(code.reference ? { references: { ...code.reference, ours: oursIn(levels[0]) } } : {})
	};
}

// ---- A code's own page ----

export interface CodePageGroup {
	/** The levels above, by name: "Title 7. Conservation", "Part VI. Archaeological and Geological Resources". */
	levels: { label: string; anchor: string; depth: number }[];
	/** The unit: "Chapter 54. Unmarked Human Burials and Human Skeletal Remains". */
	label: string;
	anchor: string;
	sections: { label: string; heading: string; link: string; status: SectionStatus }[];
}

export interface CodePage {
	state: string;
	name: string;
	code: string;
	edition: number;
	author: string;
	count: number;
	titles: number;
	/** What the code's top level is called, singular and plural: "title", "titles" (Maryland's "article", Minnesota's "chapter"). */
	topKind: [string, string];
	groups: CodePageGroup[];
	/** The code's top levels with no Indian law, by name. */
	others: string[];
	family: PageFamily & { tree: CodeTree };
}

/** Every code with an outline, for site search: its name, its state's and its page. */
export function stateCodeList(): { code: string; state: string; link: string }[] {
	return load().codes.map((code) => ({ code: code.code, state: code.name, link: stateCodeLink(code) }));
}

/** Every code with an outline, for the code pages' addresses. */
export function stateCodeSlugs(): string[] {
	return load().codes.map((code) => slug(code.name));
}

export function stateCodePage(slugName: string): CodePage | undefined {
	const code = load().codes.find((each) => slug(each.name) === slugName);
	if (!code) return undefined;
	const groups: CodePageGroup[] = [];
	const shown = new Set<string>();
	for (const placed of load().byState.get(code.state) ?? []) {
		const unitAt = unitIndex(code, placed.levels);
		const unitLevels = placed.levels.slice(0, unitAt + 1);
		const anchor = anchorOf(unitLevels);
		let group = groups.at(-1);
		if (!group || group.anchor !== anchor) {
			const above = unitLevels.slice(0, -1).flatMap((level, index) => {
				const levelAnchor = anchorOf(unitLevels.slice(0, index + 1));
				if (shown.has(levelAnchor)) return [];
				shown.add(levelAnchor);
				return [{ label: levelName(level), anchor: levelAnchor, depth: index }];
			});
			group = { levels: above, label: levelName(unitLevels.at(-1)!), anchor, sections: [] };
			groups.push(group);
		}
		group.sections.push({ label: placed.section.label, heading: placed.section.heading, link: `/laws/${placed.section.key}`, status: statusOf(placed.section.status) });
	}
	const top = code.children.filter((entry): entry is CodeLevel => !isSection(entry));
	return {
		state: code.state,
		name: code.name,
		code: code.code,
		edition: code.edition,
		author: code.author,
		count: load().byState.get(code.state)?.length ?? 0,
		titles: top.filter((level) => level.count > 0).length,
		topKind: [(top[0]?.kind ?? 'Title').toLowerCase(), plural(top[0]?.kind ?? 'Title').toLowerCase()],
		groups,
		others: top.filter((level) => !level.count).map(levelName),
		family: {
			title: code.code,
			short: code.code,
			link: stateCodeLink(code),
			pages: [],
			tree: {
				find: { label: 'Find in this code', link: stateCodeLink(code) },
				items: top.map((level) => ({ number: levelLabel(level), label: rowName(level), link: level.count ? `#${anchorOf([level])}` : level.url, count: level.count || undefined, external: (!level.count && Boolean(level.url)) || undefined }))
			}
		}
	};
}

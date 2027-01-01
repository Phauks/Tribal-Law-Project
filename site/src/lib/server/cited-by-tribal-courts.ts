/**
 * Which Tribal court opinions cite each case
 * (src/lib/cited-by-tribal-courts.ts), from
 * research/tribal-court-opinions/cites-to-records.csv, which
 * scripts/caselaw/tribal_court_opinions.py writes. The names, courts and
 * dates come from the list of opinions the site shows
 * (tribal-court-opinions.ts), so an opinion held back or taken down is on no
 * case's page.
 */
import { existsSync, readFileSync } from 'node:fs';
import path from 'node:path';
import { inOrder, type CitedByTribalCourts, type CitingNations } from '../cited-by-tribal-courts.ts';
import { parseCsv } from '../csv.ts';
import { displayName } from '../nation-labels.ts';
import { abbreviatedTribalCourt } from '../tribal-court-abbreviations.ts';
import { nationNamesAndKinds, repositoryRoot } from './content.ts';
import { tribalCourtOpinions, type TribalCourtOpinion } from './tribal-court-opinions.ts';

interface OpinionRow {
	case_id: string;
	copy_key: string;
	words: string;
}

const readRows = <Row>(name: string): Row[] => {
	const file = path.join(repositoryRoot, 'research/tribal-court-opinions', name);
	return existsSync(file) ? (parseCsv(readFileSync(file, 'utf8')) as Row[]) : [];
};

let opinionRows: OpinionRow[] | undefined;
const allRows = () => (opinionRows ??= readRows<OpinionRow>('opinions.csv'));

let lengths: Map<string, number> | undefined;
/** An opinion's length in words. */
const wordsIn = (opinion: TribalCourtOpinion) => (lengths ??= new Map(allRows().map((row) => [row.copy_key, Number(row.words)]))).get(opinion.key) ?? 0;

const fromNavajoReporter = (opinion: TribalCourtOpinion) => / Navajo Rptr\. /.test(opinion.citation);

const wordsOf = (name: string) => new Set(name.toLowerCase().replace(/[^\p{L}\d]+/gu, ' ').trim().split(' '));

/** Whether two case names share most of their words, as "Nicholson Trust v. Chavez" and "Dale Nicholson Trust v. Chavez" do. */
function alike(one: string, other: string): boolean {
	const [first, second] = [wordsOf(one), wordsOf(other)];
	const shared = [...first].filter((word) => second.has(word)).length;
	return shared / Math.min(first.size, second.size) >= 0.6;
}

/**
 * Whether two printings, one in each reporter, are of one opinion: of the
 * same nations and month, about as long, and with like names. The reporters
 * can differ on the day; where they agree on it and the length is nearly the
 * same, the names may differ. Over all the opinions this finds the 112
 * printed twice that the full reading found
 * (research/tribal-court-opinions/readings/README.md), and no others.
 */
export function sameOpinion(one: TribalCourtOpinion, other: TribalCourtOpinion): boolean {
	if (fromNavajoReporter(one) === fromNavajoReporter(other) || one.nations.join() !== other.nations.join() || one.decided.slice(0, 7) !== other.decided.slice(0, 7)) return false;
	const [shorter, longer] = [wordsIn(one), wordsIn(other)].sort((first, second) => first - second);
	const closeness = longer > 0 ? shorter / longer : 0;
	return (closeness >= 0.9 && alike(one.name, other.name)) || (closeness >= 0.95 && one.decided === other.decided);
}

/** An opinion's printings, the one in the Navajo Reporter first. */
export function byOpinion(opinions: TribalCourtOpinion[]): TribalCourtOpinion[][] {
	const found: TribalCourtOpinion[][] = [];
	for (const opinion of [...opinions.filter(fromNavajoReporter), ...opinions.filter((one) => !fromNavajoReporter(one))]) {
		const printed = found.find((printings) => printings.length === 1 && sameOpinion(printings[0], opinion));
		if (printed) printed.push(opinion);
		else found.push([opinion]);
	}
	return found;
}

let citing: Map<string, TribalCourtOpinion[]> | undefined;

/** The opinions that cite each case, by the case record's key. Read once per build. */
function citingOpinions(): Map<string, TribalCourtOpinion[]> {
	if (!citing) {
		citing = new Map();
		const copyKeys = new Map(allRows().map((row) => [row.case_id, row.copy_key]));
		const shown = new Map(tribalCourtOpinions().map((opinion) => [opinion.key, opinion]));
		for (const row of readRows<{ case_id: string; record: string }>('cites-to-records.csv')) {
			const opinion = shown.get(copyKeys.get(row.case_id) ?? '');
			if (!opinion) continue;
			const list = citing.get(row.record);
			if (!list) citing.set(row.record, [opinion]);
			else if (!list.includes(opinion)) list.push(opinion);
		}
	}
	return citing;
}

/** The keys of the cases some Tribal court opinion cites. */
export function casesCitedByTribalCourts(): string[] {
	return [...citingOpinions().keys()];
}

/** The Tribal court opinions that cite a case, grouped by nation; undefined when there are none. */
export function citedByTribalCourts(key: string): CitedByTribalCourts | undefined {
	const opinions = citingOpinions().get(key);
	if (!opinions) return undefined;
	const names = nationNamesAndKinds();
	const groups = new Map<string, CitingNations>();
	for (const printings of byOpinion(opinions)) {
		const [opinion] = printings;
		const nations = opinion.nations.join();
		let group = groups.get(nations);
		if (!group) {
			group = {
				nations: opinion.nations.map((id) => {
					const known = names.get(id);
					return known ? { id, name: displayName(known.name), link: `/nations/${id}` } : { id, name: id };
				}),
				opinions: []
			};
			groups.set(nations, group);
		}
		group.opinions.push({
			name: opinion.name,
			court: abbreviatedTribalCourt(opinion.court),
			decided: opinion.decided,
			printings: printings.map(({ key: copy, citation, path: link, original }) => ({ key: copy, citation, link, original }))
		});
	}
	const all = tribalCourtOpinions();
	return { groups: inOrder([...groups.values()]), years: [all.at(-1)!.year, all[0].year] };
}

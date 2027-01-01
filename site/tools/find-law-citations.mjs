// Counts the laws each saved opinion cites, for "Cases that cite it" on a law's page
// (src/lib/server/cases-citing-law.ts). It reads citations with the same code that links them in a
// document's text (src/lib/text-links.ts), so a law's page and an opinion's links agree.
// scripts/caselaw/law_citations.py downloads the opinions and runs it. Run from site/:
//   node tools/find-law-citations.mjs <list.json> <output.csv>
// The list holds [case, file] pairs. The output has a row for each case and law: the case's record,
// the citation's key (text-link-index.ts) and how many times the opinion cites it. Only laws this site
// can have a page for are counted: public laws, Statutes at Large pages, executive orders, and sections
// of Title 25 of the Code and of 25 C.F.R.
import { readFileSync, writeFileSync } from 'node:fs';
import { cpus } from 'node:os';
import { isMainThread, parentPort, Worker, workerData } from 'node:worker_threads';
import { citationsInText } from '../src/lib/text-links.ts';

const counted = /^(?:pl:|stat:|eo:|usc:25:|cfr:25:)/;
const entities = { nbsp: ' ', sect: '§', amp: '&', lt: '<', gt: '>', quot: '"', ndash: '–', '#160': ' ', '#167': '§', '#8211': '–' };

/**
 * An opinion page's words, without its page numbers, which fall inside citations.
 * @param {string} html
 */
function wordsOf(html) {
	return html
		.replace(/<a\b[^>]*class="page-label"[^>]*>.*?<\/a>/gs, '')
		.replace(/<[^>]*>/g, '')
		.replace(/&(#?\w+);/g, (whole, name) => entities[/** @type {keyof typeof entities} */ (name)] ?? whole)
		.replace(/\s+/g, ' ');
}

if (isMainThread) {
	const [list, output] = process.argv.slice(2);
	if (!list || !output) throw new Error('Name the list of opinions and the file to write.');
	const pairs = JSON.parse(readFileSync(list, 'utf8'));
	const parts = Math.max(1, Math.min(4, cpus().length));
	const rows = await Promise.all(
		Array.from(
			{ length: parts },
			(_, part) =>
				/** @type {Promise<string[]>} */ (
					new Promise((resolve, reject) => {
						new Worker(new URL(import.meta.url), { workerData: pairs.filter((/** @type {unknown} */ _pair, /** @type {number} */ index) => index % parts === part) }).once('message', resolve).once('error', reject);
					})
				)
		)
	);
	const sorted = rows.flat().sort();
	writeFileSync(output, `case,law,times\n${sorted.join('\n')}\n`);
	console.log(`${sorted.length.toLocaleString('en-US')} rows from ${pairs.length.toLocaleString('en-US')} opinions`);
} else {
	const rows = [];
	for (const [record, file] of workerData) {
		/** @type {Map<string, number>} */
		const times = new Map();
		for (const { key } of citationsInText(wordsOf(readFileSync(file, 'utf8')))) if (counted.test(key)) times.set(key, (times.get(key) ?? 0) + 1);
		for (const [key, count] of times) rows.push(`${record},${key},${count}`);
	}
	parentPort?.postMessage(rows);
}

// Adds rows to the capture index the way scripts/captures/capture_index.py writes it. The index is a folder of shards,
// research/capture-index/, one CSV for each first segment of the key (Dec. 14, 2026), with every row in order of its
// key, so a pull request's new rows sit beside their neighbors instead of all landing at the end of the file, where
// every open filing would conflict with every other (Nov. 27, 2026). Each shard is written whole, as Python's csv
// module writes it: a field is quoted only when it holds a comma, a quote or a line break, and each line ends with a
// line feed.

import { readFileSync, writeFileSync } from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { csvLine, parseCsv } from '../src/lib/csv.ts';
import { byCaptureKey, captureIndexShard, captureIndexShardFiles } from '../src/lib/server/capture-index.ts';

export const repositoryRoot = fileURLToPath(new URL('../../', import.meta.url));

export const captureIndexColumns = ['key', 'bytes', 'sha256', 'media_type', 'topic', 'title', 'nations', 'obtained', 'link', 'captured', 'records', 'record_kinds', 'listed_in', 'catalog', 'derived_from', 'rights', 'redistribution', 'keep_local', 'orphan'];

/** Adds these rows to the capture index, each replacing any row with the same key, and writes each shard they touch in key order. Gives back how many rows those shards hold. */
export function addToCaptureIndex(rows, root = repositoryRoot) {
	const folder = path.join(root, 'research', 'capture-index');
	const existing = new Set(captureIndexShardFiles(root));
	const added = Map.groupBy(rows, (row) => captureIndexShard(row.key));
	// A new shard takes the columns of the others, so every shard has the same header (capture_index.py --check).
	const [first] = existing;
	const firstLine = first ? readFileSync(path.join(folder, first), 'utf8').split('\n', 1)[0].split(',') : [];
	const defaultColumns = firstLine.length > 1 ? firstLine : captureIndexColumns;
	let count = 0;
	for (const [shard, shardRows] of added) {
		const file = path.join(folder, `${shard}.csv`);
		const text = existing.has(`${shard}.csv`) ? readFileSync(file, 'utf8') : '';
		const header = text ? text.slice(0, text.indexOf('\n')).split(',') : [];
		const columns = header.length > 1 ? header : defaultColumns;
		const replaced = new Set(shardRows.map((row) => row.key));
		const kept = text ? parseCsv(text).filter((row) => !replaced.has(row.key)) : [];
		const ordered = [...kept, ...shardRows].sort(byCaptureKey);
		const lines = [columns.join(','), ...ordered.map((row) => csvLine(columns.map((column) => String(row[column] ?? ''))))];
		writeFileSync(file, `${lines.join('\n')}\n`);
		count += ordered.length;
	}
	return count;
}

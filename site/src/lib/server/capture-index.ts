/**
 * Reads the capture index: one row for each file the project keeps. The index
 * is a folder of shards, research/capture-index/, one CSV for each first
 * segment of the key (the row for serial-set/oklahoma/12-a.pdf is in
 * research/capture-index/serial-set.csv), each with the same header and its
 * rows in key order. One file grew too close to the size GitHub takes, so it
 * was split (Dec. 14, 2026). scripts/captures/capture_index.py writes it, and
 * site/tools/capture-index.mjs adds rows the same way.
 */
import { existsSync, readdirSync, readFileSync } from 'node:fs';
import path from 'node:path';
import { parseCsv } from '../csv.ts';

/** The folder of shards, from the repository's root. */
export const captureIndexFolder = 'research/capture-index';

/** The shard a key's row belongs in: the key's first segment. */
export function captureIndexShard(key: string): string {
	const name = key.split('/', 1)[0];
	if (!/^[A-Za-z0-9][A-Za-z0-9._-]*$/.test(name) || name === '.' || name === '..') {
		throw new Error(`Capture index key ${JSON.stringify(key)} does not start with a folder name a shard can be named for.`);
	}
	return name;
}

/** Keys compared character by character, as Python compares strings. */
export function byCaptureKey(first: Record<string, string>, second: Record<string, string>): number {
	return first.key < second.key ? -1 : first.key > second.key ? 1 : 0;
}

/** The shards' file names, in order. Empty when the folder is missing. */
export function captureIndexShardFiles(repositoryRoot: string): string[] {
	const folder = path.join(repositoryRoot, captureIndexFolder);
	if (!existsSync(folder)) return [];
	return readdirSync(folder)
		.filter((name) => name.endsWith('.csv'))
		.sort();
}

/** Every row of the capture index, in key order. Empty when the index is missing. */
export function readCaptureIndex(repositoryRoot: string): Record<string, string>[] {
	const folder = path.join(repositoryRoot, captureIndexFolder);
	return captureIndexShardFiles(repositoryRoot)
		.flatMap((name) => parseCsv(readFileSync(path.join(folder, name), 'utf8').normalize('NFC')))
		.sort(byCaptureKey);
}

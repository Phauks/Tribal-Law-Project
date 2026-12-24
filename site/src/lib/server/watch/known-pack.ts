/**
 * The index of known identifiers as the watch Worker carries it
 * (./known.ts; docs/source-watch.md, "Dedupe against the records we have").
 * The Worker's file for it is bytes, not JavaScript, so nothing is read while
 * the Worker starts (Cloudflare allows a start one second), and it is
 * unpacked in parts, so the whole text is never in memory at once.
 *
 * Each part is the length of its gzipped JSON, in four bytes, and then the
 * JSON: first the index without its sources, then the sources, some
 * thousands to a part.
 */
import { gunzipSync, gzipSync } from 'node:zlib';
import type { KnownIdentifiers, KnownSource } from './known.ts';

const sourcesInPart = 5000;

export function packKnownIdentifiers(index: KnownIdentifiers): Uint8Array {
	const { sources, ...rest } = index;
	const parts: Uint8Array[] = [];
	const add = (part: unknown) => {
		const packed = gzipSync(JSON.stringify(part), { level: 9 });
		const length = new Uint8Array(4);
		new DataView(length.buffer).setUint32(0, packed.length);
		parts.push(length, packed);
	};
	add(rest);
	for (let start = 0; start < sources.length; start += sourcesInPart) add(sources.slice(start, start + sourcesInPart));
	return new Uint8Array(Buffer.concat(parts));
}

export function unpackKnownIdentifiers(packed: ArrayBuffer): KnownIdentifiers {
	const view = new DataView(packed);
	const parts = function* () {
		for (let start = 0; start < packed.byteLength; ) {
			const length = view.getUint32(start);
			yield JSON.parse(gunzipSync(new Uint8Array(packed, start + 4, length)).toString('utf8')) as unknown;
			start += 4 + length;
		}
	};
	const [rest, ...sources] = parts();
	return { ...(rest as Omit<KnownIdentifiers, 'sources'>), sources: (sources as KnownSource[][]).flat() };
}

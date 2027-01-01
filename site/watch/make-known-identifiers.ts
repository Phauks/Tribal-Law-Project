/**
 * Writes the source watch's index of known identifiers
 * (src/lib/server/watch/known-build.ts) to known-identifiers.bin beside this
 * file, for the watch Worker to bundle. Workers Builds runs it before each
 * deploy (bun run watch:index; site/watch/README.md). The file is not kept in
 * git.
 */
import { writeFileSync } from 'node:fs';
import { knownIdentifiersBuild } from '../src/lib/server/watch/known-build.ts';
import { packKnownIdentifiers } from '../src/lib/server/watch/known-pack.ts';

const index = knownIdentifiersBuild();
const packed = packKnownIdentifiers(index);
writeFileSync(new URL('./known-identifiers.bin', import.meta.url), packed);
console.log(`Wrote the index of known identifiers: ${index.sources.length} sources, ${index.histories.length} document histories, ${index.nations.length} nations, ${index.capturedSha256s.length} captured files, ${(packed.length / 1e6).toFixed(1)} MB (build ${index.buildHash}).`);

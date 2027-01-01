// known-identifiers.bin, which make-known-identifiers.ts writes during the
// build and git does not keep, so the type check needs no copy. Wrangler
// gives a Worker a .bin file as its bytes.
declare const knownIdentifiers: ArrayBuffer;
export default knownIdentifiers;

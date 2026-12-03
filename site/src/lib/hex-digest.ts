/**
 * Bytes written as lowercase hex, and the SHA-256 of bytes or text written that way.
 * The browser, the site Worker and the other Workers share these, so a hash is
 * written the same way everywhere.
 */

/** Bytes as lowercase hex, two characters for each byte. */
export function hexOf(bytes: ArrayBuffer | Uint8Array): string {
	return Array.from(bytes instanceof Uint8Array ? bytes : new Uint8Array(bytes), (byte) => byte.toString(16).padStart(2, '0')).join('');
}

/** The SHA-256 of some bytes, or of text as UTF-8, as lowercase hex. */
export async function sha256Hex(data: ArrayBuffer | Uint8Array | string): Promise<string> {
	const bytes = typeof data === 'string' ? new TextEncoder().encode(data) : data;
	return hexOf(await crypto.subtle.digest('SHA-256', bytes as BufferSource));
}

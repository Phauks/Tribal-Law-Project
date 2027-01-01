/**
 * The site's public address, for files made while the site is built. A table
 * saved to a reader's computer needs whole addresses in its links, since
 * "/nations/navajo-nation" leads nowhere outside the site.
 */
import path from 'node:path';
import { repositoryRoot } from './content.ts';
import { siteAddress } from './site-text-build.ts';

let address: string | undefined;

/** "https://triballawproject.org", without a slash at the end, from the site's settings (wrangler.jsonc). */
export function builtSiteAddress(): string {
	address ??= siteAddress(path.join(repositoryRoot, 'site'));
	return address;
}

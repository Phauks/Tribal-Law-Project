/**
 * One way to download a file from this site, wherever the file is offered. Trevor asked on Dec. 4,
 * 2026 that every download go through the same workflow, whether it sits in the masthead's Download
 * menu, on a table, in a document's Text card or as a plain link on a page. Before, each place built
 * its own link: some saved the file under a dated name and some under whatever the address ended in,
 * some offered the SHA-256 and Verify File and some did not, and a file made in the browser that
 * failed to save was reported in one place and lost in the next.
 *
 * Every download now takes these from here:
 *
 * - its saved name: the name given for it (a copy's readable name, src/lib/readable-file-names.ts),
 *   or its address's own name with the date of the build, as provisions-2026-11-23.csv
 *   (src/lib/download-names.ts); a file put together when asked for carries the day it was made;
 * - its format button's text, the extension, as ".csv" (Trevor, Nov. 23, 2026), and the format's
 *   name for screen readers and the button's title;
 * - its SHA-256, where the file has one, with the .sha256 file and Verify File (src/lib/checksums.ts);
 * - for a file made in the browser, saving (src/lib/save-file.ts) and reporting a failure
 *   (src/lib/problem-reports.ts);
 * - for a file the Worker hands out, the Content-Disposition header that names it the same way.
 *
 * The shared control for a download link is src/lib/components/FileDownload.svelte.
 */
import { datedFileName, datedName } from './download-names.ts';
import { fileName, verifyLink } from './checksums.ts';
import { contentDisposition } from './readable-file-names.ts';
import { isNetworkFailure, sendProblem, type ProblemPlace } from './problem-reports.ts';
import { saveFile } from './save-file.ts';

export { contentDisposition };

/**
 * A file's extension as readers see it on a format button, ".docx" from "/a/b.docx". Trevor asked on
 * Nov. 23, 2026 that buttons show the extension rather than a format's name, since "Word" could be
 * the old .doc as well as .docx.
 */
export function fileExtension(link: string): string {
	const name = link.split(/[?#]/)[0].split('/').at(-1) ?? '';
	const dot = name.lastIndexOf('.');
	return dot > 0 ? name.slice(dot).toLowerCase() : '';
}

/** A file a page offers to download. */
export interface DownloadFile {
	/** Where the file is on this site. */
	address: string;
	/**
	 * The name the file is saved under. Left out, the address's own name with the build's date
	 * (datedFileName). Null where the Worker names the file when it is asked for, as an account's
	 * data is named for the day; the link then leaves the name to the Worker's answer.
	 */
	name?: string | null;
	/** The format's name, as "CSV". Left out, it comes from the extension. */
	format?: string;
	/** The extension the button shows, where the address has none (as "/account/data/download"). */
	extension?: string;
	/** The file's SHA-256, where the page knows it. Left out, the site's list of downloads is asked. */
	sha256?: string;
	/** The file's size in bytes, where the page knows it. */
	bytes?: number;
}

/** The names readers know formats by, for screen readers and button titles. */
const formatNames: Record<string, string> = {
	'.bib': 'BibTeX',
	'.csv': 'CSV',
	'.docx': 'Word document',
	'.eml': 'Email message',
	'.geojson': 'GeoJSON',
	'.html': 'Web page',
	'.ics': 'Calendar',
	'.json': 'JSON',
	'.jsonl': 'JSON lines',
	'.mbox': 'Mailbox',
	'.md': 'Markdown',
	'.mp3': 'MP3 audio',
	'.odt': 'OpenDocument text',
	'.pdf': 'PDF',
	'.ris': 'RIS',
	'.txt': 'Plain text',
	'.vcf': 'Contact card',
	'.xlsx': 'Excel workbook',
	'.zip': 'ZIP'
};

/** The extension a download's button shows, as ".csv". */
export function downloadExtension(file: Pick<DownloadFile, 'address' | 'name' | 'extension'>): string {
	return file.extension ?? ((file.name ? fileExtension(file.name) : '') || fileExtension(file.address));
}

/** The format's name, as "CSV" for ".csv". */
export function formatName(file: Pick<DownloadFile, 'address' | 'name' | 'extension' | 'format'>): string {
	const extension = downloadExtension(file) || fileExtension(file.address);
	return file.format ?? formatNames[extension] ?? extension.replace(/^\./, '').toUpperCase();
}

/**
 * The name a download is saved under, or null where the Worker names it. `built` is the build's
 * time, buildTime(version) from src/lib/offline-collections.ts.
 */
export function savedName(file: Pick<DownloadFile, 'address' | 'name'>, built: Date | undefined): string | null {
	if (file.name === null) return null;
	return file.name ?? datedFileName(file.address, built);
}

/** The name of a file made when it is asked for, with the day it was made: "stubs.csv" -> "stubs-2026-12-04.csv". */
export function madeName(name: string, made: Date = new Date()): string {
	return datedName(name, made);
}

/** A file's .sha256, one line in the form `sha256sum -c` reads, naming the file as it is saved. */
export function checksumFileAddress(sha256: string, name: string): string {
	return `data:text/plain;charset=utf-8,${encodeURIComponent(`${sha256}  ${name}\n`)}`;
}

/** Verify File, set to check a download against its SHA-256 under the name it was saved as. */
export function verifyDownload(sha256: string, name: string | null, address: string): string {
	return verifyLink(sha256, name ?? fileName(address));
}

/**
 * Saves a file made in the browser, as a table's rows or a page as Markdown. A failure is
 * reported, and the words for the page's status line come back: "Saved stubs-2026-12-04.csv." or
 * why it could not be saved. Inside an open dialog, pass the dialog as `within`.
 */
export function saveMade(contents: Blob, name: string, where: ProblemPlace & { within?: Element }): { saved: boolean; message: string } {
	const { within, ...place } = where;
	try {
		saveFile(contents, name, within);
		return { saved: true, message: `Saved ${name}.` };
	} catch (problem) {
		sendProblem(problem, place);
		return { saved: false, message: `${name} could not be saved. Please try again.` };
	}
}

/**
 * Fetches a file from this site and saves it under a name made once its type is known, for an
 * address that ends in no extension (as a nation's seal at /nations/<id>/image). When the file
 * cannot be fetched, false comes back and the caller lets the browser open the file itself; a
 * failure that is not the network's is reported.
 */
export async function fetchAndSave(
	address: string,
	nameFor: (type: string) => string,
	where: ProblemPlace & { within?: Element }
): Promise<boolean> {
	const { within, ...place } = where;
	try {
		const answer = await fetch(address);
		if (!answer.ok) throw new Error(`${address} answered ${answer.status}`);
		const blob = await answer.blob();
		return saveMade(blob, nameFor(blob.type), { ...place, within }).saved;
	} catch (problem) {
		if (!isNetworkFailure(problem)) sendProblem(problem, place);
		return false;
	}
}

/** The Content-Disposition header for a file the Worker hands out, named as the page's link names it. */
export function attachment(name: string): string {
	return contentDisposition(name, 'attachment');
}

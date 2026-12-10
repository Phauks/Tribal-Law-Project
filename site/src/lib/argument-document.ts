/**
 * Our copy of an argument's transcript as a document a reader can save: the
 * turns as the player shows them, each with its speaker and its time in the
 * recording. Trevor asked on Dec. 3, 2026 to allow "downloading our copy of
 * the transcript", from the same Download menu as the rest of the site. The
 * blocks below are written by the same writers as "Save this page as"
 * (src/lib/office-documents.ts, src/lib/page-markdown.ts), so the files look
 * like every other page saved from the site.
 */
import { clock, type ArgumentDay, type TimedTranscript } from './case-arguments.ts';
import type { Block, PageDocument } from './page-document.ts';

/** Why the player shows our own transcript, and how it was made; also the note beside the Transcript heading. */
export function ownTranscriptNote(day: Pick<ArgumentDay, 'transcripts' | 'date' | 'model'>): string {
	const reason = day.transcripts.length
		? 'The Court’s transcript of this argument is a scan whose speakers could not be read; it can be downloaded as a PDF.'
		: day.date < '1968-10-07'
			? 'The Court kept no official transcript before 1968.'
			: 'The Court’s lists have no transcript of this argument.';
	return `${reason} The project made this one from the recording with the ${day.model} speech recognition model. It has not been checked against the recording and has errors; speakers are not marked.`;
}

/** The formats the transcript is offered in, the same three "Save this page as" offers. */
export const transcriptFormats = [
	{ extension: 'docx', format: 'Word', mediaType: 'application/vnd.openxmlformats-officedocument.wordprocessingml.document' },
	{ extension: 'odt', format: 'ODT', mediaType: 'application/vnd.oasis.opendocument.text' },
	{ extension: 'md', format: 'Markdown', mediaType: 'text/markdown;charset=utf-8' }
] as const;

export type TranscriptFormat = (typeof transcriptFormats)[number];

/** The file's last address segment: "trump-v-barbara-argument-2026-04-01-transcript.docx". */
export function transcriptFileName(key: string, date: string, extension: string): string {
	return `${key}-argument-${date}-transcript.${extension}`;
}

/** The name the file is saved under: "Trump v Barbara argued 2026-04-01 transcript.docx", as the recording's. */
export function transcriptSavedName(name: string, date: string, extension: string): string {
	return `${name} argued ${date} transcript.${extension}`.replace(/[^A-Za-z0-9 ._-]/g, '');
}

export interface TranscriptDocumentInput {
	name: string;
	day: Pick<ArgumentDay, 'when' | 'date' | 'made' | 'model' | 'source' | 'transcripts' | 'counsel'>;
	transcript: Pick<TimedTranscript, 'sections' | 'turns'>;
	address: string;
	siteName: string;
	made: Date;
}

export function transcriptDocument({ name, day, transcript, address, siteName, made }: TranscriptDocumentInput): PageDocument {
	const own = day.made === 'speech recognition';
	const blocks: Block[] = [
		{ type: 'heading', level: 1, runs: [{ text: name, italic: true }, { text: `, oral argument, ${day.when}` }] },
		{
			type: 'paragraph',
			runs: [
				{
					text: own
						? ownTranscriptNote(day)
						: `The Supreme Court’s transcript of the argument, each turn timed against the ${day.source === 'Supreme Court' ? 'Court’s' : 'National Archives’'} recording by the Tribal Law Project with the ${day.model} speech recognition model. Times are from the start of the recording.`
				}
			]
		}
	];
	const headings = new Map(transcript.sections.map((section) => [section.turn, section]));
	transcript.turns.forEach((turn, index) => {
		const heading = headings.get(index);
		if (heading) {
			const counsel = day.counsel.find((entry) => entry.name === heading.counsel);
			blocks.push({ type: 'heading', level: 2, runs: [{ text: `${heading.label === 'Rebuttal' ? 'Rebuttal argument' : 'Argument'} of ${heading.counsel}${counsel?.for ? `, for ${counsel.for}` : ''}` }] });
		}
		const when = turn.missing ? 'not in the recording' : clock(turn.t);
		blocks.push({
			type: 'paragraph',
			runs: [{ text: turn.speaker || 'Speaker not marked', bold: true }, { text: ` (${when})` }, { text: '', lineBreak: true }, { text: turn.text }]
		});
	});
	return { title: `${name}, oral argument, ${day.when}`, address, siteName, made, blocks };
}

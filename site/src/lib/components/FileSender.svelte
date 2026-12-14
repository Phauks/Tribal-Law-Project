<script lang="ts" module>
	/** A file already sent, shown in the table with its status from the server (Intake). */
	export interface EarlierFile {
		reference: string;
		name: string;
		sizeBytes: number | null;
		statusText: string;
		problem: boolean;
		done: boolean;
		filedAs: string | null;
		/** Where it stands with the virus check; null when it never reached it. */
		scan?: 'checking' | 'clean' | 'flagged' | null;
	}
</script>

<script lang="ts">
	// The table of files being sent (docs/uploads.md, "The upload table"),
	// shared by Send files and Intake. Files are added by dropping them (or
	// whole folders) anywhere on the page, or with the Files and Folder
	// buttons. Each is sent in pieces of 10 MB; the oldest file gets the
	// connection first, so files finish one after another, and each row shows
	// how much of its file has gone, byte by byte (design/intake-upload-progress,
	// approved Dec. 14, 2026). A stopped file picks up where it left off. There
	// is no limit on how many files go in one batch (decision record 0038,
	// "Limits").
	import { fileSize } from '#lib/file-size.ts';
	import { onMount, type Snippet } from 'svelte';
	import AudioLines from '@lucide/svelte/icons/audio-lines';
	import CircleAlert from '@lucide/svelte/icons/circle-alert';
	import CircleCheck from '@lucide/svelte/icons/circle-check';
	import Clock from '@lucide/svelte/icons/clock';
	import FileText from '@lucide/svelte/icons/file-text';
	import Film from '@lucide/svelte/icons/film';
	import FolderUp from '@lucide/svelte/icons/folder-up';
	import Image from '@lucide/svelte/icons/image';
	import Link from '@lucide/svelte/icons/link';
	import Pencil from '@lucide/svelte/icons/pencil';
	import Pause from '@lucide/svelte/icons/pause';
	import Play from '@lucide/svelte/icons/play';
	import RefreshCw from '@lucide/svelte/icons/refresh-cw';
	import Search from '@lucide/svelte/icons/search';
	import ShieldCheck from '@lucide/svelte/icons/shield-check';
	import ShieldEllipsis from '@lucide/svelte/icons/shield-ellipsis';
	import ShieldX from '@lucide/svelte/icons/shield-x';
	import Trash from '@lucide/svelte/icons/trash';
	import Upload from '@lucide/svelte/icons/upload';
	import X from '@lucide/svelte/icons/x';
	import { isZipName, unzipFiles, ZipProblem } from '#lib/unzip-files.ts';
	import { pieceBytes, refusedByName } from '#lib/uploads.ts';
	import { youtubeVideoIdentifier } from '#lib/video-links.ts';
	import { sendProblem } from '#lib/problem-reports.ts';

	type RowState = 'ready' | 'sending' | 'paused' | 'sent' | 'problem';

	interface Row {
		key: number;
		file: File | null;
		link: string | null;
		name: string;
		size: number;
		state: RowState;
		/** Bytes that have left this computer, counting pieces still on their way. */
		sentBytes: number;
		/** The last piece has arrived and the server is joining the pieces. */
		finishing: boolean;
		message: string;
		/** A refused file cannot be sent again; a stopped one can. */
		retryable: boolean;
		chosen: boolean;
		reference: string | null;
		/** A note that goes with this file only, in place of the page's (Intake). */
		note: string;
		/** Called once the file's first piece has gone, while it is being started. */
		opened?: () => void;
	}

	interface Props {
		/** Fields sent with each file, such as the answers or { pulled: true, note }. */
		extra: () => Record<string, unknown>;
		/** Checked before a batch starts; false stops it (the page shows why). */
		ready?: () => boolean;
		/** Called once every file in the table is sent. */
		finished?: (count: number) => void;
		/** A refusal of the answers, from the server. */
		refused?: (errors: Record<string, string>) => void;
		youtube?: boolean;
		folders?: boolean;
		earlier?: EarlierFile[];
		/** Show the "Filed as" column. */
		filedColumn?: boolean;
		/** Reads the earlier files again. Given, the table refreshes itself while a sent file waits for its virus check. */
		refresh?: () => Promise<unknown>;
		sendLabel?: (count: number) => string;
		/** Offer "Add a note to the chosen files" (Intake); the note is sent as `note` with each of them. */
		notes?: boolean;
		/** Shown beside the table, such as the questions on Send files. */
		aside?: Snippet<[{ sending: boolean }]>;
	}

	let {
		extra,
		ready = () => true,
		finished,
		refused,
		youtube = false,
		folders = true,
		earlier = [],
		filedColumn = false,
		refresh,
		sendLabel = (count) => `Send ${count}`,
		notes = false,
		aside
	}: Props = $props();

	/**
	 * Requests on their way at once: starting a file, or one of its pieces. A
	 * small file spends most of its time waiting on the server, so more at once
	 * is faster, until the connection is full. The batch starts at six and adds
	 * one more each time the last round was faster, up to ten; a refusal for
	 * going too fast, or a request that hears nothing back, takes two away.
	 *
	 * The places go to the oldest file first, and a new file starts only when
	 * no file already started is waiting for one. A large file then gets the
	 * whole connection, several of its pieces at once, and finishes before the
	 * next begins, instead of ten files each moving at a tenth of the speed
	 * (design/intake-upload-progress).
	 */
	const firstAtOnce = 6;
	const mostAtOnce = 10;
	const fewestAtOnce = 2;
	let strained = false;
	let places = firstAtOnce;
	let placesTaken = 0;
	/**
	 * The first pieces of files being started, in bytes. A file's first piece
	 * goes alone, so many large files starting together would each sit at one
	 * piece while the oldest waits; two pieces' worth at most lets many small
	 * files start together but only two large ones.
	 */
	let openingBytes = 0;
	const mostOpeningBytes = 2 * pieceBytes;
	/** Pieces waiting for a place, oldest file first. */
	const waitingForPlace: { order: number; go: () => void }[] = [];
	/** A request that hears nothing back in this time is given up, so a stuck file frees its place. */
	const requestTimeout = 60_000;
	const pieceTimeout = 180_000;
	let rows = $state<Row[]>([]);
	let nextKey = 0;
	let tab = $state<'all' | 'ready' | 'sending' | 'sent' | 'problem'>('all');
	let finding = $state(false);
	let findText = $state('');
	let linkOpen = $state(false);
	let linkText = $state('');
	let linkProblem = $state('');
	let dragDepth = $state(0);
	let dragCount = $state(0);
	/** Whether everything being dragged is a file (a folder has no type), so the drop card can say "files". */
	let dragAllFiles = $state(false);
	let noteOpen = $state(false);
	let noteText = $state('');
	let running = $state(false);
	let problem = $state('');
	let fileInput: HTMLInputElement | undefined = $state();
	let folderInput: HTMLInputElement | undefined = $state();
	let groupIdentifier = '';
	/** Bytes of the files in the table that have left this computer, pieces sent before a stop included. */
	let sentBytes = $state(0);
	/** Bytes sent since the page opened, for the speed: a file picked up after a stop does not count what went before. */
	let movedBytes = 0;
	/** Bytes a second, over the last ten seconds. */
	let speed = $state(0);
	let secondsLeft = $state<number | null>(null);

	const counts = $derived({
		all: rows.length + earlierHere().length,
		ready: rows.filter((row) => row.state === 'ready' || row.state === 'paused').length,
		sending: rows.filter((row) => row.state === 'sending').length,
		sent: rows.filter((row) => row.state === 'sent').length + earlierHere().filter((file) => !file.problem).length,
		problem: rows.filter((row) => row.state === 'problem').length + earlierHere().filter((file) => file.problem).length
	});
	const shown = $derived(
		rows.filter((row) => {
			if (findText && !row.name.toLocaleLowerCase('en-US').includes(findText.toLocaleLowerCase('en-US'))) return false;
			if (tab === 'ready') return row.state === 'ready' || row.state === 'paused';
			if (tab === 'sending') return row.state === 'sending';
			if (tab === 'sent') return row.state === 'sent';
			if (tab === 'problem') return row.state === 'problem';
			return true;
		})
	);
	// A file sent from this page is shown once, as its row here, even after the list from the server is read again.
	const sentHere = $derived(new Set(rows.map((row) => row.reference).filter((reference) => reference !== null)));
	const shownEarlier = $derived(
		earlier.filter((file) => {
			if (sentHere.has(file.reference)) return false;
			if (findText && !file.name.toLocaleLowerCase('en-US').includes(findText.toLocaleLowerCase('en-US'))) return false;
			if (tab === 'problem') return file.problem;
			return tab === 'all' || (tab === 'sent' && !file.problem);
		})
	);
	// What the server says about a file sent from this page, once it has read the list again.
	const earlierByReference = $derived(new Map(earlier.map((file) => [file.reference, file])));
	/**
	 * What the server says about a file this page has sent. The list is read
	 * every few seconds, so it can have been read while the file was still
	 * arriving, when the server calls it stopped; until it is read again, that
	 * line is out of date and the row keeps its own word, "Sent".
	 */
	function listed(row: Row): EarlierFile | undefined {
		const after = row.reference ? earlierByReference.get(row.reference) : undefined;
		return row.state === 'sent' && after?.problem && !after.scan ? undefined : after;
	}
	/** Files still waiting for the virus check, or sent but not yet in the server's list. */
	const stillChecking = $derived(
		earlier.some((file) => file.scan === 'checking') ||
			rows.some((row) => row.state === 'sent' && !row.link && row.reference !== null && !listed(row))
	);
	$effect(() => {
		if (!refresh || !stillChecking) return;
		const timer = setInterval(() => void refresh(), 4000);
		return () => clearInterval(timer);
	});
	function earlierHere(): EarlierFile[] {
		const references = new Set(rows.map((row) => row.reference));
		return earlier.filter((file) => !references.has(file.reference));
	}
	const chosen = $derived(rows.filter((row) => row.chosen));
	const waiting = $derived(rows.filter((row) => row.state === 'ready'));
	const retryable = $derived(rows.filter((row) => row.state === 'problem' && row.retryable));
	const totalBytes = $derived(rows.reduce((sum, row) => sum + row.size, 0));
	const doneCount = $derived(rows.filter((row) => row.state === 'sent').length);
	const allShownChosen = $derived(shown.length > 0 && shown.every((row) => row.chosen || row.state === 'sending'));

	// Once a second while sending: the speed over the last ten seconds, and how long the rest will take at it.
	$effect(() => {
		if (!running) return;
		const readings: [number, number][] = [[performance.now(), movedBytes]];
		const timer = setInterval(() => {
			const at = performance.now();
			readings.push([at, movedBytes]);
			while (readings.length > 2 && readings[0][0] < at - 10_000) readings.shift();
			const [firstAt, firstBytes] = readings[0];
			const seconds = (at - firstAt) / 1000;
			speed = seconds >= 3 ? (movedBytes - firstBytes) / seconds : 0;
			const left = rows.reduce((sum, row) => (row.state === 'ready' || row.state === 'sending' ? sum + row.size - row.sentBytes : sum), 0);
			secondsLeft = speed > 0 ? left / speed : null;
		}, 1000);
		return () => {
			clearInterval(timer);
			speed = 0;
			secondsLeft = null;
		};
	});

	function minutesLeft(): string {
		if (!running || secondsLeft === null) return '';
		if (secondsLeft < 60) return 'less than a minute left';
		const minutes = Math.round(secondsLeft / 60);
		return `about ${minutes} minute${minutes === 1 ? '' : 's'} left`;
	}

	/** How much of a file has gone, such as "73 of 87 MB" (design/intake-upload-progress). */
	function sentOf(row: Row): string {
		const total = fileSize(row.size);
		const sent = row.sentBytes < 1024 ? '0 KB' : fileSize(row.sentBytes);
		// The unit is said once when both are in it: "73 of 87 MB", but "412 KB of 87 MB".
		const unit = ` ${total.split(' ').at(-1)}`;
		return `${sent.endsWith(unit) ? sent.slice(0, -unit.length) : sent} of ${total}`;
	}

	function percentSent(row: Row): number {
		return row.size > 0 ? Math.floor((row.sentBytes / row.size) * 100) : 0;
	}

	/** Adds files to the table. A ZIP is opened here and each file inside gets its own row. */
	async function add(files: Iterable<File>) {
		const picked = [...files];
		if (fileInput) fileInput.value = '';
		if (folderInput) folderInput.value = '';
		const unpacked: File[] = [];
		const refusedZips: Row[] = [];
		for (const file of picked) {
			if (!isZipName(file.name)) {
				unpacked.push(file);
				continue;
			}
			const where = file.webkitRelativePath || file.name;
			try {
				for (const inside of unzipFiles(new Uint8Array(await file.arrayBuffer()))) {
					const opened = new File([inside.bytes as Uint8Array<ArrayBuffer>], inside.path.split('/').at(-1) ?? inside.path);
					Object.defineProperty(opened, 'webkitRelativePath', { value: `${where}/${inside.path}` });
					unpacked.push(opened);
				}
			} catch (problem) {
				if (!(problem instanceof ZipProblem)) sendProblem(problem, { code: 'uploads.unzip' });
				refusedZips.push({
					key: nextKey++,
					file,
					link: null,
					name: where,
					size: file.size,
					state: 'problem',
					sentBytes: 0,
					finishing: false,
					message: problem instanceof ZipProblem ? problem.message : 'This ZIP could not be opened.',
					retryable: false,
					chosen: false,
					reference: null,
					note: ''
				});
			}
		}
		const added: Row[] = [...refusedZips];
		for (const file of unpacked) {
			// Folders bring their hidden files with them (.DS_Store, desktop.ini); leave those out.
			if (file.name.startsWith('.') || file.name === 'desktop.ini' || file.name === 'Thumbs.db') continue;
			// A kind of file that is never accepted shows as a problem at once, not after Send.
			const refusal = refusedByName(file.name);
			added.push({
				key: nextKey++,
				file,
				link: null,
				name: file.webkitRelativePath || file.name,
				size: file.size,
				state: refusal ? 'problem' : 'ready',
				sentBytes: 0,
				finishing: false,
				message: refusal ?? '',
				retryable: !refusal,
				chosen: false,
				reference: null,
				note: ''
			});
		}
		rows = [...rows, ...added];
		problem = '';
	}

	function addLink() {
		if (!youtubeVideoIdentifier(linkText)) {
			linkProblem = 'That is not a link to a YouTube video.';
			return;
		}
		rows = [
			...rows,
			{
				key: nextKey++,
				file: null,
				link: linkText.trim(),
				name: linkText.trim(),
				size: 0,
				state: 'ready',
				sentBytes: 0,
				finishing: false,
				message: '',
				retryable: true,
				chosen: false,
				reference: null,
				note: ''
			}
		];
		linkText = '';
		linkProblem = '';
		linkOpen = false;
	}

	/** Every file in what was dropped, going into folders (File and Directory Entries API). */
	async function droppedFiles(transfer: DataTransfer): Promise<File[]> {
		const entries = [...transfer.items]
			.map((item) => (item.kind === 'file' ? item.webkitGetAsEntry?.() : null))
			.filter((entry): entry is FileSystemEntry => !!entry);
		if (entries.length === 0) return [...transfer.files];
		const files: File[] = [];
		async function walk(entry: FileSystemEntry, path: string): Promise<void> {
			if (entry.isFile) {
				const file = await new Promise<File>((resolve, reject) => (entry as FileSystemFileEntry).file(resolve, reject));
				files.push(path ? new File([file], file.name, { type: file.type, lastModified: file.lastModified }) : file);
				if (path) Object.defineProperty(files.at(-1)!, 'webkitRelativePath', { value: `${path}/${file.name}` });
				return;
			}
			const reader = (entry as FileSystemDirectoryEntry).createReader();
			for (;;) {
				const batch = await new Promise<FileSystemEntry[]>((resolve, reject) => reader.readEntries(resolve, reject));
				if (batch.length === 0) break;
				for (const child of batch) await walk(child, path ? `${path}/${entry.name}` : entry.name);
			}
		}
		for (const entry of entries) await walk(entry, '');
		return files;
	}

	onMount(() => {
		const hasFiles = (event: DragEvent) => [...(event.dataTransfer?.types ?? [])].includes('Files');
		const enter = (event: DragEvent) => {
			if (!hasFiles(event)) return;
			event.preventDefault();
			dragDepth += 1;
			const items = [...(event.dataTransfer?.items ?? [])];
			dragCount = items.length;
			dragAllFiles = items.length > 0 && items.every((item) => item.kind === 'file' && item.type !== '');
		};
		const over = (event: DragEvent) => {
			if (hasFiles(event)) event.preventDefault();
		};
		const leave = (event: DragEvent) => {
			if (hasFiles(event)) dragDepth = Math.max(0, dragDepth - 1);
		};
		const drop = async (event: DragEvent) => {
			if (!hasFiles(event) || !event.dataTransfer) return;
			event.preventDefault();
			dragDepth = 0;
			await add(await droppedFiles(event.dataTransfer));
		};
		window.addEventListener('dragenter', enter);
		window.addEventListener('dragover', over);
		window.addEventListener('dragleave', leave);
		window.addEventListener('drop', drop);
		const warn = (event: BeforeUnloadEvent) => {
			if (running) event.preventDefault();
		};
		window.addEventListener('beforeunload', warn);
		return () => {
			window.removeEventListener('dragenter', enter);
			window.removeEventListener('dragover', over);
			window.removeEventListener('dragleave', leave);
			window.removeEventListener('drop', drop);
			window.removeEventListener('beforeunload', warn);
		};
	});

	function iconFor(row: Row) {
		if (row.link) return Link;
		const type = row.file?.type ?? '';
		if (type.startsWith('image/')) return Image;
		if (type.startsWith('audio/')) return AudioLines;
		if (type.startsWith('video/')) return Film;
		return FileText;
	}

	const pause = (milliseconds: number) => new Promise((resolve) => setTimeout(resolve, milliseconds));

	async function post(address: string, body: unknown): Promise<{ ok: boolean; status: number; data: Record<string, unknown> }> {
		for (let attempt = 1; ; attempt++) {
			const response = await fetch(address, {
				method: 'POST',
				headers: { 'content-type': 'application/json' },
				body: JSON.stringify(body),
				signal: AbortSignal.timeout(requestTimeout)
			});
			// The per-minute guard against runaway scripts: wait and carry on.
			if (response.status === 429 && attempt < 20) {
				strained = true;
				await pause(5000);
				continue;
			}
			const data = (await response.json().catch(() => /* expected: an answer that is not JSON keeps the status text as its message. */ ({ message: response.statusText }))) as Record<string, unknown>;
			return { ok: response.ok, status: response.status, data };
		}
	}

	/** Counts bytes that have left this computer for a file, or come back to it when a piece must go again. */
	function moved(row: Row, bytes: number, now = true) {
		row.sentBytes += bytes;
		sentBytes += bytes;
		if (now) movedBytes += bytes;
	}

	/** Waits for a place for one request; the oldest file's pieces go first. */
	function takePlace(order: number): Promise<void> {
		if (placesTaken < places && waitingForPlace.length === 0) {
			placesTaken += 1;
			return Promise.resolve();
		}
		return new Promise((go) => {
			waitingForPlace.push({ order, go });
			// The sort keeps the order of equals, so one file's pieces go in turn.
			waitingForPlace.sort((first, second) => first.order - second.order);
		});
	}

	/** Gives a place back, to the oldest file waiting, or to the next file in the table. */
	let placeFreed: () => void = () => {};
	function givePlace() {
		placesTaken -= 1;
		handOutPlaces();
		placeFreed();
	}

	function handOutPlaces() {
		while (placesTaken < places && waitingForPlace.length > 0) {
			placesTaken += 1;
			waitingForPlace.shift()!.go();
		}
	}

	/**
	 * Sends one piece with XMLHttpRequest, which, unlike fetch, tells how much
	 * of the body has gone, so the row can move byte by byte. Tries again twice
	 * if the connection drops or nothing comes back.
	 */
	async function sendPiece(row: Row, reference: string, number: number, piece: Blob): Promise<{ status: number; data: Record<string, unknown> }> {
		for (let attempt = 1; ; attempt++) {
			let gone = 0;
			try {
				return await new Promise((resolve, reject) => {
					const request = new XMLHttpRequest();
					request.open('PUT', `/uploads/pieces/${reference}/${number}`);
					request.timeout = pieceTimeout;
					request.upload.onprogress = (event) => {
						const now = Math.min(event.loaded, piece.size);
						moved(row, now - gone);
						gone = now;
					};
					request.onload = () => {
						let data: Record<string, unknown> = {};
						try {
							data = JSON.parse(request.responseText) as Record<string, unknown>;
						} catch {
							// expected: an answer that is not JSON; the row says it stopped.
							data = {};
						}
						resolve({ status: request.status, data });
					};
					request.onerror = () => reject(new Error('The connection dropped.'));
					request.ontimeout = () => reject(new Error('Nothing came back in time.'));
					request.onabort = () => reject(new Error('The piece was stopped.'));
					request.send(piece);
				});
			} catch (problem) {
				// The bytes counted for this try went for nothing: take them back before sending the piece again.
				moved(row, -gone);
				if (attempt >= 3) throw problem;
				await pause(2000 * attempt);
			}
		}
	}

	function stop(row: Row, message: string, canRetry = true) {
		row.state = 'problem';
		row.message = message;
		row.retryable = canRetry;
		row.finishing = false;
	}

	/** Returns false when the answers were refused, which stops the whole batch. Called holding a place, which it gives back. */
	async function sendLink(row: Row): Promise<boolean> {
		row.state = 'sending';
		let added: Awaited<ReturnType<typeof post>>;
		try {
			added = await post('/uploads/links', { link: row.link, groupIdentifier, ...extra() });
		} finally {
			givePlace();
		}
		if (added.data.errors) {
			row.state = 'ready';
			refused?.(added.data.errors as Record<string, string>);
			return false;
		}
		if (added.ok) row.state = 'sent';
		else stop(row, String(added.data.message ?? 'It could not be added.'), false);
		return true;
	}

	/**
	 * Sends one file. It is called holding a place, used to start the file and
	 * send its first missing piece; the first piece must arrive before the
	 * others, because the server learns the kind of file from it. The rest then
	 * go several at once, each waiting for a place of its own.
	 */
	async function sendFile(row: Row): Promise<boolean> {
		const file = row.file!;
		row.state = 'sending';
		let holding = true;
		const letGo = () => {
			if (holding) givePlace();
			holding = false;
		};
		try {
			const started = await post('/uploads/pieces', {
				fileName: file.name,
				sizeBytes: file.size,
				groupIdentifier,
				...extra(),
				...(row.note ? { note: row.note } : {})
			});
			if (!started.ok) {
				if (started.data.errors) {
					row.state = 'ready';
					refused?.(started.data.errors as Record<string, string>);
					return false;
				}
				stop(row, String(started.data.message ?? 'It could not be sent.'), started.status !== 413 && started.status !== 403);
				return true;
			}
			const reference = String(started.data.reference);
			row.reference = reference;
			const size = Number(started.data.pieceBytes);
			const count = Number(started.data.pieceCount);
			const received = new Set(started.data.received as number[]);
			const pieceOf = (number: number) => file.slice((number - 1) * size, Math.min(number * size, file.size));
			// Pieces that arrived before a stop count as sent, but not toward the speed.
			moved(row, [...received].reduce((sum, number) => sum + pieceOf(number).size, 0) - row.sentBytes, false);
			const missing = Array.from({ length: count }, (_, index) => index + 1).filter((number) => !received.has(number));
			let stopped = false;

			/** Sends one piece; false when the file stopped. */
			const send = async (number: number): Promise<boolean> => {
				// The pause button, or another piece's problem, can stop the file while this piece waits.
				if (stopped || (row.state as RowState) !== 'sending') return false;
				const piece = pieceOf(number);
				let answer: Awaited<ReturnType<typeof sendPiece>>;
				try {
					answer = await sendPiece(row, reference, number, piece);
				} catch {
					// expected: the row says the connection dropped, and the piece can be sent again.
					strained = true;
					if (!stopped) stop(row, 'The connection dropped.');
					stopped = true;
					return false;
				}
				if (answer.status === 422) {
					if (!stopped) stop(row, String(answer.data.reason ?? 'It could not be accepted.'), false);
					stopped = true;
					return false;
				}
				if (answer.status < 200 || answer.status >= 300) {
					if (answer.status === 429) strained = true;
					if (!stopped) stop(row, String(answer.data.message ?? 'It stopped.'));
					stopped = true;
					return false;
				}
				return true;
			};

			// A file with every piece already sent opens at once.
			if (missing.length === 0) row.opened?.();
			if (missing.length > 0) {
				const first = missing.shift()!;
				const carryOn = await send(first);
				row.opened?.();
				if (!carryOn) return true;
				// The other pieces ask for their places before this one is given back, so it goes to them and not to a new file.
				const rest = Promise.all(
					missing.map(async (number) => {
						await takePlace(row.key);
						try {
							await send(number);
						} finally {
							givePlace();
						}
					})
				);
				letGo();
				await rest;
				if (stopped || (row.state as RowState) !== 'sending') return true;
			}
			letGo();
			row.finishing = true;
			const done = await post(`/uploads/pieces/${reference}/finish`, {});
			row.finishing = false;
			if (!done.ok) {
				// 422: refused, such as a second copy of a file already sent, so sending it again would not help.
				stop(row, String(done.data.message ?? 'It could not be finished.'), done.status !== 422);
				return true;
			}
			row.state = 'sent';
			moved(row, row.size - row.sentBytes, false);
			return true;
		} finally {
			letGo();
		}
	}

	async function sendAll() {
		problem = '';
		if (running) return;
		if (waiting.length === 0) {
			problem = 'Add a file first.';
			return;
		}
		if (!ready()) return;
		groupIdentifier ||= crypto.randomUUID();
		running = true;
		let stopped = false;
		const next = () => (stopped ? undefined : rows.find((row) => row.state === 'ready'));
		let active = 0;
		let roundStart = Date.now();
		let roundBytes = movedBytes;
		let roundFiles = 0;
		let lastRate = 0;
		strained = false;
		places = firstAtOnce;
		let allDone: () => void = () => {};
		const done = new Promise<void>((resolve) => (allDone = resolve));

		/** After each file: a full round at this many places sets the next round's number. */
		function adjust() {
			if (strained) {
				strained = false;
				places = Math.max(fewestAtOnce, places - 2);
				roundFiles = 0;
				roundStart = Date.now();
				roundBytes = movedBytes;
				return;
			}
			roundFiles += 1;
			if (roundFiles < places) return;
			const seconds = Math.max((Date.now() - roundStart) / 1000, 0.001);
			// Files and bytes both count, so a round of small files and a round of large ones are each judged fairly.
			const rate = roundFiles / seconds + (movedBytes - roundBytes) / (1024 * 1024) / seconds;
			if (rate >= lastRate && places < mostAtOnce) places += 1;
			lastRate = rate;
			roundFiles = 0;
			roundStart = Date.now();
			roundBytes = movedBytes;
			handOutPlaces();
		}

		/** Starts the next files while a place is free and no file already started is waiting for one. */
		function startMore() {
			for (let row = next(); row && placesTaken < places && waitingForPlace.length === 0 && openingBytes < mostOpeningBytes; row = next()) {
				// The place is taken before the file starts, so this loop sees it gone.
				placesTaken += 1;
				active += 1;
				const sending = row;
				const opening = Math.min(row.size, pieceBytes);
				openingBytes += opening;
				sending.opened = () => {
					openingBytes -= opening;
					sending.opened = undefined;
				};
				void (async () => {
					try {
						const carryOn = sending.link ? await sendLink(sending) : await sendFile(sending);
						if (!carryOn) stopped = true;
					} catch (problem) {
						sendProblem(problem, { code: 'uploads.send' });
						strained = true;
						stop(sending, 'Something went wrong. Check your connection.');
					}
					sending.opened?.();
					active -= 1;
					adjust();
					startMore();
					if (active === 0) allDone();
				})();
			}
		}
		placeFreed = startMore;
		try {
			startMore();
			if (active === 0) allDone();
			await done;
		} finally {
			placeFreed = () => {};
			running = false;
		}
		if (!stopped && rows.length > 0 && rows.every((row) => row.state === 'sent')) finished?.(rows.length);
		else if (counts.problem > 0) tab = 'problem';
	}

	function retryProblems() {
		for (const row of retryable) {
			row.state = 'ready';
			row.message = '';
		}
		void sendAll();
	}

	/** Takes rows out of the table, and what they sent out of the total. */
	function remove(gone: (row: Row) => boolean) {
		for (const row of rows) if (gone(row)) sentBytes -= row.sentBytes;
		rows = rows.filter((row) => !gone(row));
	}

	function removeChosen() {
		remove((row) => row.chosen && row.state !== 'sending');
	}

	/** Gives the chosen files that are not sent yet their own note. */
	function saveNote() {
		for (const row of chosen) if (row.state !== 'sent' && row.state !== 'sending') row.note = noteText.trim();
		noteOpen = false;
		noteText = '';
	}

	/** The second line of a row on a phone: its status, then its size or where it was filed (design/upload-table, mockup 4). */
	function rowDetail(row: Row): string {
		if (row.state === 'problem' || row.state === 'sending') return '';
		const after = row.reference ? earlierByReference.get(row.reference) : undefined;
		if (after?.filedAs) return after.filedAs;
		return row.link ? 'Video' : fileSize(row.size);
	}

	function chooseShown(value: boolean) {
		for (const row of shown) if (row.state !== 'sending') row.chosen = value;
	}

	const tabs = [
		{ value: 'all', label: 'All' },
		{ value: 'ready', label: 'Ready', phone: false },
		{ value: 'sending', label: 'Sending' },
		{ value: 'sent', label: 'Sent', phone: false },
		{ value: 'problem', label: 'Problems' }
	] as const;
</script>

<div class="sender" class:with-aside={!!aside}>
	<div class="main">
		<div class="strip" class:empty={counts.all === 0}>
			<span class="strip-icon"><Upload size={counts.all === 0 ? 32 : 20} aria-hidden="true" /></span>
			<span class="strip-text"
				><strong>{aside ? 'Drop files here' : `Drop files${folders ? ' or folders' : ''} anywhere on this page`}</strong></span
			>
			<label class="button button-quiet pick">
				<Upload size={18} aria-hidden="true" /> <span class="wide-only">Files</span><span class="phone-only">Choose files</span>
				<input bind:this={fileInput} class="visually-hidden" type="file" multiple onchange={(event) => void add(event.currentTarget.files ?? [])} />
			</label>
			{#if folders}
				<label class="button button-quiet pick folder-pick">
					<FolderUp size={18} aria-hidden="true" /> Folder
					<input
						bind:this={folderInput}
						class="visually-hidden"
						type="file"
						webkitdirectory
						onchange={(event) => void add(event.currentTarget.files ?? [])}
					/>
				</label>
			{/if}
			{#if youtube}
				<button class="button button-quiet" type="button" aria-expanded={linkOpen} onclick={() => (linkOpen = !linkOpen)}>
					<Link size={18} aria-hidden="true" /> YouTube
				</button>
			{/if}
			{#if counts.all === 0}
				<span class="strip-kinds small muted">PDF, Word, Excel, text, pictures, sound and video.</span>
			{/if}
		</div>
		{#if linkOpen}
			<div class="field">
				<label for="youtube-link">YouTube video</label>
				{#if linkProblem}<p class="field-error">{linkProblem}</p>{/if}
				<div class="inline">
					<input
						id="youtube-link"
						type="text"
						inputmode="url"
						placeholder="https://www.youtube.com/watch?v=…"
						bind:value={linkText}
						onkeydown={(event) => {
							if (event.key === 'Enter') {
								event.preventDefault();
								addLink();
							}
						}}
					/>
					<button class="button button-quiet" type="button" onclick={addLink}>Add</button>
				</div>
			</div>
		{/if}

		{#if counts.all > 0}
			<div class="toolbar">
				<nav class="tabs" aria-label="Show">
					{#each tabs as choice (choice.value)}
						<button
							type="button"
							class:wide-only={'phone' in choice}
							class:on={tab === choice.value}
							aria-pressed={tab === choice.value}
							onclick={() => (tab = choice.value)}
						>
							{choice.label} <span class="count">{counts[choice.value]}</span>
						</button>
					{/each}
				</nav>
				<span class="grow"></span>
				{#if chosen.length > 0}
					<span class="small muted wide-only">{chosen.length} chosen</span>
					{#if notes}
						<button
							class="icon-button wide-only"
							type="button"
							aria-label="Add a note to the chosen files"
							title="Add a note to the chosen files"
							aria-expanded={noteOpen}
							onclick={() => {
								noteOpen = !noteOpen;
								noteText = chosen.find((row) => row.note)?.note ?? '';
							}}
						>
							<Pencil size={20} />
						</button>
					{/if}
					<button class="icon-button wide-only" type="button" aria-label="Remove the chosen files" title="Remove the chosen files" onclick={removeChosen}>
						<Trash size={20} />
					</button>
				{/if}
				{#if finding}
					<input class="find wide-only" type="search" aria-label="Find a file" placeholder="Find a file" bind:value={findText} />
				{/if}
				<button
					class="icon-button wide-only"
					type="button"
					aria-label="Find a file"
					title="Find a file"
					aria-pressed={finding}
					onclick={() => {
						finding = !finding;
						if (!finding) findText = '';
					}}
				>
					<Search size={20} />
				</button>
			</div>
			{#if noteOpen && chosen.length > 0}
				<div class="field note-form">
					<label for="chosen-note">Note for the {chosen.length} chosen file{chosen.length === 1 ? '' : 's'}</label>
					<p class="hint">Such as which pull-list item it is, or what could not be got.</p>
					<textarea id="chosen-note" rows="2" bind:value={noteText}></textarea>
					<div class="inline">
						<button class="button button-quiet" type="button" onclick={saveNote}>Save note</button>
						<button class="button button-quiet" type="button" onclick={() => (noteOpen = false)}>Cancel</button>
					</div>
				</div>
			{/if}

			<div class="table-wrap">
				<table>
					<thead>
						<tr>
							<th class="choose">
								<input
									type="checkbox"
									aria-label="Choose every file shown"
									checked={allShownChosen}
									onchange={(event) => chooseShown(event.currentTarget.checked)}
								/>
							</th>
							<th>Name</th>
							<th class="number">Size</th>
							<th>Status</th>
							<th>Virus check</th>
							{#if filedColumn}<th>Filed as</th>{/if}
							<th><span class="visually-hidden">Actions</span></th>
						</tr>
					</thead>
					<tbody>
						{#each shown as row (row.key)}
							{@const Icon = iconFor(row)}
							<tr class:chosen={row.chosen} class:problem={row.state === 'problem'}>
								<td class="choose">
									<input type="checkbox" aria-label="Choose {row.name}" bind:checked={row.chosen} disabled={row.state === 'sending'} />
								</td>
								<td class="name">
									<span class="name-line"><Icon size={18} aria-hidden="true" /> <span class="text">{row.name}</span></span>
									{#if row.note}<span class="row-note small muted">Note: {row.note}</span>{/if}
									<span class="phone-only phone-detail small">
										{@render rowStatus(row)}{#if rowDetail(row)}<span class="muted">&nbsp;· {rowDetail(row)}</span>{/if}
									</span>
								</td>
								<td class="number">{row.link ? 'Video' : fileSize(row.size)}</td>
								<td class="status" aria-live="polite">{@render rowStatus(row)}</td>
								<td class="scan">
									{#if row.state === 'sent' && !row.link}{@render scanBadge(
											listed(row) ? listed(row)?.scan : 'checking'
										)}{/if}
								</td>
								{#if filedColumn}<td class="small filed">{row.reference ? (earlierByReference.get(row.reference)?.filedAs ?? '') : ''}</td>{/if}
								<td class="actions">
									{#if row.state === 'sending' && row.file}
										<button class="icon-button" type="button" aria-label="Pause {row.name}" title="Pause" onclick={() => (row.state = 'paused')}>
											<Pause size={18} />
										</button>
									{:else if row.state === 'paused'}
										<button
											class="icon-button"
											type="button"
											aria-label="Carry on with {row.name}"
											title="Carry on"
											onclick={() => {
												row.state = 'ready';
												void sendAll();
											}}
										>
											<Play size={18} />
										</button>
									{:else if row.state === 'problem' && row.retryable}
										<button
											class="icon-button"
											type="button"
											aria-label="Try {row.name} again"
											title="Try again"
											onclick={() => {
												row.state = 'ready';
												row.message = '';
												void sendAll();
											}}
										>
											<RefreshCw size={18} />
										</button>
									{:else if row.state !== 'sent' && row.state !== 'sending'}
										<button
											class="icon-button"
											type="button"
											aria-label="Remove {row.name}"
											title="Remove"
											onclick={() => remove((other) => other === row)}
										>
											<X size={18} />
										</button>
									{/if}
								</td>
							</tr>
						{/each}
						{#each shownEarlier as file (file.reference)}
							<tr class:problem={file.problem}>
								<td class="choose"></td>
								<td class="name">
									<span class="name-line"><FileText size={18} aria-hidden="true" /> <span class="text">{file.name}</span></span>
									<span class="phone-only phone-detail small">
										{@render earlierStatus(file)}{#if file.filedAs}<span class="muted">&nbsp;· {file.filedAs}</span>{:else if !file.problem && file.sizeBytes}<span
												class="muted">&nbsp;· {fileSize(file.sizeBytes)}</span
											>{/if}
									</span>
								</td>
								<td class="number">{fileSize(file.sizeBytes)}</td>
								<td class="status">{@render earlierStatus(file)}</td>
								<td class="scan">{@render scanBadge(file.scan)}</td>
								{#if filedColumn}<td class="small filed">{file.filedAs ?? ''}</td>{/if}
								<td class="actions"></td>
							</tr>
						{/each}
					</tbody>
				</table>
			</div>
		{/if}

		{#if problem}
			<div class="notice notice-problem" role="alert"><p>{problem}</p></div>
		{/if}

		{#if rows.length > 0}
			<div class="foot">
				<span>
					<strong>{doneCount.toLocaleString('en-US')} of {rows.length.toLocaleString('en-US')} sent</strong>
					<span class="small muted foot-detail">
						<span class="wide-only">·</span> {sentBytes < 1024 ? '0 KB' : fileSize(sentBytes)} of {fileSize(totalBytes) || '0 KB'}{#if running && speed > 0}{' '}· {fileSize(speed)}/s{/if}{#if minutesLeft()}{' '}· {minutesLeft()}{/if}
					</span>
				</span>
				<span class="bar wide" aria-hidden="true"><span style:width="{totalBytes ? Math.floor((sentBytes / totalBytes) * 100) : 0}%"></span></span>
				<span class="grow"></span>
				{#if retryable.length > 0 && !running}
					<button class="button button-quiet" type="button" onclick={retryProblems}><RefreshCw size={18} aria-hidden="true" /> Retry problems</button>
				{/if}
				{#if !aside}
					<button class="button send" type="button" disabled={running || waiting.length === 0} onclick={sendAll}>
						<Upload size={18} aria-hidden="true" />
						{running ? 'Sending…' : waiting.length > 0 ? sendLabel(waiting.length) : 'Send'}
					</button>
				{/if}
			</div>
		{/if}
	</div>

	{#if aside}
		<aside class="panel">
			{@render aside({ sending: running })}
			<button class="button send-beside" type="button" disabled={running || waiting.length === 0} onclick={sendAll}>
				<Upload size={18} aria-hidden="true" />
				{running ? 'Sending…' : waiting.length > 0 ? sendLabel(waiting.length) : 'Send'}
			</button>
		</aside>
	{/if}
</div>

{#snippet rowStatus(row: Row)}
	{#if row.state === 'sending'}
		{#if row.finishing}
			<span class="small sent-line"><strong>Finishing</strong> <span class="muted">· {fileSize(row.size)} sent</span></span>
			<span class="bar" aria-hidden="true"><span style:width="100%"></span></span>
		{:else}
			<!-- The words change many times a second, so a screen reader hears the percent only at each tenth. -->
			<span class="small sent-line" aria-hidden="true"><strong>{sentOf(row)}</strong> <span class="muted">· {percentSent(row)}%</span></span>
			<span class="visually-hidden">Sending, {Math.floor(percentSent(row) / 10) * 10}% of {fileSize(row.size)}</span>
			<span class="bar" aria-hidden="true"><span style:width="{percentSent(row)}%"></span></span>
		{/if}
	{:else if row.state === 'paused'}
		<span class="small">Paused at {sentOf(row)}</span>
	{:else if row.state === 'sent'}
		{@const after = listed(row)}
		{#if after}
			<span class="state" class:done={after.done} class:bad={after.problem} class:muted={!after.done && !after.problem}>
				{#if after.done}<CircleCheck size={16} aria-hidden="true" />{:else if after.problem}<CircleAlert
						size={16}
						aria-hidden="true"
					/>{:else}<Clock size={16} aria-hidden="true" />{/if}
				{after.statusText}
			</span>
		{:else}
			<span class="state done"><CircleCheck size={16} aria-hidden="true" /> Sent</span>
		{/if}
	{:else if row.state === 'problem'}
		<span class="state bad"><CircleAlert size={16} aria-hidden="true" /> {row.message}</span>
	{:else}
		<span class="state muted">Ready</span>
	{/if}
{/snippet}

{#snippet earlierStatus(file: EarlierFile)}
	<span class="state" class:done={file.done} class:bad={file.problem} class:muted={!file.done && !file.problem}>
		{#if file.done}<CircleCheck size={16} aria-hidden="true" />{:else if file.problem}<CircleAlert
				size={16}
				aria-hidden="true"
			/>{:else}<Clock size={16} aria-hidden="true" />{/if}
		{file.statusText}
	</span>
{/snippet}

{#snippet scanBadge(scan: EarlierFile['scan'])}
	{#if scan === 'clean'}
		<span class="badge clean"><ShieldCheck size={14} aria-hidden="true" /> Clean</span>
	{:else if scan === 'flagged'}
		<span class="badge flagged"><ShieldX size={14} aria-hidden="true" /> Flagged</span>
	{:else if scan === 'checking'}
		<span class="badge checking"><ShieldEllipsis size={14} aria-hidden="true" /> Checking</span>
	{/if}
{/snippet}

{#if dragDepth > 0}
	<div class="drop-over" aria-hidden="true">
		<div class="drop-card">
			<Upload size={44} />
			<p>{dragCount > 1 ? `Drop to add ${dragCount} ${dragAllFiles ? 'files' : 'items'}` : 'Drop to add'}</p>
		</div>
	</div>
{/if}

<style>
	.sender {
		min-width: 0;
	}
	.strip .button,
	.foot .button,
	.send-beside {
		gap: var(--space-2);
	}
	.sender.with-aside {
		display: grid;
		grid-template-columns: minmax(0, 1fr) 22rem;
		gap: var(--space-5);
		align-items: start;
	}
	@media (max-width: 60rem) {
		.sender.with-aside {
			grid-template-columns: minmax(0, 1fr);
		}
	}
	.main {
		min-width: 0;
	}
	.strip {
		display: flex;
		flex-wrap: wrap;
		align-items: center;
		gap: var(--space-3);
		border: 2px dashed var(--color-control-border);
		border-radius: var(--radius-panel);
		padding: var(--space-3) var(--space-4);
		background: var(--color-surface);
		margin-bottom: var(--space-4);
	}
	.strip-icon {
		display: inline-flex;
	}
	.strip-text {
		flex: 1;
		min-width: 12rem;
	}
	/* Before any file is added: a large drop area, as drawn (design/upload-table, mockup 2). */
	.strip.empty {
		justify-content: center;
		min-height: 14rem;
		padding: var(--space-5);
		text-align: center;
	}
	.strip.empty .strip-icon {
		flex-basis: 100%;
		justify-content: center;
		color: var(--color-link);
	}
	.strip.empty .strip-text {
		flex-basis: 100%;
		min-width: 0;
	}
	.strip-kinds {
		flex-basis: 100%;
	}
	.phone-only {
		display: none;
	}
	.row-note {
		display: block;
		margin: 2px 0 0 calc(18px + var(--space-2));
		overflow-wrap: anywhere;
	}
	.note-form {
		max-width: 40rem;
		margin: var(--space-2) 0 var(--space-3);
	}
	.pick {
		cursor: pointer;
	}
	.pick:focus-within {
		outline: 3px solid var(--focus-ring);
		outline-offset: 2px;
	}
	.inline {
		display: flex;
		gap: var(--space-2);
	}
	.toolbar {
		display: flex;
		flex-wrap: wrap;
		align-items: center;
		gap: var(--space-2);
		margin-bottom: var(--space-2);
	}
	.grow {
		flex: 1;
	}
	.tabs {
		display: flex;
		flex-wrap: wrap;
		border-bottom: 1px solid var(--color-line);
	}
	.tabs button {
		font: inherit;
		font-weight: var(--font-weight-semibold);
		color: var(--color-ink-muted);
		background: transparent;
		border: 0;
		border-bottom: 3px solid transparent;
		padding: var(--space-2) var(--space-3);
		cursor: pointer;
		min-height: 44px;
	}
	.tabs button.on {
		color: var(--color-ink);
		border-bottom-color: var(--color-action);
	}
	.tabs .count {
		font-weight: normal;
	}
	.find {
		width: 14rem;
	}
	.table-wrap {
		overflow-x: auto;
	}
	td {
		vertical-align: middle;
	}
	.choose {
		width: 2.5rem;
	}
	.choose input {
		width: 20px;
		height: 20px;
	}
	/* Column headings in small capitals with no fill, as drawn (design/upload-table, mockup 1). */
	thead th {
		white-space: nowrap;
		background: transparent;
		color: var(--color-ink-muted);
		font-size: var(--font-size-small);
		text-transform: uppercase;
		letter-spacing: 0.04em;
		border-bottom: 2px solid var(--color-line);
	}
	input[type='checkbox'] {
		accent-color: var(--color-link);
	}
	.name {
		min-width: 14rem;
	}
	.name-line {
		display: flex;
		gap: var(--space-2);
		align-items: center;
		min-width: 0;
	}
	.name :global(svg) {
		color: var(--color-link);
		flex: none;
	}
	.name .text {
		overflow-wrap: anywhere;
	}
	.number {
		text-align: right;
		white-space: nowrap;
		font-variant-numeric: tabular-nums;
	}
	.status {
		min-width: 11rem;
	}
	/* "73 of 87 MB · 84%": the amount sent, then the percent, the numbers in even columns (design/intake-upload-progress). */
	.sent-line {
		font-variant-numeric: tabular-nums;
		white-space: nowrap;
	}
	.sent-line strong {
		font-weight: var(--font-weight-semibold);
	}
	.sent-line .muted {
		color: var(--color-ink-muted);
	}
	.state {
		display: inline-flex;
		gap: 6px;
		align-items: center;
		font-weight: var(--font-weight-semibold);
	}
	.state.done {
		color: var(--color-link);
	}
	.state.bad {
		color: var(--color-danger);
	}
	.state.muted {
		color: var(--color-ink-muted);
	}
	.filed {
		overflow-wrap: anywhere;
	}
	.scan {
		white-space: nowrap;
	}
	.badge {
		display: inline-flex;
		gap: 4px;
		align-items: center;
		border-radius: 999px;
		padding: 1px var(--space-2);
		font-size: var(--font-size-small);
		font-weight: var(--font-weight-semibold);
		border: 1px solid currentColor;
	}
	.badge.clean {
		color: var(--color-link);
	}
	.badge.flagged {
		color: var(--color-danger);
	}
	.badge.checking {
		color: var(--color-ink-muted);
	}
	tr.chosen {
		background: color-mix(in srgb, var(--color-link) 10%, transparent);
	}
	tr.problem {
		background: color-mix(in srgb, var(--color-danger) 7%, transparent);
	}
	.actions {
		text-align: right;
		white-space: nowrap;
	}
	.bar {
		display: block;
		height: 6px;
		width: 10rem;
		max-width: 100%;
		border-radius: 3px;
		background: var(--color-line);
		margin-top: 4px;
	}
	.bar.wide {
		width: 14rem;
		margin: 0;
	}
	.bar > span {
		display: block;
		height: 100%;
		border-radius: 3px;
		background: var(--color-link);
	}
	.foot {
		position: sticky;
		bottom: 0;
		display: flex;
		flex-wrap: wrap;
		align-items: center;
		gap: var(--space-3);
		background: var(--color-surface-raised, var(--color-paper));
		border: 1px solid var(--color-line);
		border-radius: var(--radius-panel);
		padding: var(--space-3) var(--space-4);
		margin-top: var(--space-4);
		z-index: 2;
	}
	.panel {
		border: 1px solid var(--color-line);
		border-radius: var(--radius-panel);
		padding: var(--space-4);
		background: var(--color-surface-raised, var(--color-paper));
	}
	.send-beside {
		width: 100%;
		justify-content: center;
		margin-top: var(--space-3);
	}
	.drop-over {
		position: fixed;
		inset: 0;
		z-index: 50;
		display: grid;
		place-items: center;
		background: color-mix(in srgb, var(--color-link) 22%, transparent);
		outline: 4px dashed var(--color-link);
		outline-offset: -14px;
		pointer-events: none;
	}
	.drop-card {
		background: var(--color-paper);
		color: var(--color-ink);
		border-radius: var(--radius-panel);
		padding: var(--space-5) var(--space-6, 2.5rem);
		text-align: center;
	}
	.drop-card :global(svg) {
		color: var(--color-link);
	}
	.drop-card p {
		font-size: 1.375rem;
		font-weight: var(--font-weight-bold, 700);
		margin: var(--space-2) 0 0;
	}
	/*
	 * Phones (design/upload-table, mockup 4): a compact list of two-line rows
	 * (the name, then the status with the size or where it was filed), no
	 * checkboxes, one "Choose files" button, only the All, Sending and Problems
	 * tabs, and a full-width Send button.
	 */
	@media (max-width: 40rem) {
		.wide-only {
			display: none !important;
		}
		.phone-only {
			display: revert;
		}
		.strip,
		.strip.empty {
			justify-content: center;
			min-height: 0;
			padding: var(--space-3);
		}
		.strip-icon,
		.strip-text,
		.folder-pick,
		.strip-kinds {
			display: none;
		}
		thead {
			display: none;
		}
		tr {
			display: grid;
			grid-template-columns: minmax(0, 1fr) auto;
			gap: 0 var(--space-2);
			align-items: center;
			border-bottom: 1px solid var(--color-line);
			padding: var(--space-3) 0;
		}
		tr.chosen,
		tr.problem {
			background: transparent;
		}
		td {
			border: 0;
			padding: 0;
		}
		td.choose,
		td.number,
		td.status,
		td.scan,
		td.filed {
			display: none;
		}
		td.name {
			grid-column: 1;
			min-width: 0;
			font-weight: var(--font-weight-semibold);
		}
		td.actions {
			grid-column: 2;
		}
		.phone-detail {
			display: flex;
			flex-wrap: wrap;
			align-items: center;
			margin: var(--space-1) 0 0 calc(18px + var(--space-2));
			font-weight: normal;
		}
		.phone-detail .bar {
			order: 3;
			flex-basis: 100%;
			width: auto;
		}
		.foot {
			gap: var(--space-2) var(--space-3);
		}
		/* On a phone the amount, speed and time left go on their own line under the count (design/intake-upload-progress, mockup 4). */
		.foot-detail {
			display: block;
		}
		.bar.wide {
			flex: 1 1 100%;
		}
		.foot .grow {
			display: none;
		}
		.foot .button {
			flex-basis: 100%;
			justify-content: center;
		}
	}
</style>

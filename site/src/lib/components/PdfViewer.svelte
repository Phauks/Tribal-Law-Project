<!--
	@component
	The site's own PDF viewer, for the document text card
	(DocumentText.svelte). The browser's viewer showed a PDF's own embedded
	title, such as "C:\03wpd\03ibi" on the Interior Board of Indian Appeals'
	files, and on phones often showed nothing at all. This one draws each page
	with pdf.js (pdfjs-dist, Apache 2.0), loaded only when a PDF is shown, so
	no other page carries it.

	Its bar names the record, not the file's metadata; the card above it gives the page count.
	Pages are drawn as they come near the screen, each with a layer of its
	words over it, so a reader can select, find and cite a passage as in a
	text. The file is never changed: its SHA-256 must match the publisher's.
	Every page has an anchor, #pdf-page-N, and #page=N in the address opens
	the file at that page, as the browser's viewer did.
-->
<script lang="ts">
	import { onMount, tick } from 'svelte';
	import { page as shownPage } from '$app/state';
	import FileText from '@lucide/svelte/icons/file-text';
	import { sendProblem } from '#lib/problem-reports.ts';
	import { pdfDecoderFolder } from '#lib/pdf-decoders.ts';
	import { joinedWords, matchesIn, type JoinedWords, type WordPiece } from '#lib/pdf-find.ts';
	// pdf.js's worker, which reads the file: its address only, so the page can
	// ask for it from the start (below). It is the larger part of pdf.js.
	import workerAddress from 'pdfjs-dist/build/pdf.worker.min.mjs?url';

	interface Props {
		/** The file's address on this site, /copies/<key>. */
		file: string;
		/** The record's title, shown in the bar. */
		title: string;
		/** The file's name, shown after the title. */
		name: string;
		/** The page to open at, from 1. */
		startPage?: number;
		/** Says how many pages the file has once it is read. */
		onpages?: (count: number) => void;
		/** Called with the page's number when its words are laid over its picture, so matches in them can be marked and a text beside the scan can follow them. */
		onwords?: (page: number) => void;
	}

	let { file, title, name, startPage, onpages, onwords }: Props = $props();

	let pageCount = $state(0);
	let failed = $state(false);
	let frame = $state<HTMLDivElement>();
	let width = $state(0);

	// pdf.js's own types are large; the viewer uses a few calls of its API.
	// eslint-disable-next-line @typescript-eslint/no-explicit-any -- pdf.js document proxy
	let pdf: any;
	// eslint-disable-next-line @typescript-eslint/no-explicit-any -- the pdf.js module, loaded on demand
	let library: any;
	const drawn = new Set<number>();
	/** The width each drawn page had when it was drawn, to tell when the window or a turned phone has changed it. */
	const drawnWidths = new Map<number, number>();
	/** Each page's size at scale 1, once known, for its placeholder. */
	let sizes = $state<{ width: number; height: number }[]>([]);

	onMount(() => {
		let stopped = false;
		let watcher: IntersectionObserver | undefined;
		(async () => {
			try {
				const pdfjs = await import('pdfjs-dist');
				library = pdfjs;
				pdfjs.GlobalWorkerOptions.workerSrc = workerAddress;
				// The image decoders: without them, scanned pages stored as JPEG 2000 or JBIG2 draw blank.
				// Only the parts of the file the pages on the screen need are fetched: pdf.js otherwise goes on to download all of it, over a gigabyte for the longest hearings (Dec. 23, 2026).
				pdf = await pdfjs.getDocument({ url: file, wasmUrl: pdfDecoderFolder(pdfjs.version, import.meta.env.DEV), disableAutoFetch: true, disableStream: true, rangeChunkSize: 262_144 }).promise;
				if (stopped) return;
				pageCount = pdf.numPages;
				onpages?.(pageCount);
				const first = await pdf.getPage(1);
				const viewport = first.getViewport({ scale: 1 });
				sizes = Array.from({ length: pageCount }, () => ({ width: viewport.width, height: viewport.height }));
				await Promise.resolve();
				watcher = new IntersectionObserver(
					(entries) => {
						for (const entry of entries) {
							if (!entry.isIntersecting) continue;
							const number = Number((entry.target as HTMLElement).dataset.page);
							void draw(number, entry.target as HTMLElement);
						}
					},
					{ root: frame, rootMargin: '600px 0px' }
				);
				for (const element of frame?.querySelectorAll<HTMLElement>('.pdf-page') ?? []) watcher.observe(element);
				const hash = /^#page=(\d{1,5})$/.exec(location.hash)?.[1];
				const opening = Number(hash ?? startPage ?? 0);
				if (opening > 1) frame?.querySelector(`#pdf-page-${opening}`)?.scrollIntoView({ block: 'start' });
			} catch {
				failed = true;
			}
		})();
		return () => {
			stopped = true;
			closed = true;
			watcher?.disconnect();
			void pdf?.destroy?.();
		};
	});

	/** The scale that fits a page to the width it is shown at, so its words lie over the drawn ones. */
	function fitScale(pageWidth: number, holder: HTMLElement): number {
		return Math.max(0.25, (holder.clientWidth || width || 800) / pageWidth);
	}

	/**
	 * Pages are drawn one at a time, the page nearest the top of the pages
	 * first, and the words over them only once no page waits to be drawn.
	 * Drawn all at once, each page's words (a scan's hidden text, thousands of
	 * pieces each measured in turn) held up the pictures of the others: the
	 * first page of a 16-page Congressional Record stayed blank for over a
	 * second after its file had come (Dec. 15, 2026).
	 */
	const waiting = new Map<number, HTMLElement>();
	const wordsToDo: { number: number; page: any; viewport: any; scale: number; holder: HTMLElement }[] = []; // eslint-disable-line @typescript-eslint/no-explicit-any -- pdf.js page and viewport
	let working = false;
	/** Set when the viewer leaves the page: no page is drawn after. */
	let closed = false;

	function draw(number: number, holder: HTMLElement): void {
		if (drawn.has(number) || !pdf) return;
		drawn.add(number);
		drawnWidths.set(number, holder.clientWidth);
		waiting.set(number, holder);
		void work();
	}

	/** The waiting page nearest the top of what the frame shows. */
	function nextPage(): number {
		const top = frame?.getBoundingClientRect().top ?? 0;
		let best = 0;
		let bestDistance = Infinity;
		for (const [number, holder] of waiting) {
			const distance = Math.abs(holder.getBoundingClientRect().top - top);
			if (distance < bestDistance) [best, bestDistance] = [number, distance];
		}
		return best;
	}

	/** Lets the browser answer the reader between pages' words. */
	function quietMoment(): Promise<void> {
		return new Promise((resolve) => ('requestIdleCallback' in window ? requestIdleCallback(() => resolve(), { timeout: 300 }) : setTimeout(resolve, 0)));
	}

	async function work(): Promise<void> {
		if (working) return;
		working = true;
		try {
			while (pdf && !closed && (waiting.size > 0 || wordsToDo.length > 0)) {
				if (waiting.size > 0) {
					const number = nextPage();
					const holder = waiting.get(number) as HTMLElement;
					waiting.delete(number);
					await paint(number, holder);
				} else {
					wordsToDo.sort((a, b) => a.number - b.number);
					await quietMoment();
					// A page waiting to be drawn goes first.
					if (waiting.size > 0 || closed) continue;
					await words(wordsToDo.shift() as (typeof wordsToDo)[number]);
				}
			}
		} finally {
			working = false;
		}
	}

	/** The page's picture, then its words in their turn. */
	async function paint(number: number, holder: HTMLElement): Promise<void> {
		try {
			const page = await pdf.getPage(number);
			const base = page.getViewport({ scale: 1 });
			// Every sheet starts with the first page's shape; a map or a table laid sideways takes its own, rather than being stretched to it.
			const size = sizes[number - 1];
			if (size && (size.width !== base.width || size.height !== base.height)) {
				sizes[number - 1] = { width: base.width, height: base.height };
				await tick();
			}
			const scale = fitScale(base.width, holder);
			const viewport = page.getViewport({ scale });
			const ratio = window.devicePixelRatio || 1;
			const canvas = holder.querySelector('canvas') as HTMLCanvasElement;
			canvas.width = Math.floor(viewport.width * ratio);
			canvas.height = Math.floor(viewport.height * ratio);
			await page.render({ canvas, viewport, transform: ratio === 1 ? undefined : [ratio, 0, 0, ratio, 0, 0] }).promise;
			holder.classList.add('painted');
			// Its width changed while it was drawn: it is drawn again at the new one (redrawChanged).
			if (drawnWidths.get(number) === holder.clientWidth) wordsToDo.push({ number, page, viewport, scale, holder });
		} catch (problem) {
			// The page stays a blank sheet, to be drawn again when it next comes near the screen.
			drawn.delete(number);
			settle(number);
			if (navigator.onLine) sendProblem(problem, { code: 'document.pdf-page', path: location.pathname, place: 'PdfViewer' });
		}
	}

	/** The layer of the page's words over its picture, so a reader can select, find and cite a passage. */
	async function words({ number, page, viewport, scale, holder }: (typeof wordsToDo)[number]): Promise<void> {
		try {
			const layer = holder.querySelector('.textLayer') as HTMLDivElement;
			layer.replaceChildren();
			layer.style.setProperty('--scale-factor', String(scale));
			layer.style.setProperty('--total-scale-factor', String(scale));
			const textLayer = new library.TextLayer({ textContentSource: page.streamTextContent(), container: layer, viewport });
			await textLayer.render();
			holder.classList.add('drawn');
			settle(number);
			onwords?.(number);
		} catch (problem) {
			// The picture stays; the words are tried again with it when the page next comes near the screen.
			holder.querySelector('.textLayer')?.replaceChildren();
			drawn.delete(number);
			settle(number);
			if (navigator.onLine) sendProblem(problem, { code: 'document.pdf-page', path: location.pathname, place: 'PdfViewer' });
		}
	}

	// ---- A changed width

	/** The page's holder on screen. */
	const holderOf = (number: number) => frame?.querySelector<HTMLElement>(`#pdf-page-${number}`) ?? undefined;

	/**
	 * Pages whose width changed since they were drawn are drawn again: a
	 * turned phone or a narrowed window left the words at their old size, so
	 * a selection or a match no longer lay on the printed words.
	 */
	function redrawChanged(): void {
		const shown = frame?.getBoundingClientRect();
		if (!shown) return;
		for (const number of [...drawn]) {
			const holder = holderOf(number);
			if (!holder || holder.clientWidth === 0 || holder.clientWidth === drawnWidths.get(number)) continue;
			drawn.delete(number);
			const queued = wordsToDo.findIndex((entry) => entry.number === number);
			if (queued >= 0) wordsToDo.splice(queued, 1);
			holder.querySelector('.textLayer')?.replaceChildren();
			holder.classList.remove('drawn');
			const box = holder.getBoundingClientRect();
			// A page away from the screen is drawn when it next comes near.
			if (box.bottom > shown.top - 600 && box.top < shown.bottom + 600) draw(number, holder);
		}
	}

	$effect(() => {
		if (!width) return;
		// Once the reader has stopped dragging the window's edge.
		const later = setTimeout(redrawChanged, 200);
		return () => clearTimeout(later);
	});

	// ---- Finding words (DocumentText.svelte, "Find in this document")

	const wordsRead = new Map<number, JoinedWords>();
	/** Those waiting for a page's words to be laid over it. */
	const waitingForWords = new Map<number, (() => void)[]>();

	function settle(number: number): void {
		for (const done of waitingForWords.get(number) ?? []) done();
		waitingForWords.delete(number);
	}

	/** How many times a page's words, read from the file whether or not the page is drawn, hold the term. */
	export async function countOnPage(number: number, term: string): Promise<number> {
		let words = wordsRead.get(number);
		if (!words) {
			if (!pdf || closed) return 0;
			const page = await pdf.getPage(number);
			const content = await page.getTextContent();
			// The same pieces, in the same order, as the layer over a drawn page has (pdf.js's TextLayer).
			const pieces: WordPiece[] = content.items.flatMap((item: { str?: string; hasEOL?: boolean }) => (item.str === undefined ? [] : [{ text: item.str, endsLine: Boolean(item.hasEOL) }]));
			words = joinedWords(pieces);
			wordsRead.set(number, words);
		}
		return matchesIn(words, term).length;
	}

	/** The matches in one drawn page's layer of words, as ranges to mark. */
	function rangesOn(holder: HTMLElement, term: string): Range[] {
		const layer = holder.querySelector('.textLayer');
		if (!layer) return [];
		const nodes: Text[] = [];
		const pieces: WordPiece[] = [];
		const walker = document.createTreeWalker(layer, NodeFilter.SHOW_TEXT | NodeFilter.SHOW_ELEMENT);
		for (let node = walker.nextNode(); node; node = walker.nextNode()) {
			if (node instanceof Text) {
				nodes.push(node);
				pieces.push({ text: node.data, endsLine: false });
			} else if (node.nodeName === 'BR' && pieces.length > 0) pieces[pieces.length - 1].endsLine = true;
		}
		return matchesIn(joinedWords(pieces), term).map(({ first, last }) => {
			const range = document.createRange();
			range.setStart(nodes[first.piece], first.offset);
			range.setEnd(nodes[last.piece], last.offset + 1);
			return range;
		});
	}

	/** The matches on every page drawn so far. */
	export function drawnMatches(term: string): Range[] {
		return [...(frame?.querySelectorAll<HTMLElement>('.pdf-page.drawn') ?? [])].flatMap((holder) => rangesOn(holder, term));
	}

	/** Shows one match, by its page and its place on it, drawing the page first when it is not drawn. */
	export async function showMatch(number: number, term: string, place: number): Promise<Range | undefined> {
		const holder = holderOf(number);
		if (!holder || !frame) return undefined;
		if (!holder.classList.contains('drawn')) {
			frame.scrollTop += holder.getBoundingClientRect().top - frame.getBoundingClientRect().top;
			const laid = new Promise<void>((resolve) => waitingForWords.set(number, [...(waitingForWords.get(number) ?? []), resolve]));
			draw(number, holder);
			await laid;
		}
		return rangesOn(holder, term)[place];
	}
</script>

<svelte:head>
	<!--
		The worker comes with the page's other files rather than after them. It
		was asked for only once the page had started and pdf.js had come, and the
		file only once it had, one after another (Dec. 15, 2026).
	-->
	<link rel="modulepreload" href={workerAddress} />
</svelte:head>

<div class="pdf-viewer" bind:clientWidth={width}>
	<p class="pdf-bar">
		<FileText size={16} strokeWidth={2} aria-hidden="true" />
		<span class="pdf-title">{title}</span>
		<span class="pdf-name">{name}</span>
	</p>
	<!-- A scrolling region the keyboard can reach and scroll. -->
	<!-- svelte-ignore a11y_no_noninteractive_tabindex -->
	<div class="pdf-pages" bind:this={frame} tabindex="0" role="region" aria-label="Pages of {title}">
		{#if failed}
			<p class="pdf-failed">This PDF could not be shown here. <a href={file} target="_blank" rel="noopener">Open the file</a>.</p>
		{:else if sizes.length === 0}
			<p class="pdf-loading" aria-live="polite">Loading the PDF…</p>
		{:else}
			{#each sizes as size, index (index)}
				<section class="pdf-page" id="pdf-page-{index + 1}" data-page={index + 1} aria-label="Page {index + 1}" style:aspect-ratio="{size.width} / {size.height}">
					<canvas aria-hidden="true"></canvas>
					<div class="textLayer"></div>
					<span class="pdf-page-waiting" aria-hidden="true">Loading page {index + 1}…</span>
				</section>
			{/each}
		{/if}
	</div>
	<p class="print-only pdf-print-note">The PDF is not printed with this page. It is at {new URL(file, shownPage.url.href).href}.</p>
</div>

<style>
	.pdf-viewer {
		background: color-mix(in srgb, var(--color-ink) 62%, var(--color-paper));
	}

	.pdf-bar {
		display: flex;
		flex-wrap: wrap;
		align-items: center;
		gap: var(--space-1) var(--space-2);
		margin: 0;
		padding: var(--space-1) var(--space-3);
		background: var(--color-surface);
		border-bottom: 1px solid var(--color-line);
		font-size: var(--font-size-small);
	}

	.pdf-title {
		font-weight: var(--font-weight-semibold);
		overflow-wrap: anywhere;
	}

	.pdf-name {
		color: var(--color-ink-muted);
		overflow-wrap: anywhere;
	}

	.pdf-pages {
		display: grid;
		gap: var(--space-3);
		justify-items: center;
		max-height: 80vh;
		overflow: auto;
		padding: var(--space-3);
	}

	.pdf-page {
		position: relative;
		width: min(100%, 36rem);
		background: var(--color-paper);
		scroll-margin-top: var(--space-3);
		box-shadow: 0 1px 4px color-mix(in srgb, var(--color-ink) 40%, transparent);
	}

	.pdf-page canvas {
		display: block;
		width: 100%;
		height: 100%;
	}

	/* A sheet not drawn yet says so, rather than standing blank and white. */
	.pdf-page-waiting {
		position: absolute;
		inset: 0;
		display: grid;
		place-items: center;
		color: var(--color-ink-muted);
		font-size: var(--font-size-small);
	}

	.pdf-page:global(.painted) .pdf-page-waiting {
		display: none;
	}

	.pdf-loading,
	.pdf-failed {
		margin: 0;
		padding: var(--space-4);
		color: var(--color-paper);
	}

	.pdf-failed a {
		color: inherit;
	}

	/* The words over each page, from pdf.js's own viewer styles (pdfjs-dist/web/pdf_viewer.css, Apache 2.0), cut to what selection needs. */
	.pdf-page :global(.textLayer) {
		position: absolute;
		inset: 0;
		overflow: clip;
		line-height: 1;
		text-align: initial;
		transform-origin: 0 0;
		z-index: 0;
		--min-font-size: 1;
		--text-scale-factor: calc(var(--total-scale-factor) * var(--min-font-size));
		--min-font-size-inv: calc(1 / var(--min-font-size));
	}

	.pdf-page :global(.textLayer :is(span, br)) {
		color: transparent;
		position: absolute;
		white-space: pre;
		cursor: text;
		transform-origin: 0% 0%;
	}

	.pdf-page :global(.textLayer > :not(.markedContent)),
	.pdf-page :global(.textLayer .markedContent span:not(.markedContent)) {
		z-index: 1;
		--font-height: 0;
		font-size: calc(var(--text-scale-factor) * var(--font-height));
		--scale-x: 1;
		--rotate: 0deg;
		transform: rotate(var(--rotate)) scaleX(var(--scale-x)) scale(var(--min-font-size-inv));
	}

	.pdf-page :global(.textLayer .markedContent) {
		display: contents;
	}

	.pdf-page :global(.textLayer ::selection) {
		background: color-mix(in srgb, var(--color-selection) 70%, transparent);
		color: transparent;
	}

	.pdf-page :global(.textLayer .endOfContent) {
		display: block;
		position: absolute;
		inset: 100% 0 0;
		z-index: 0;
		cursor: default;
		user-select: none;
	}

	@media print {
		.pdf-pages {
			max-height: none;
			overflow: visible;
		}

		/* Pages are drawn as they near the screen, so a long PDF would print as blank sheets. One drawn in full prints; any other gives its address. */
		.pdf-pages:has(.pdf-page:not(:global(.drawn))) {
			display: none;
		}

		.pdf-viewer:not(:has(.pdf-page:not(:global(.drawn)))) .pdf-print-note {
			display: none;
		}

		.pdf-print-note {
			margin: 0;
			padding: var(--space-2) var(--space-3);
			background: var(--color-paper);
			overflow-wrap: anywhere;
		}
	}
</style>

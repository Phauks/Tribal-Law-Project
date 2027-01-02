/**
 * Keeps a document's text and its scan in step, side by side in the text
 * card's Both view (DocumentText.svelte). Trevor, Dec. 18, 2026: "we should
 * have a way where text will be highlighted on the document, or each side
 * will match as they scroll"; he chose both (mockups in the project files,
 * design/text-and-scan-in-step/).
 *
 * The text scrolls in its own pane. The paragraph at the reading line, a
 * little below the pane's top, is marked, and the scan moves so that the
 * same words sit at the same height, marked on the scan too. Turning the
 * mouse wheel over the scan scrolls the text, so both move as one; at
 * either end of the text the wheel scrolls the page on.
 *
 * A paragraph's page is the last page rule or page mark before it
 * (src/lib/reading-text.ts, src/lib/opinion-text.ts); the scan's page for it
 * counts on from the page the document starts on in the scan. Its lines on the scan are the lines of
 * the scan's word layer (PdfViewer.svelte) whose letters and digits all
 * appear in the paragraph, in one run. A scan without words, or a page whose
 * words are not drawn yet, is followed by how far down its page the reading
 * line is.
 */

/** What a paragraph can be, in the text. */
const blockSelector = 'p, h3, h4, h5, h6, li, pre, tr';
const markerSelector = '.page-rule, .page-mark';
/** A scan line this short, as "of the", could be found in almost any paragraph. */
const shortestLine = 8;

export interface StepOptions {
	/** The text's scrolling pane. */
	pane: HTMLElement;
	/** What holds the scan's viewer. */
	scan: HTMLElement;
	/** The scan's page the document starts on, from 1. */
	startPage?: number;
}

export interface Step {
	/** Lines the two up again, after the scan has drawn a page's words or the text has changed. */
	update: () => void;
	/** Stops following and takes the marks away. */
	stop: () => void;
}

/** A line's or a paragraph's letters and digits, lowercase, to compare a scan's words with the text's. */
export function wordKey(text: string): string {
	return text.toLocaleLowerCase('en-US').replace(/[^\p{L}\p{N}]+/gu, '');
}

/** A marker's page label: a page rule's data-page, a mark's id, or a mark's own words. */
function markerLabel(marker: HTMLElement): string {
	return marker.dataset.page ?? (marker.id ? marker.id.replace(/^page-/, '') : (marker.textContent ?? '').trim());
}

/**
 * The scan's page for each marker. Numbered pages count from the first
 * marker's page, so a missing or repeated mark does not shift those after it;
 * other labels, as "A-4", by their order.
 */
export function scanPages(labels: string[], startPage = 1): number[] {
	const numbered = labels.length > 0 && labels.every((label) => /^\d{1,6}$/.test(label));
	if (numbered) {
		const before = Number(labels[0]) - 1;
		return labels.map((label) => startPage + Number(label) - before);
	}
	return labels.map((_, index) => startPage + index + 1);
}

/**
 * Where a long piece of a scan's words is in the text, from a point on: the
 * whole piece, or, for a piece the scan misread, most of its parts of eight
 * letters in order, each soon after the last. Its start and end, or nothing.
 */
export function locate(whole: string, key: string, from: number, skip: number): [number, number] | undefined {
	const at = whole.indexOf(key, from);
	if (at >= 0) return [at, at + key.length];
	if (key.length < 2 * shortestLine) return undefined;
	const parts = key.match(new RegExp(`.{1,${shortestLine}}`, 'gu')) ?? [];
	let start = -1;
	let end = from;
	let found = 0;
	for (const part of parts) {
		if (part.length < shortestLine) continue;
		const place = whole.indexOf(part, end);
		if (place < 0 || place - end > (found === 0 ? skip : 2 * shortestLine)) continue;
		if (start < 0) start = place;
		end = place + part.length;
		found++;
	}
	const full = parts.filter((part) => part.length === shortestLine).length;
	return start >= 0 && found / full >= 0.6 ? [start, end] : undefined;
}

/**
 * The longest run of a page's lines found in the paragraph, in the
 * paragraph's order, by the letters and digits they hold. A scan's word
 * layer can break a justified line into pieces: a piece too short to tell by
 * itself (shortestLine) is taken where it comes next in the paragraph, inside
 * the run or just before it. A long piece the scan misread, as "Treasurerof
 * Oklahomaa", is taken when most of its parts are where they come next; up
 * to two pieces the text does not have can fall between two it has, and are
 * marked with them.
 */
export function matchingRun(paragraph: string, lines: string[]): number[] {
	const whole = wordKey(paragraph);
	const keys = lines.map(wordKey);
	/** How far past the run's last piece a long piece may be, for words between misread on the scan. */
	const skipLong = 40;
	/** How far a short piece may be, for a footnote number between. */
	const skipShort = 3;
	let best: { taken: number[]; length: number; start: number } = { taken: [], length: 0, start: 0 };
	let run: typeof best | undefined;
	let cursor = 0;
	let missed = 0;
	const finish = () => {
		if (run && run.length > best.length) best = run;
		run = undefined;
	};
	for (const [index, key] of keys.entries()) {
		if (key.length === 0) continue;
		const long = key.length >= shortestLine;
		if (run) {
			const found = long ? locate(whole, key, cursor, skipLong) : undefined;
			const at = long ? (found?.[0] ?? -1) : whole.indexOf(key, Math.max(0, cursor - skipShort));
			if (at >= 0 && at - cursor <= (long ? skipLong : skipShort)) {
				run.taken.push(index);
				if (long) run.length += key.length;
				cursor = found ? found[1] : at + key.length;
				missed = 0;
				continue;
			}
			if (!long && ++missed <= 2) continue;
			if (long && !whole.includes(key) && ++missed <= 2) {
				// Misread, it likely stands for as much of the text as it is long.
				cursor = Math.min(whole.length, cursor + Math.max(0, key.length - skipShort));
				continue;
			}
			finish();
		}
		if (long) {
			const at = whole.indexOf(key);
			if (at >= 0) {
				run = { taken: [index], length: key.length, start: at };
				cursor = at + key.length;
				missed = 0;
			}
		}
	}
	finish();
	if (best.taken.length === 0) return [];
	// Short pieces just before the run, as the first word of its first line.
	const before: number[] = [];
	let start = best.start;
	for (let index = best.taken[0] - 1; index >= 0 && before.length < 3; index--) {
		const key = keys[index];
		if (key.length === 0) continue;
		const at = whole.lastIndexOf(key, start - key.length);
		if (key.length >= shortestLine || at < 0 || start - (at + key.length) > skipShort) break;
		before.unshift(index);
		start = at;
	}
	// The pieces between, as words the scan misread, are the paragraph's too.
	const between: number[] = [];
	for (let index = best.taken[0]; index <= best.taken[best.taken.length - 1]; index++) if (keys[index].length > 0) between.push(index);
	return [...before, ...between];
}

/** The first element in the list whose bottom is at or below the line: the list is in reading order. */
function firstReaching<T extends Element>(list: ArrayLike<T>, line: number): T | undefined {
	let low = 0;
	let high = list.length - 1;
	let found: T | undefined;
	while (low <= high) {
		const middle = (low + high) >> 1;
		if (list[middle].getBoundingClientRect().bottom >= line) {
			found = list[middle];
			high = middle - 1;
		} else low = middle + 1;
	}
	return found;
}

export function keepInStep({ pane, scan, startPage = 1 }: StepOptions): Step {
	let markedBlock: HTMLElement | undefined;
	let markedKey = '';
	let marks: HTMLElement[] = [];
	let frameRequest = 0;

	const frame = () => scan.querySelector<HTMLElement>('.pdf-pages') ?? undefined;
	const scanPage = (number: number) => scan.querySelector<HTMLElement>(`.pdf-page[data-page="${number}"]`) ?? undefined;

	function unmark() {
		markedBlock?.classList.remove('in-step');
		markedBlock = undefined;
		markedKey = '';
		for (const mark of marks) mark.remove();
		marks = [];
	}

	/** The markers in the text and the scan's page for each. */
	function markers(): { elements: HTMLElement[]; pages: number[] } {
		const elements = [...pane.querySelectorAll<HTMLElement>(markerSelector)];
		return { elements, pages: scanPages(elements.map(markerLabel), startPage) };
	}

	/** The index of the last marker before the element, or -1. */
	function markerBefore(element: Element, elements: HTMLElement[]): number {
		let low = 0;
		let high = elements.length - 1;
		let found = -1;
		while (low <= high) {
			const middle = (low + high) >> 1;
			const marker = elements[middle];
			// A mark inside the paragraph comes after its start.
			const before = !element.contains(marker) && Boolean(marker.compareDocumentPosition(element) & Node.DOCUMENT_POSITION_FOLLOWING);
			if (before) {
				found = middle;
				low = middle + 1;
			} else high = middle - 1;
		}
		return found;
	}

	function lineUp() {
		frameRequest = 0;
		const pages = frame();
		if (!pages || pane.offsetParent === null || scan.offsetParent === null) return;
		const count = pages.querySelectorAll('.pdf-page').length;
		if (count === 0) return;
		const paneBox = pane.getBoundingClientRect();
		const line = paneBox.top + Math.min(150, paneBox.height * 0.25);
		const block = firstReaching(pane.querySelectorAll<HTMLElement>(blockSelector), line);
		if (!block) return;
		const { elements, pages: markerPages } = markers();
		const at = markerBefore(block, elements);
		const page = Math.min(count, Math.max(1, at < 0 ? startPage : markerPages[at]));
		const blockBox = block.getBoundingClientRect();

		// The paragraph's lines on its page, or on the next where it runs on.
		const found: HTMLElement[] = [];
		for (const number of [page, page + 1]) {
			const holder = scanPage(number);
			const lines = [...(holder?.querySelectorAll<HTMLElement>('.textLayer span') ?? [])].filter((span) => span.childElementCount === 0);
			const run = matchingRun(block.textContent ?? '', lines.map((span) => span.textContent ?? ''));
			found.push(...run.map((index) => lines[index]));
			if (found.length > 0 && number === page && block.querySelector('.page-mark') === null) break;
		}

		const key = `${page}:${found.length}`;
		if (block !== markedBlock || key !== markedKey) {
			unmark();
			markedBlock = block;
			markedKey = key;
			block.classList.add('in-step');
			for (const span of found) {
				const holder = span.closest<HTMLElement>('.pdf-page');
				if (!holder) continue;
				const box = span.getBoundingClientRect();
				const place = holder.getBoundingClientRect();
				const mark = document.createElement('span');
				mark.className = 'scan-in-step';
				mark.setAttribute('aria-hidden', 'true');
				mark.style.left = `${((box.left - place.left - 3) / place.width) * 100}%`;
				mark.style.top = `${((box.top - place.top - 2) / place.height) * 100}%`;
				mark.style.width = `${((box.width + 6) / place.width) * 100}%`;
				mark.style.height = `${((box.height + 4) / place.height) * 100}%`;
				holder.append(mark);
				marks.push(mark);
			}
		}

		// How far through the paragraph the reading line is, on the scan.
		const through = Math.min(1, Math.max(0, (line - blockBox.top) / Math.max(1, blockBox.height)));
		let target: number;
		if (found.length > 0) {
			const top = Math.min(...found.map((span) => span.getBoundingClientRect().top));
			const bottom = Math.max(...found.map((span) => span.getBoundingClientRect().bottom));
			target = top + through * (bottom - top);
		} else {
			// No words to go by: as far down the scan's page as the reading line is down the text's.
			const holder = scanPage(page);
			if (!holder) return;
			const start = at < 0 ? pane.firstElementChild : elements[at];
			const end = elements[at + 1];
			const from = start ? start.getBoundingClientRect().top : paneBox.top;
			const to = (end ?? pane.lastElementChild)?.getBoundingClientRect()[end ? 'top' : 'bottom'] ?? from;
			const share = Math.min(1, Math.max(0, (line - from) / Math.max(1, to - from)));
			const place = holder.getBoundingClientRect();
			target = place.top + share * place.height;
		}
		pages.scrollTop += target - line;
	}

	function update() {
		markedKey = '';
		if (!frameRequest) frameRequest = requestAnimationFrame(lineUp);
	}

	const scrolled = () => {
		if (!frameRequest) frameRequest = requestAnimationFrame(lineUp);
	};

	/** The wheel over the scan scrolls the text; at the text's end, the page. */
	function wheel(event: WheelEvent) {
		if (event.ctrlKey || event.deltaY === 0) return;
		const step = event.deltaMode === 1 ? event.deltaY * 16 : event.deltaMode === 2 ? event.deltaY * pane.clientHeight : event.deltaY;
		const atEnd = step > 0 ? pane.scrollTop + pane.clientHeight >= pane.scrollHeight - 1 : pane.scrollTop <= 0;
		if (atEnd) return;
		event.preventDefault();
		pane.scrollTop += step;
	}

	pane.addEventListener('scroll', scrolled, { passive: true });
	scan.addEventListener('wheel', wheel, { passive: false });
	addEventListener('resize', update);
	update();

	return {
		update,
		stop() {
			pane.removeEventListener('scroll', scrolled);
			scan.removeEventListener('wheel', wheel);
			removeEventListener('resize', update);
			if (frameRequest) cancelAnimationFrame(frameRequest);
			frameRequest = 0;
			unmark();
		}
	};
}

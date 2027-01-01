/**
 * Typed answers on paper. A text box shows only as much as fits in it, so a
 * long answer would be cut off in print. Just before printing, each filled-in
 * box gets a copy of its answer as plain text, which wraps; the box itself is
 * left off paper (FormDocument.svelte). The copies go once printing is over.
 */
import { readableDate } from './readable-date.ts';

type AnswerBox = HTMLInputElement | HTMLTextAreaElement;

/** An answer as it reads on paper: a date in words, anything else as typed. */
export function printedAnswer(type: string, value: string): string {
	return type === 'date' && value !== '' ? readableDate(value) : value.trimEnd();
}

export function printedAnswers(form: HTMLElement): () => void {
	const copies: HTMLElement[] = [];
	const remove = () => {
		for (const copy of copies.splice(0)) copy.remove();
	};
	const write = () => {
		remove();
		for (const box of form.querySelectorAll<AnswerBox>('.form-blank, .form-area')) {
			const copy = document.createElement('span');
			const answer = printedAnswer(box.type, box.value);
			const long = box instanceof HTMLTextAreaElement;
			if (answer === '') copy.className = long ? 'form-area-line' : 'form-line';
			else copy.className = `form-answer${long ? ' form-answer-long' : ''}${box.classList.contains('form-signature') ? ' form-signature' : ''}`;
			copy.classList.add('form-printed');
			copy.textContent = answer;
			box.after(copy);
			copies.push(copy);
		}
	};
	window.addEventListener('beforeprint', write);
	window.addEventListener('afterprint', remove);
	return () => {
		window.removeEventListener('beforeprint', write);
		window.removeEventListener('afterprint', remove);
		remove();
	};
}

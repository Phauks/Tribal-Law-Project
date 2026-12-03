/**
 * How the site's menus and pop-up panels close when the reader moves on
 * (site/DESIGN.md, "Download"): a click outside the menu closes it, and so
 * does keyboard focus leaving it. Each menu used to write this itself, in four
 * slightly different ways; these attachments are the one way.
 *
 * Use it on the element that holds both the button and the panel:
 *   <div {@attach closeWhenLeft(() => open, () => (open = false))}>
 */
import type { Attachment } from 'svelte/attachments';

function outside(container: Element, target: EventTarget | null): boolean {
	return target instanceof Node && !container.contains(target);
}

/** Calls close when, while isOpen, a click lands outside the element or focus moves to something outside it. */
export function closeWhenLeft(isOpen: () => boolean, close: () => void): Attachment<HTMLElement> {
	return (container) => {
		const onClick = (event: MouseEvent) => {
			if (isOpen() && outside(container, event.target)) close();
		};
		const onFocusOut = (event: FocusEvent) => {
			if (isOpen() && outside(container, event.relatedTarget)) close();
		};
		document.addEventListener('click', onClick);
		container.addEventListener('focusout', onFocusOut);
		return () => {
			document.removeEventListener('click', onClick);
			container.removeEventListener('focusout', onFocusOut);
		};
	};
}

/**
 * For a menu built on <details>, which opens without scripts too: a click
 * outside closes it, and Escape inside closes it and puts focus back on its
 * <summary> (without reaching a dialog or panel the menu sits in).
 */
export const closeDetailsWhenLeft: Attachment<HTMLDetailsElement> = (details) => {
	const onClick = (event: MouseEvent) => {
		if (details.open && outside(details, event.target)) details.open = false;
	};
	const onKeydown = (event: KeyboardEvent) => {
		if (event.key !== 'Escape' || !details.open) return;
		event.stopPropagation();
		details.open = false;
		details.querySelector('summary')?.focus();
	};
	document.addEventListener('click', onClick);
	details.addEventListener('keydown', onKeydown);
	return () => {
		document.removeEventListener('click', onClick);
		details.removeEventListener('keydown', onKeydown);
	};
};

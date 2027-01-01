/**
 * Whether an address asks its page something, as a list's filters and search do (/laws/treaties?q=Fort+Laramie).
 * SvelteKit adds words of its own to a page's data request (x-sveltekit-invalidated); they ask the page nothing.
 * Used by the service worker, which must not answer one question with the saved answer to another.
 */
export function asksSomething(search: string): boolean {
	return [...new URLSearchParams(search).keys()].some((name) => !name.startsWith('x-sveltekit-'));
}

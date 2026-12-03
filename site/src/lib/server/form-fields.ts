/**
 * Reading a sent form's fields. Kept apart from workspace.ts, which reads the
 * Worker's environment, so code that runs outside a Worker (tests, build
 * scripts) can use it too.
 */

/** A trimmed, NFC-normalized form field, cut to at most maximum characters, or null when empty. */
export function formText(form: FormData, name: string, maximum = 8000): string | null {
	const value = form.get(name);
	if (typeof value !== 'string') return null;
	const trimmed = value.normalize('NFC').trim().slice(0, maximum);
	return trimmed === '' ? null : trimmed;
}

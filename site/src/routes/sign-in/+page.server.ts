import { deviceLabel } from '#lib/device-label.ts';
import { fail, redirect, type Cookies } from '@sveltejs/kit';
import {
	adoptWaitingPassword,
	cleanEmail,
	codeLifetimeMinutes,
	issueCode,
	looksLikeEmail,
	newAccountCookie,
	tryPassword,
	usablePasswordKey,
	useCode,
	verifiedAccount,
	waitingPassword,
	waitingPasswordFor,
	type WaitingPassword
} from '#lib/server/accounts.ts';
import { workerEnvironment } from '#lib/server/environment.ts';
import { newPasswordProblem } from '#lib/server/password-checks.ts';
import { availableProviders } from '#lib/server/outside-sign-in.ts';
import { emailDelivery } from '#lib/server/sign-in-email.ts';
import { finishSignIn, passwordPageFor, safeReturnPath } from '#lib/server/sign-in.ts';
import { checkTurnstile, turnstileActions, turnstileProblem, turnstileSiteKey, type TurnstileAction } from '#lib/server/turnstile.ts';
import { refusalCookie } from './refused/reasons.ts';
import type { Actions, PageServerLoad } from './$types';

export const prerender = false;

export const load: PageServerLoad = async ({ url, locals }) => {
	const environment = workerEnvironment();
	const returnTo = safeReturnPath(url.searchParams.get('returnTo'));
	return {
		returnTo,
		// Whether this copy of the site can send codes (src/lib/server/sign-in-email.ts).
		codesAvailable: emailDelivery(environment, url).kind !== 'none',
		// "/sign-in?create" opens Create an account.
		create: url.searchParams.has('create'),
		signedInAs: locals.account?.email ?? null,
		databaseReady: Boolean(environment.database),
		// The "are you a person?" check (src/lib/server/turnstile.ts), when it is on.
		turnstileSiteKey: turnstileSiteKey(environment),
		// Google and Microsoft, when switched on (src/lib/server/outside-sign-in.ts).
		providers: availableProviders(environment)
	};
};

/**
 * The "are you a person?" check on every step that sends email or tries a
 * password (src/lib/server/turnstile.ts). Typing the code from the email is
 * not checked: only someone who got the email can do it, and it is limited
 * to five tries per code.
 */
async function personChecked(request: Request, form: FormData, expected: TurnstileAction | readonly TurnstileAction[]): Promise<boolean> {
	const result = await checkTurnstile(workerEnvironment(), form, expected, request.headers.get('cf-connecting-ip'));
	if (result.outcome === 'refused') console.warn(`Turnstile refused a sign-in form: ${result.reason}`);
	return result.outcome !== 'refused';
}

/**
 * Each address may try five times a minute for each step, and each network
 * address thirty times (wrangler.jsonc, signInLimit and signInNetworkLimit),
 * so codes and passwords cannot be guessed by trying many quickly. Wrong
 * codes are also counted per code (src/lib/server/accounts.ts,
 * maximumWrongAttempts).
 */
async function withinLimit(request: Request, email: string, step: string): Promise<boolean> {
	const { signInLimit, signInNetworkLimit } = workerEnvironment();
	const network = request.headers.get('cf-connecting-ip') ?? 'unknown';
	const [byAddress, byNetwork] = await Promise.all([
		signInLimit?.limit({ key: `${step}:${email.toLocaleLowerCase('en-US')}` }) ?? { success: true },
		signInNetworkLimit?.limit({ key: `${step}:${network}` }) ?? { success: true }
	]);
	return byAddress.success && byNetwork.success;
}

const tooMany = 'Too many tries in a minute. Wait a minute and try again.';

function formText(form: FormData, name: string): string {
	const value = form.get(name);
	return typeof value === 'string' ? value : '';
}

/**
 * Sends a code and a link to an address, for signing in or, with a new
 * password, for Create an account. Problems come back to the step the form
 * was on.
 */
async function sendCode(
	{ request, url, cookies }: { request: Request; url: URL; cookies: Cookies },
	from: { step: 'email' | 'create'; email: string; returnTo: string; keep: boolean },
	newPassword?: string | WaitingPassword
) {
	const { step, email, returnTo, keep } = from;
	const environment = workerEnvironment();
	const delivery = emailDelivery(environment, url);
	if (delivery.kind === 'none' || !environment.database) {
		return fail(503, {
			step, email, returnTo, keep,
			problem:
				step === 'create'
					? 'This site cannot send email yet, so new accounts cannot be made. Ask the lead author for a sign-in link.'
					: 'This site cannot send sign-in codes yet. Sign in with your password, or ask the lead author for a sign-in link.'
		});
	}
	if (!(await withinLimit(request, email, 'send'))) return fail(429, { step, email, returnTo, keep, problem: tooMany });

	let waiting: WaitingPassword | undefined;
	if (typeof newPassword === 'string') waiting = await waitingPassword(newPassword, usablePasswordKey(environment.PASSWORD_KEY));
	else waiting = newPassword;
	const issued = await issueCode(environment.database, email, 'email', null, waiting);
	// The chosen password goes to the account only in this browser (newAccountCookie).
	if (waiting) {
		cookies.set(newAccountCookie, issued.identifier, { path: '/', httpOnly: true, secure: true, sameSite: 'lax', maxAge: codeLifetimeMinutes.email * 60 });
	}
	const link = new URL('/sign-in/link', url.origin);
	link.searchParams.set('token', issued.linkToken);
	if (returnTo !== '/workspace') link.searchParams.set('returnTo', returnTo);

	if (delivery.kind === 'email') {
		try {
			await delivery.send(email, issued.code!, link.href, step === 'create' ? 'new-account' : 'sign-in');
		} catch (problem) {
			console.error('Could not send a sign-in email', problem);
			return fail(502, { step, email, returnTo, keep, problem: 'The email could not be sent just now. Please try again in a few minutes.' });
		}
	}
	return {
		step: 'code' as const,
		email, returnTo, keep,
		creating: step === 'create',
		minutes: codeLifetimeMinutes.email,
		// Only on a copy running on this computer, where no email is sent.
		shownCode: delivery.kind === 'on-screen' ? issued.code : undefined,
		shownLink: delivery.kind === 'on-screen' ? link.href : undefined
	};
}

export const actions: Actions = {
	/** Sends a code and a link to the address. */
	send: async ({ request, url, cookies }) => {
		const form = await request.formData();
		const email = cleanEmail(formText(form, 'email'));
		const returnTo = safeReturnPath(formText(form, 'returnTo'));
		const keep = form.get('keep') === 'yes';
		if (!looksLikeEmail(email)) {
			return fail(400, {
				step: 'email' as const,
				email, returnTo,
				field: 'email' as const,
				problem: 'Enter your email address, for example name@example.com.'
			});
		}
		// Email me a code on the sign-in form, on a paused password, on Forgot your password, or Send a new code.
		if (!(await personChecked(request, form, [turnstileActions.signIn, turnstileActions.forgotPassword]))) {
			return fail(403, { step: 'email' as const, email, returnTo, keep, problem: turnstileProblem });
		}
		return sendCode({ request, url, cookies }, { step: 'email', email, returnTo, keep });
	},

	/**
	 * "Send a new code" on the confirm step of Create an account. The new code
	 * carries the password that waited with the old one, so it still makes the
	 * account; if the old code has run out, the person chooses the password
	 * again.
	 */
	resend: async ({ request, url, cookies }) => {
		const form = await request.formData();
		const email = cleanEmail(formText(form, 'email'));
		const returnTo = safeReturnPath(formText(form, 'returnTo'));
		const keep = form.get('keep') === 'yes';
		const environment = workerEnvironment();
		if (!(await personChecked(request, form, turnstileActions.createAccount))) {
			return fail(403, { step: 'create' as const, email, returnTo, keep, problem: turnstileProblem });
		}
		const waiting = environment.database && looksLikeEmail(email) ? await waitingPasswordFor(environment.database, email, cookies.get(newAccountCookie)) : undefined;
		if (!waiting) {
			return fail(400, {
				step: 'create' as const,
				email, returnTo, keep,
				problem: 'That code has run out. Choose your password again and we will send a new code.',
				field: 'new-password' as const
			});
		}
		return sendCode({ request, url, cookies }, { step: 'create', email, returnTo, keep }, waiting);
	},

	/**
	 * Create an account (Trevor, Nov. 23, 2026): an email address and a new
	 * password. Nothing is made yet. A code goes to the address with the
	 * password, hashed, kept beside it, and the account is made with that
	 * password only when the code or the link is used, so every account still
	 * starts with a confirmed address. The answer is the same whether or not the
	 * address has an account already, so this form cannot be used to find out
	 * who has signed up; an account that already has a password keeps it
	 * (src/lib/server/accounts.ts, adoptWaitingPassword). The password counts
	 * only in this browser, because anyone can type any address here
	 * (newAccountCookie).
	 */
	create: async ({ request, url, cookies }) => {
		const form = await request.formData();
		const email = cleanEmail(formText(form, 'email'));
		const password = formText(form, 'password');
		const returnTo = safeReturnPath(formText(form, 'returnTo'));
		const keep = form.get('keep') === 'yes';
		const again = (problem: string, field: 'email' | 'new-password' | undefined, status = 400) =>
			fail(status, { step: 'create' as const, email, returnTo, keep, problem, field });
		if (!looksLikeEmail(email)) return again('Enter your email address, for example name@example.com.', 'email');
		if (password === '') return again('Choose a password.', 'new-password');
		const problem = await newPasswordProblem(password, email);
		if (problem) return again(problem, 'new-password');
		if (!(await personChecked(request, form, turnstileActions.createAccount))) return again(turnstileProblem, undefined, 403);
		return sendCode({ request, url, cookies }, { step: 'create', email, returnTo, keep }, password);
	},

	/** Checks the code typed from the email. */
	code: async ({ request, cookies }) => {
		const form = await request.formData();
		const email = cleanEmail(formText(form, 'email'));
		const code = formText(form, 'code').replace(/\s+/g, '');
		const returnTo = safeReturnPath(formText(form, 'returnTo'));
		const environment = workerEnvironment();
		const creating = form.get('creating') === 'yes';
		const again = (problem: string, status = 400) =>
			fail(status, {
				step: 'code' as const,
				email, returnTo, creating,
				keep: form.get('keep') === 'yes',
				minutes: codeLifetimeMinutes.email,
				problem,
				field: 'code' as const
			});
		if (!environment.database) return again('Sign-in is not available right now.', 503);
		if (!/^\d{6}$/.test(code)) return again('Enter the six-digit code from the email.');
		if (!(await withinLimit(request, email, 'code'))) return again(tooMany, 429);

		const result = await useCode(environment.database, email, code, cookies.get(newAccountCookie));
		if (result.outcome !== 'accepted') {
			const messages = {
				wrong: 'That code is not right. Check the newest email and try again.',
				'too-many': 'Too many wrong codes. Ask for a new code.',
				expired: 'That code has expired or was already used. Ask for a new code.'
			};
			return again(messages[result.outcome], result.outcome === 'too-many' ? 429 : 400);
		}

		const account = await verifiedAccount(environment.database, result.email);
		if (result.newPassword) await adoptWaitingPassword(environment.database, account.identifier, result.newPassword);
		cookies.delete(newAccountCookie, { path: '/', secure: true });
		const finished = await finishSignIn(environment.database, cookies, account, 'code', returnTo, environment.LEAD_AUTHOR_EMAIL, {
			device: deviceLabel(request.headers.get('user-agent')),
			keep: form.get('keep') === 'yes'
		});
		if (finished.outcome === 'refused') {
			cookies.set(refusalCookie, finished.reason, { path: '/sign-in', maxAge: 300, httpOnly: true, sameSite: 'lax' });
			redirect(303, '/sign-in/refused');
		}
		redirect(303, result.passwordLeftOut ? passwordPageFor(account, finished.destination) : finished.destination);
	},

	/**
	 * Signs in with a password the person chose earlier. Wrong passwords are
	 * counted for the address: after 10 in a row password sign-in pauses, and
	 * after 100 it stays off until a new password is chosen
	 * (src/lib/server/accounts.ts, tryPassword).
	 */
	password: async ({ request, cookies, url }) => {
		const form = await request.formData();
		const email = cleanEmail(formText(form, 'email'));
		const password = formText(form, 'password');
		const returnTo = safeReturnPath(formText(form, 'returnTo'));
		const environment = workerEnvironment();
		const again = (problem: string, field: 'email' | 'password' | undefined, status = 400, reason?: 'no-match') =>
			fail(status, { step: 'email' as const, email, returnTo, problem, field, reason });
		if (!environment.database) return again('Sign-in is not available right now.', undefined, 503);
		if (!looksLikeEmail(email)) return again('Enter your email address, for example name@example.com.', 'email');
		if (password === '') return again('Enter your password.', 'password');
		if (!(await withinLimit(request, email, 'password'))) return again(tooMany, undefined, 429);
		if (!(await personChecked(request, form, turnstileActions.signIn))) return again(turnstileProblem, undefined, 403);

		const result = await tryPassword(environment.database, email, password, usablePasswordKey(environment.PASSWORD_KEY));
		if (result.outcome === 'paused' || result.outcome === 'off') {
			return fail(429, {
				step: 'email' as const,
				email, returnTo,
				paused: {
					off: result.outcome === 'off',
					minutes: result.outcome === 'paused' ? Math.max(1, Math.ceil((Date.parse(result.until) - Date.now()) / 60_000)) : 0,
					codesAvailable: emailDelivery(environment, url).kind !== 'none'
				}
			});
		}
		// The same answer whether or not the address has an account, so this
		// form cannot be used to find out who has signed up.
		if (result.outcome !== 'accepted') {
			return again('The email address or password is not right. Check both, or sign in with a code instead.', 'password', 400, 'no-match');
		}
		const finished = await finishSignIn(environment.database, cookies, result.account, 'password', returnTo, environment.LEAD_AUTHOR_EMAIL, {
			device: deviceLabel(request.headers.get('user-agent')),
			keep: form.get('keep') === 'yes'
		});
		if (finished.outcome === 'refused') {
			cookies.set(refusalCookie, finished.reason, { path: '/sign-in', maxAge: 300, httpOnly: true, sameSite: 'lax' });
			redirect(303, '/sign-in/refused');
		}
		redirect(303, finished.destination);
	}
};

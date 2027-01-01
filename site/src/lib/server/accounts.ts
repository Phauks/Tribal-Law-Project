/**
 * Accounts, sign-in codes and sessions for the site's own sign-in
 * (site/COLLABORATION.md, "How sign-in works"; decision record 0024).
 *
 * An account proves only that someone receives mail at an address. What they
 * may do is decided separately: workspace access by the `people` table
 * (src/lib/server/people.ts), and a contributor profile by
 * `contributor_profiles`.
 */
import type { D1Database } from '@cloudflare/workers-types/index.ts';
import { newIdentifier, now } from './identifiers.ts';
import { passwordHash, passwordIterations, randomCode, randomToken, sameHash } from './sign-in-secrets.ts';
import { sha256Hex } from '#lib/hex-digest.ts';

export interface Account {
	identifier: string;
	email: string;
	hasPassword: boolean;
	/** Whether an authenticator app is set up (src/lib/server/two-step.ts). */
	hasTwoStep: boolean;
}

/** How long each kind of code or link works. */
export const codeLifetimeMinutes = { email: 15, invitation: 7 * 24 * 60, operator: 60 } as const;
export type CodeOrigin = keyof typeof codeLifetimeMinutes;

/**
 * The cookie that ties a password chosen on Create an account to the browser
 * it was chosen in. It holds the identifier of the code's row, which is
 * random and is sent nowhere else, and lasts as long as the code. Anyone can
 * type someone else's address on Create an account, so the password is given
 * to the account only when the code or link is used in this same browser.
 */
export const newAccountCookie = '__Host-new-account';

/** Wrong codes allowed before a code stops working. Six digits and five tries: 1 in 200,000. */
export const maximumWrongAttempts = 5;

/** Sessions end 12 hours after sign-in, or after 4 hours without use. */
const sessionHours = 12;
export const inactivityHours = 4;

/**
 * A "Keep me signed in" session lasts 30 days, the longest NIST SP
 * 800-63B-4, section 2.1.3, allows between sign-ins at its first level. Only
 * accounts without workspace access get one (src/lib/server/sign-in.ts).
 */
export const lastingSessionDays = 30;

/**
 * The session cookie. HTTP-only, Secure and SameSite=Lax, and named with the
 * `__Host-` prefix, which browsers accept only from this exact host, over
 * HTTPS, for the whole site (NIST SP 800-63B-4, section 5.1). See
 * src/lib/server/sign-in.ts.
 */
export const sessionCookie = '__Host-session';

/** The cookie's name before Nov. 23, 2026, removed when seen. */
export const oldSessionCookie = 'session';

const minutes = (count: number) => count * 60 * 1000;

/** Normalizes an address as typed: trimmed, NFC. Case is ignored by the database. */
export function cleanEmail(email: string): string {
	return email.normalize('NFC').trim();
}

/** A rough check that text is an email address. Delivery is the real test. */
export function looksLikeEmail(email: string): boolean {
	return email.length <= 254 && /^[^\s@]+@[^\s@]+\.[^\s@]+$/u.test(email);
}

interface AccountRow {
	identifier: string;
	email: string;
	passwordHash: string | null;
	passwordSalt: string | null;
	passwordIterations: number | null;
	passwordKeyed: number;
	hasTwoStep: number;
}

const accountColumns = `identifier, email, password_hash AS passwordHash, password_salt AS passwordSalt,
	password_iterations AS passwordIterations, password_keyed AS passwordKeyed,
	authenticator_secret IS NOT NULL AS hasTwoStep`;

function toAccount(row: AccountRow): Account {
	return { identifier: row.identifier, email: row.email, hasPassword: Boolean(row.passwordHash), hasTwoStep: Boolean(row.hasTwoStep) };
}

export async function accountByEmail(database: D1Database, email: string): Promise<Account | undefined> {
	const row = await database
		.prepare(`SELECT ${accountColumns} FROM accounts WHERE email = ?`)
		.bind(cleanEmail(email))
		.first<AccountRow>();
	return row ? toAccount(row) : undefined;
}

export async function accountByIdentifier(database: D1Database, identifier: string): Promise<Account | undefined> {
	const row = await database
		.prepare(`SELECT ${accountColumns} FROM accounts WHERE identifier = ?`)
		.bind(identifier)
		.first<AccountRow>();
	return row ? toAccount(row) : undefined;
}

/**
 * The account for an address whose owner has just proved they receive mail
 * there, made if this is their first sign-in.
 */
export async function verifiedAccount(database: D1Database, email: string): Promise<Account> {
	const address = cleanEmail(email);
	const time = now();
	await database
		.prepare(
			`INSERT INTO accounts (identifier, email, email_verified_at, created_at)
			 VALUES (?, ?, ?, ?)
			 ON CONFLICT (email) DO UPDATE SET email_verified_at = excluded.email_verified_at`
		)
		.bind(newIdentifier(), address, time, time)
		.run();
	const account = await accountByEmail(database, address);
	if (!account) throw new Error('The account could not be saved.');
	return account;
}

// A fixed salt used only to spend the same time on an address with no
// password as on one with a password, so the time taken does not reveal
// which addresses have accounts.
const unusedSalt = 'no-account-has-this-salt';

/**
 * The Worker's secret password key (PASSWORD_KEY, set in the Cloudflare
 * dashboard as a secret; src/lib/server/sign-in-secrets.ts, passwordHash), or
 * nothing while it is not set. A key shorter than 32 characters is ignored.
 */
export function usablePasswordKey(key: string | undefined): string | undefined {
	const trimmed = key?.trim();
	return trimmed && trimmed.length >= 32 ? trimmed : undefined;
}

async function hashFor(row: AccountRow, password: string, key: string | undefined): Promise<string> {
	return passwordHash(
		password,
		row.passwordSalt!,
		row.passwordIterations ?? passwordIterations,
		row.passwordKeyed ? key : undefined
	);
}

/**
 * The account if the password is right, otherwise nothing. A right password
 * kept with fewer rounds than today, or before the password key was set, is
 * hashed again the current way, so older passwords grow stronger as people
 * sign in. A hash made with the key cannot be checked without it, so the key
 * must not be removed once set.
 */
export async function checkPassword(
	database: D1Database,
	email: string,
	password: string,
	key?: string
): Promise<Account | undefined> {
	const row = await database
		.prepare(`SELECT ${accountColumns} FROM accounts WHERE email = ?`)
		.bind(cleanEmail(email))
		.first<AccountRow>();
	if (!row?.passwordHash || !row.passwordSalt) {
		await passwordHash(password, unusedSalt, passwordIterations, key);
		return undefined;
	}
	if (row.passwordKeyed && !key) {
		console.error('A password was made with the password key, but PASSWORD_KEY is not set.');
		return undefined;
	}
	if (!sameHash(await hashFor(row, password, key), row.passwordHash)) return undefined;
	if ((row.passwordIterations ?? 0) < passwordIterations || (key && !row.passwordKeyed)) {
		await storePassword(database, row.identifier, password, key);
	}
	return toAccount(row);
}

async function storePassword(database: D1Database, accountIdentifier: string, password: string, key: string | undefined) {
	const salt = randomToken(16);
	const hash = await passwordHash(password, salt, passwordIterations, key);
	return database
		.prepare(
			`UPDATE accounts SET password_hash = ?, password_salt = ?, password_iterations = ?, password_keyed = ?
			 WHERE identifier = ?`
		)
		.bind(hash, salt, passwordIterations, key ? 1 : 0, accountIdentifier)
		.run();
}

/**
 * Sets or replaces an account's password, and signs out every other browser
 * signed in to the account, so a changed password locks out anyone who had it.
 * It also clears any count of wrong passwords for the address.
 */
export async function setPassword(
	database: D1Database,
	accountIdentifier: string,
	password: string,
	keepSessionTokenHash: string | undefined,
	key?: string
): Promise<void> {
	const salt = randomToken(16);
	const hash = await passwordHash(password, salt, passwordIterations, key);
	await database.batch([
		database
			.prepare(
				`UPDATE accounts SET password_hash = ?, password_salt = ?, password_iterations = ?, password_keyed = ?,
				 password_changed_at = ? WHERE identifier = ?`
			)
			.bind(hash, salt, passwordIterations, key ? 1 : 0, now(), accountIdentifier),
		database
			.prepare('DELETE FROM password_failures WHERE email = (SELECT email FROM accounts WHERE identifier = ?)')
			.bind(accountIdentifier),
		database
			.prepare('DELETE FROM sessions WHERE account_identifier = ? AND token_hash != ?')
			.bind(accountIdentifier, keepSessionTokenHash ?? '')
	]);
}

/* Wrong passwords ------------------------------------------------------ */

/** Wrong passwords in a row before each pause, and before password sign-in is switched off. */
export const failuresBeforePause = 10;
export const failuresBeforeOff = 100;

/** The first pause, in minutes; each later pause is twice as long, up to a day. */
const firstPauseMinutes = 15;
const longestPauseMinutes = 24 * 60;

export type PasswordGate =
	| { state: 'open' }
	| { state: 'paused'; until: string }
	| { state: 'off' };

/** Whether password sign-in may be tried for this address now. */
async function passwordGate(database: D1Database, email: string): Promise<PasswordGate> {
	const row = await database
		.prepare('SELECT consecutive, paused_until AS pausedUntil FROM password_failures WHERE email = ?')
		.bind(cleanEmail(email))
		.first<{ consecutive: number; pausedUntil: string | null }>();
	if (!row) return { state: 'open' };
	if (row.consecutive >= failuresBeforeOff) return { state: 'off' };
	if (row.pausedUntil && row.pausedUntil > now()) return { state: 'paused', until: row.pausedUntil };
	return { state: 'open' };
}

/** Counts a wrong password for an address, and pauses or switches off password sign-in when it is time. */
async function recordWrongPassword(database: D1Database, email: string): Promise<PasswordGate> {
	const address = cleanEmail(email);
	const time = new Date();
	const count = await countFailure(database, address, time);
	if (count >= failuresBeforeOff) return { state: 'off' };
	if (count % failuresBeforePause !== 0) return { state: 'open' };
	return { state: 'paused', until: await pauseAfter(database, address, count, time) };
}

/** Adds one to the count of failures in a row kept under this name, and returns it. */
async function countFailure(database: D1Database, name: string, time: Date): Promise<number> {
	const row = await database
		.prepare(
			`INSERT INTO password_failures (email, consecutive, last_failed_at) VALUES (?, 1, ?)
			 ON CONFLICT (email) DO UPDATE SET consecutive = consecutive + 1, last_failed_at = excluded.last_failed_at
			 RETURNING consecutive`
		)
		.bind(name, time.toISOString())
		.first<{ consecutive: number }>();
	return row?.consecutive ?? 1;
}

/** Pauses tries for this name, twice as long after each ten failures, and returns when the pause ends. */
async function pauseAfter(database: D1Database, name: string, count: number, time: Date): Promise<string> {
	const pauses = count / failuresBeforePause;
	const pauseMinutes = Math.min(firstPauseMinutes * 2 ** (pauses - 1), longestPauseMinutes);
	const until = new Date(time.getTime() + minutes(pauseMinutes)).toISOString();
	await database.prepare('UPDATE password_failures SET paused_until = ? WHERE email = ?').bind(until, name).run();
	return until;
}

/* Wrong codes at the second step ---------------------------------------- */

/**
 * Wrong second-step codes in a row are counted for the account as well as for
 * each sign-in (src/lib/server/two-step.ts), so signing in again does not
 * start the count over. They are kept in the same table as wrong passwords,
 * under a name no address can have, with the same pauses, but the second step
 * is never switched off: only its owner's app or backup codes can open it.
 */
const secondStepKey = (accountIdentifier: string) => `two-step:${accountIdentifier}`;

/** When the second step may be tried again, or undefined when it may be tried now. */
export async function secondStepPausedUntil(database: D1Database, accountIdentifier: string, time = Date.now()): Promise<string | undefined> {
	const row = await database
		.prepare('SELECT paused_until AS pausedUntil FROM password_failures WHERE email = ?')
		.bind(secondStepKey(accountIdentifier))
		.first<{ pausedUntil: string | null }>();
	return row?.pausedUntil && Date.parse(row.pausedUntil) > time ? row.pausedUntil : undefined;
}

/** Counts a wrong second-step code for an account, and pauses the second step after every ten. */
export async function recordWrongSecondStep(database: D1Database, accountIdentifier: string, time = Date.now()): Promise<void> {
	const count = await countFailure(database, secondStepKey(accountIdentifier), new Date(time));
	if (count % failuresBeforePause === 0) await pauseAfter(database, secondStepKey(accountIdentifier), count, new Date(time));
}

/** Clears the count after a right second-step code. */
export async function clearWrongSecondSteps(database: D1Database, accountIdentifier: string): Promise<void> {
	await database.prepare('DELETE FROM password_failures WHERE email = ?').bind(secondStepKey(accountIdentifier)).run();
}

/** Clears the count after a right password. */
async function clearWrongPasswords(database: D1Database, email: string): Promise<void> {
	await database.prepare('DELETE FROM password_failures WHERE email = ?').bind(cleanEmail(email)).run();
}

export type PasswordResult =
	| { outcome: 'accepted'; account: Account }
	| { outcome: 'wrong' }
	| { outcome: 'paused'; until: string }
	| { outcome: 'off' };

function closed(gate: PasswordGate): PasswordResult {
	return gate.state === 'paused' ? { outcome: 'paused', until: gate.until } : { outcome: 'off' };
}

/**
 * Checks a password the way every form that asks for one should: refused
 * without checking while password sign-in is paused or off for the address,
 * and counted when wrong.
 */
export async function tryPassword(
	database: D1Database,
	email: string,
	password: string,
	key?: string
): Promise<PasswordResult> {
	const gate = await passwordGate(database, email);
	if (gate.state !== 'open') return closed(gate);
	const account = await checkPassword(database, email, password, key);
	if (account) {
		await clearWrongPasswords(database, email);
		return { outcome: 'accepted', account };
	}
	const after = await recordWrongPassword(database, email);
	return after.state === 'open' ? { outcome: 'wrong' } : closed(after);
}

/** Removes an account's password. Code sign-in keeps working. */
export async function removePassword(
	database: D1Database,
	accountIdentifier: string,
	keepSessionTokenHash: string | undefined
): Promise<void> {
	await database.batch([
		database
			.prepare(
				`UPDATE accounts SET password_hash = NULL, password_salt = NULL, password_iterations = NULL,
				 password_keyed = 0, password_changed_at = ? WHERE identifier = ?`
			)
			.bind(now(), accountIdentifier),
		database
			.prepare('DELETE FROM sessions WHERE account_identifier = ? AND token_hash != ?')
			.bind(accountIdentifier, keepSessionTokenHash ?? '')
	]);
}

/* Codes and links ------------------------------------------------------- */

export interface IssuedCode {
	/** Six digits, for codes sent by email; empty for links made by hand. */
	code: string | undefined;
	/** The token for the link /sign-in/link?token=… */
	linkToken: string;
	expiresAt: string;
	/** The code's own row, for the browser that asked for it (newAccountCookie). */
	identifier: string;
}

/** A password chosen on Create an account, hashed, waiting for the code that confirms the address. */
export interface WaitingPassword {
	hash: string;
	salt: string;
	iterations: number;
	keyed: boolean;
}

interface WaitingPasswordRow {
	newPasswordHash: string | null;
	newPasswordSalt: string | null;
	newPasswordIterations: number | null;
	newPasswordKeyed: number;
}

const waitingPasswordColumns = `new_password_hash AS newPasswordHash, new_password_salt AS newPasswordSalt,
	new_password_iterations AS newPasswordIterations, new_password_keyed AS newPasswordKeyed`;

function toWaitingPassword(row: WaitingPasswordRow): WaitingPassword | undefined {
	if (!row.newPasswordHash || !row.newPasswordSalt || !row.newPasswordIterations) return undefined;
	return { hash: row.newPasswordHash, salt: row.newPasswordSalt, iterations: row.newPasswordIterations, keyed: Boolean(row.newPasswordKeyed) };
}

/**
 * The password waiting with a code, for the browser it was chosen in. In any
 * other browser it is left out, and `passwordLeftOut` says so, so the person
 * can be asked to choose one there.
 */
function chosenPassword(row: { identifier: string } & WaitingPasswordRow, chosenHere: string | undefined): { newPassword?: WaitingPassword; passwordLeftOut?: true } {
	const newPassword = toWaitingPassword(row);
	if (!newPassword) return {};
	return chosenHere && sameHash(chosenHere, row.identifier) ? { newPassword } : { passwordLeftOut: true };
}

/**
 * The password still waiting with the newest code for an address, if that code
 * was sent by Create an account in this browser (newAccountCookie) and has not
 * run out. "Send a new code" on the confirm step keeps it, so the new code
 * still makes the account with it.
 */
export async function waitingPasswordFor(database: D1Database, email: string, chosenHere: string | undefined): Promise<WaitingPassword | undefined> {
	const row = await database
		.prepare(
			`SELECT identifier, expires_at AS expiresAt, ${waitingPasswordColumns}
			 FROM sign_in_codes WHERE email = ? AND origin = 'email' ORDER BY created_at DESC LIMIT 1`
		)
		.bind(cleanEmail(email))
		.first<{ identifier: string; expiresAt: string } & WaitingPasswordRow>();
	if (!row || row.expiresAt < now()) return undefined;
	return chosenPassword(row, chosenHere).newPassword;
}

/** Hashes a password chosen on Create an account, to keep with its code until the code is used. */
export async function waitingPassword(password: string, key: string | undefined): Promise<WaitingPassword> {
	const salt = randomToken(16);
	return { hash: await passwordHash(password, salt, passwordIterations, key), salt, iterations: passwordIterations, keyed: Boolean(key) };
}

/**
 * Makes a code and a link for an address. Asking again replaces any earlier
 * code of the same kind for that address, so only the newest one works. A
 * code sent by Create an account carries the password chosen there, which
 * the account gets when the code is used.
 */
export async function issueCode(
	database: D1Database,
	email: string,
	origin: CodeOrigin,
	createdBy: string | null = null,
	newPassword?: WaitingPassword
): Promise<IssuedCode> {
	const address = cleanEmail(email);
	const identifier = newIdentifier();
	const code = origin === 'email' ? randomCode() : undefined;
	const linkToken = randomToken();
	const created = new Date();
	const expiresAt = new Date(created.getTime() + minutes(codeLifetimeMinutes[origin])).toISOString();
	await database.batch([
		database
			.prepare('DELETE FROM sign_in_codes WHERE (email = ? AND origin = ?) OR expires_at < ?')
			.bind(address, origin, created.toISOString()),
		database
			.prepare(
				`INSERT INTO sign_in_codes (identifier, email, code_hash, link_hash, origin, created_by, created_at, expires_at,
				 new_password_hash, new_password_salt, new_password_iterations, new_password_keyed)
				 VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)`
			)
			.bind(
				identifier,
				address,
				code ? await sha256Hex(`${address.toLocaleLowerCase('en-US')}:${code}`) : null,
				await sha256Hex(linkToken),
				origin,
				createdBy,
				created.toISOString(),
				expiresAt,
				newPassword?.hash ?? null,
				newPassword?.salt ?? null,
				newPassword?.iterations ?? null,
				newPassword?.keyed ? 1 : 0
			)
	]);
	return { code, linkToken, expiresAt, identifier };
}

export type CodeResult =
	| { outcome: 'accepted'; email: string; newPassword?: WaitingPassword; passwordLeftOut?: true }
	| { outcome: 'wrong' | 'expired' | 'too-many' };

/**
 * Checks a six-digit code typed for an address. A right code works once.
 * `chosenHere` is this browser's newAccountCookie, which decides whether a
 * password chosen on Create an account comes with it.
 */
export async function useCode(database: D1Database, email: string, code: string, chosenHere?: string): Promise<CodeResult> {
	const address = cleanEmail(email);
	const row = await database
		.prepare(
			`SELECT identifier, code_hash AS codeHash, expires_at AS expiresAt, ${waitingPasswordColumns}
			 FROM sign_in_codes WHERE email = ? AND origin = 'email' ORDER BY created_at DESC LIMIT 1`
		)
		.bind(address)
		.first<{ identifier: string; codeHash: string; expiresAt: string } & WaitingPasswordRow>();
	if (!row || row.expiresAt < now()) return { outcome: 'expired' };
	// The try is counted before the code is checked, so tries sent at the same
	// moment cannot share one count.
	const counted = await database
		.prepare(
			`UPDATE sign_in_codes SET wrong_attempts = wrong_attempts + 1
			 WHERE identifier = ? AND wrong_attempts < ? RETURNING wrong_attempts AS attempts`
		)
		.bind(row.identifier, maximumWrongAttempts)
		.first<{ attempts: number }>();
	if (!counted) return { outcome: 'too-many' };
	const typed = code.replace(/\s+/g, '');
	const hash = await sha256Hex(`${address.toLocaleLowerCase('en-US')}:${typed}`);
	if (!sameHash(hash, row.codeHash)) return { outcome: counted.attempts >= maximumWrongAttempts ? 'too-many' : 'wrong' };
	// Deleting the row is what makes the code single-use: if two requests race,
	// only the one whose delete removes the row signs in.
	const { meta } = await database.prepare('DELETE FROM sign_in_codes WHERE identifier = ?').bind(row.identifier).run();
	if (meta.changes !== 1) return { outcome: 'expired' };
	return { outcome: 'accepted', email: address, ...chosenPassword(row, chosenHere) };
}

/**
 * Gives an account the password chosen on Create an account, once the code
 * has confirmed the address. An account that already has a password keeps
 * it, since changing a password has its own page (/profile/password), which
 * asks for the old one or a recent code. Returns whether the password was set.
 */
export async function adoptWaitingPassword(database: D1Database, accountIdentifier: string, password: WaitingPassword): Promise<boolean> {
	const { meta } = await database
		.prepare(
			`UPDATE accounts SET password_hash = ?, password_salt = ?, password_iterations = ?, password_keyed = ?,
			 password_changed_at = ? WHERE identifier = ? AND password_hash IS NULL`
		)
		.bind(password.hash, password.salt, password.iterations, password.keyed ? 1 : 0, now(), accountIdentifier)
		.run();
	return meta.changes === 1;
}

export type LinkResult = { outcome: 'accepted'; email: string; origin: CodeOrigin; newPassword?: WaitingPassword; passwordLeftOut?: true } | { outcome: 'expired' };

/** The address a sign-in link was made for, if it still works. A link works once. `chosenHere` is as for useCode. */
export async function useLink(database: D1Database, token: string, chosenHere?: string): Promise<LinkResult> {
	if (!token || token.length > 100) return { outcome: 'expired' };
	const row = await database
		.prepare(
			`SELECT identifier, email, origin, expires_at AS expiresAt, ${waitingPasswordColumns}
			 FROM sign_in_codes WHERE link_hash = ?`
		)
		.bind(await sha256Hex(token))
		.first<{ identifier: string; email: string; origin: CodeOrigin; expiresAt: string } & WaitingPasswordRow>();
	if (!row || row.expiresAt < now()) return { outcome: 'expired' };
	const { meta } = await database.prepare('DELETE FROM sign_in_codes WHERE identifier = ?').bind(row.identifier).run();
	if (meta.changes !== 1) return { outcome: 'expired' };
	return { outcome: 'accepted', email: row.email, origin: row.origin, ...chosenPassword(row, chosenHere) };
}

/** Whether a link token still works, without using it up (for the confirmation page). */
export async function linkStillWorks(database: D1Database, token: string): Promise<boolean> {
	if (!token || token.length > 100) return false;
	const row = await database
		.prepare('SELECT expires_at AS expiresAt FROM sign_in_codes WHERE link_hash = ?')
		.bind(await sha256Hex(token))
		.first<{ expiresAt: string }>();
	return Boolean(row && row.expiresAt >= now());
}

/* Sessions ------------------------------------------------------------- */

/**
 * How a session started. A passkey is both steps of sign-in at once (it
 * checks the device and the person's fingerprint, face or PIN), so a passkey
 * session never waits for the second step (decision record 0062).
 */
export type SessionMethod = 'code' | 'link' | 'password' | 'passkey' | 'google' | 'microsoft';

/** Whether a session waits for the second step (migrations/20261123T0500_add_two_step_sign_in.sql). */
export type SecondStep = 'none' | 'waiting' | 'done';

export interface SessionOptions {
	/** The browser and system, such as "Firefox on Windows" (src/lib/device-label.ts). */
	device?: string | null;
	/** 'waiting' when the account has an authenticator app, so the second step comes next. */
	secondStep?: SecondStep;
	/** A 30-day "Keep me signed in" session. */
	lasting?: boolean;
}

/** Starts a session and returns the token for the cookie. */
export async function startSession(
	database: D1Database,
	accountIdentifier: string,
	method: SessionMethod,
	{ device = null, secondStep = 'none', lasting = false }: SessionOptions = {}
): Promise<{ token: string; expiresAt: Date }> {
	const token = randomToken();
	const started = new Date();
	const expiresAt = new Date(started.getTime() + (lasting ? lastingSessionDays * 24 : sessionHours) * 60 * 60 * 1000);
	await database.batch([
		// Ended sessions are removed here, so the table does not grow.
		database.prepare('DELETE FROM sessions WHERE expires_at < ?').bind(started.toISOString()),
		database
			.prepare(
				`INSERT INTO sessions (token_hash, account_identifier, created_at, last_seen_at, expires_at, method, device, second_step, lasting)
				 VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)`
			)
			.bind(
				await sha256Hex(token),
				accountIdentifier,
				started.toISOString(),
				started.toISOString(),
				expiresAt.toISOString(),
				method,
				device,
				secondStep,
				lasting ? 1 : 0
			),
		database
			.prepare('UPDATE accounts SET last_signed_in_at = ? WHERE identifier = ?')
			.bind(started.toISOString(), accountIdentifier)
	]);
	return { token, expiresAt };
}

export interface ActiveSession {
	account: Account;
	tokenHash: string;
	expiresAt: string;
	/** How the session started. */
	method: SessionMethod;
	/** When the session started. */
	startedAt: string;
	/** When the session was last used, to within five minutes. */
	lastSeenAt: string;
	/** Whether the second step is still to come, done, or not needed. */
	secondStep: SecondStep;
	/** A 30-day "Keep me signed in" session. */
	lasting: boolean;
}

/**
 * Whether the person signed in, by any means, in the last few minutes:
 * needed before turning two-step sign-in on or off, so someone who finds a
 * browser left signed in cannot.
 */
export function signedInRecently(session: ActiveSession | undefined, time = Date.now()): boolean {
	return Boolean(session) && time - Date.parse(session!.startedAt) <= minutes(recentProofMinutes);
}

/** Whether a session has run past the limits for workspace access: 12 hours, or 4 hours unused. */
export function pastWorkspaceLimits(session: ActiveSession, time = Date.now()): boolean {
	return (
		time - Date.parse(session.startedAt) > sessionHours * 60 * 60 * 1000 ||
		time - Date.parse(session.lastSeenAt) > inactivityHours * 60 * 60 * 1000
	);
}

/** How long after a code or link sign-in the person may choose a new password without the old one. */
const recentProofMinutes = 10;

/**
 * Whether this session began with a code or a link from the last few minutes.
 * That proves the person receives mail at the address (or was sent a link by
 * the lead author) just now, which is enough to replace a forgotten password.
 */
export function provedRecently(session: ActiveSession | undefined, time = Date.now()): boolean {
	if (!session || (session.method !== 'code' && session.method !== 'link')) return false;
	return time - Date.parse(session.startedAt) <= minutes(recentProofMinutes);
}

/**
 * The account signed in with this session token, if the session has not
 * ended. Use keeps it alive up to its 12-hour limit.
 */
export async function sessionAccount(database: D1Database, token: string | undefined): Promise<ActiveSession | undefined> {
	if (!token || token.length > 100) return undefined;
	const tokenHash = await sha256Hex(token);
	const row = await database
		.prepare(
			`SELECT accounts.identifier, accounts.email, accounts.password_hash AS passwordHash,
				sessions.last_seen_at AS lastSeenAt, sessions.expires_at AS expiresAt,
				sessions.method, sessions.created_at AS startedAt, sessions.second_step AS secondStep, sessions.lasting,
				accounts.authenticator_secret IS NOT NULL AS hasTwoStep
			 FROM sessions JOIN accounts ON accounts.identifier = sessions.account_identifier
			 WHERE sessions.token_hash = ?`
		)
		.bind(tokenHash)
		.first<{
			identifier: string;
			email: string;
			passwordHash: string | null;
			lastSeenAt: string;
			expiresAt: string;
			method: SessionMethod;
			startedAt: string;
			secondStep: SecondStep;
			lasting: number;
			hasTwoStep: number;
		}>();
	if (!row) return undefined;
	const time = Date.now();
	const idleSince = Date.parse(row.lastSeenAt);
	// A "Keep me signed in" session is not ended for being unused; it ends at its 30 days.
	const idleLimit = row.lasting ? lastingSessionDays * 24 : inactivityHours;
	if (Date.parse(row.expiresAt) <= time || time - idleSince > idleLimit * 60 * 60 * 1000) {
		await database.prepare('DELETE FROM sessions WHERE token_hash = ?').bind(tokenHash).run();
		return undefined;
	}
	// Recording every page view would mean a write per request; once every
	// five minutes is enough to measure four hours without use.
	if (time - idleSince > minutes(5)) {
		await database
			.prepare('UPDATE sessions SET last_seen_at = ? WHERE token_hash = ?')
			.bind(new Date(time).toISOString(), tokenHash)
			.run();
	}
	return {
		account: { identifier: row.identifier, email: row.email, hasPassword: Boolean(row.passwordHash), hasTwoStep: Boolean(row.hasTwoStep) },
		tokenHash,
		expiresAt: row.expiresAt,
		method: row.method,
		startedAt: row.startedAt,
		lastSeenAt: row.lastSeenAt,
		secondStep: row.secondStep,
		lasting: Boolean(row.lasting)
	};
}

/** Ends one session. */
export async function endSession(database: D1Database, token: string | undefined): Promise<void> {
	if (!token || token.length > 100) return;
	await database.prepare('DELETE FROM sessions WHERE token_hash = ?').bind(await sha256Hex(token)).run();
}

/** Ends every session of an account, for example when the person's access is removed. */
export async function endAllSessions(database: D1Database, accountIdentifier: string): Promise<void> {
	await database.prepare('DELETE FROM sessions WHERE account_identifier = ?').bind(accountIdentifier).run();
}

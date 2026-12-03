/**
 * Mail going out from the project inbox: replies, new messages, scheduled
 * sends, and the delivery reports that come back (site/MAIL.md, "How mail
 * goes out").
 *
 * A message is written to mail_messages first (as "scheduled" when it waits
 * for a time, or "sending"), then handed to a carrier
 * (src/lib/server/mail/carriers.ts). Replies and other mail people started
 * go through Cloudflare Email Service; outreach goes through the outreach
 * carrier (src/lib/server/mail/outreach.ts). A copy of every sent message is
 * kept in the bucket like received mail.
 */
import { attachmentLimitBytes, snippetOf, textToHtml, type MailAddress, normalizeSubject } from '#lib/mail.ts';
import { buildRawMessage, newMessageIdentifier, type OutgoingAttachment, type OutgoingMail } from './mime.ts';
import { actionStatement, bucketKeys, currentTime, type MailCarriers, type MailContext } from './context.ts';
import { inboxForAddress, mayOpenThread, sendingAddresses } from './inboxes.ts';
import { openScannedFile, stillScanning, storeSentFile } from '#lib/server/file-scans.ts';
import { CompositionLinkError, joinStatements, linkedFilesForMessage, linkedFilesState, linkExpiry, withLinks } from './linked-files.ts';
import { heldForVirusCheck } from '#lib/mail.ts';
import { suppress, suppressedAmong } from './suppressions.ts';
import { SmtpError } from './smtp.ts';

/** Minutes to wait before each new try of a reply that failed for a reason that may pass: about two hours in all. */
const sendRetryMinutes = [1, 5, 15, 30, 60] as const;

/**
 * Cloudflare Email Service error codes that may pass if the message waits
 * (Email Service, "Workers API", "Error codes"): the service busy, a sending
 * limit reached, or the domain still being set up. Every other code, such as
 * an unverified sender or a message too large, is marked failed at once. An
 * error without a code (a network fault) is tried again too.
 */
const passingSendCodes = new Set([
	'E_RATE_LIMIT_EXCEEDED',
	'E_DAILY_LIMIT_EXCEEDED',
	'E_INTERNAL_SERVER_ERROR',
	'E_EMAIL_SENDING_NOT_READY',
	'E_TEMPORARY_AUTHENTICATION_ERROR'
]);

/** Whether a carrier's error may pass if the message is tried again later. */
function mayPass(problem: unknown): boolean {
	if (problem instanceof SmtpError) return !problem.permanent;
	if (problem instanceof TypeError) return false;
	const code = problem && typeof problem === 'object' && 'code' in problem ? String((problem as { code: unknown }).code) : null;
	return code === null || passingSendCodes.has(code);
}

/** Cloudflare Email Service takes at most 50 recipients and 25 MiB a message ("Limits"). */
const recipientLimit = 50;
/** Attachments a person adds, before encoding, which adds about a third. */
export { attachmentLimitBytes };

export interface Composition {
	/** Who wrote it; null for the away message, which the inbox sends by itself. */
	personIdentifier: string | null;
	/** The conversation this replies in, or null for a new one. */
	threadIdentifier: string | null;
	/** One of the project's addresses. */
	from: string;
	to: MailAddress[];
	cc?: MailAddress[];
	bcc?: MailAddress[];
	subject: string;
	text: string;
	attachments?: { filename: string; mediaType: string; content: Uint8Array }[];
	/** Big files sent up beforehand (linked-files.ts), which go as download links in the message's text. */
	links?: string[];
	/** Send at this time instead of now. */
	sendAt?: string | null;
	/** In a conversation, the message this answers; the latest one when not given. */
	answering?: string | null;
	/**
	 * Forwarding a message of this conversation: it does not thread as a
	 * reply, the do-not-email list is checked as for a new message, and the
	 * chosen attachments of the forwarded message go with it.
	 */
	forward?: { message: string; attachments: string[] } | null;
	/** "Remind me": the conversation comes back to the inbox at this time unless a reply comes first. */
	remindAt?: string | null;
	/**
	 * The pause before a message sent now goes, in seconds, so it can be
	 * pulled back (undo send, src/lib/server/mail/writing.ts). The message
	 * waits as scheduled, marked held_for_undo, and goes when the pause ends.
	 */
	holdForUndo?: number;
	/** The away message: recorded as an automatic reply. */
	automatic?: boolean;
}

export class CompositionError extends Error {}

/**
 * Saves a message to send, now or later, and starts a conversation for it
 * when it is not a reply. A new message (not a reply) is refused when a
 * recipient is on the do-not-email list.
 */
export async function queueMessage(context: MailContext, composition: Composition): Promise<{ messageIdentifier: string; threadIdentifier: string; scheduled: boolean; pause: number }> {
	const database = context.database;
	const at = currentTime(context);
	const stamp = at.toISOString();
	const recipients = [...composition.to, ...(composition.cc ?? []), ...(composition.bcc ?? [])];
	if (composition.to.length === 0) throw new CompositionError('Add at least one address in To.');
	if (recipients.length > recipientLimit) throw new CompositionError(`A message can go to at most ${recipientLimit} addresses.`);
	// From one of the sender's own inboxes (src/lib/server/mail/inboxes.ts), and only in a conversation they may open.
	const fromInbox = await inboxForAddress(context, composition.from);
	if (!fromInbox || !(await sendingAddresses(context, composition.personIdentifier)).includes(composition.from.toLowerCase())) {
		throw new CompositionError('Choose one of your inboxes’ addresses to send from.');
	}
	if (composition.threadIdentifier && composition.personIdentifier && !(await mayOpenThread(context, composition.personIdentifier, composition.threadIdentifier))) {
		throw new CompositionError('That conversation is in an inbox you are not on.');
	}
	const forward = composition.threadIdentifier ? (composition.forward ?? null) : null;
	const attachments = [...(composition.attachments ?? []), ...(forward ? await forwardedAttachments(context, composition.threadIdentifier!, forward) : [])];
	const size = attachments.reduce((total, item) => total + item.content.byteLength, 0);
	if (size > attachmentLimitBytes) throw new CompositionError('The attachments are too large together; the limit is 18 MB. Send the biggest as a link instead.');
	const links = await linkedFilesForMessage(context, composition.personIdentifier, composition.links ?? []).catch((problem) => {
		throw problem instanceof CompositionLinkError ? new CompositionError(problem.message) : problem;
	});

	let threadIdentifier = composition.threadIdentifier;
	let inReplyTo: string | null = null;
	let references: string | null = null;
	if (threadIdentifier && !forward) {
		const answered = await database
			.prepare(
				`SELECT message_id, reference_ids FROM mail_messages WHERE thread_identifier = ?1 AND message_id IS NOT NULL
				 AND status IN ('received', 'sent') ORDER BY identifier = ?2 DESC, COALESCE(received_at, sent_at) DESC LIMIT 1`
			)
			.bind(threadIdentifier, composition.answering ?? '')
			.first<{ message_id: string; reference_ids: string | null }>();
		if (answered) {
			inReplyTo = answered.message_id;
			references = [...(answered.reference_ids ?? '').split(/\s+/).filter(Boolean).slice(-10), answered.message_id].join(' ');
		}
	} else {
		const suppressed = await suppressedAmong(context, recipients.map((item) => item.email));
		if (suppressed.size) {
			throw new CompositionError(`These addresses are on the do-not-email list: ${[...suppressed].join(', ')}.`);
		}
	}

	const later = composition.sendAt && new Date(composition.sendAt).getTime() > at.getTime() + 30_000 ? new Date(composition.sendAt).toISOString() : null;
	const pause = !later && composition.holdForUndo && composition.holdForUndo > 0 ? Math.min(composition.holdForUndo, 30) : 0;
	const sendAt = later ?? (pause ? new Date(at.getTime() + pause * 1000).toISOString() : null);
	const messageIdentifier = crypto.randomUUID();
	const expiresAt = linkExpiry(new Date(sendAt ?? stamp));
	const text = await withLinks(context, composition.text, links, expiresAt);
	const statements = [];
	if (!threadIdentifier) {
		threadIdentifier = crypto.randomUUID();
		const counterpart = composition.to[0];
		statements.push(
			database
				.prepare(
					`INSERT INTO mail_threads (identifier, subject, normalized_subject, folder, unread, project_address, counterpart_address,
					 counterpart_name, message_count, last_message_at, created_at, updated_at, inbox_identifier)
					 VALUES (?1, ?2, ?3, 'archive', 0, ?4, ?5, ?6, 0, ?7, ?7, ?7, ?8)`
				)
				.bind(
					threadIdentifier,
					composition.subject,
					normalizeSubject(composition.subject),
					composition.from.toLowerCase(),
					counterpart.email,
					counterpart.name ?? null,
					stamp,
					fromInbox.identifier
				)
		);
	}
	statements.push(
		database
			.prepare(
				`INSERT INTO mail_messages (identifier, thread_identifier, direction, status, in_reply_to, reference_ids, from_address,
				 to_list, cc_list, bcc_list, subject, text_body, snippet, sent_by, scheduled_for, held_for_undo, automatic, carrier, created_at)
				 VALUES (?, ?, 'out', ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'cloudflare', ?)`
			)
			.bind(
				messageIdentifier,
				threadIdentifier,
				sendAt ? 'scheduled' : 'sending',
				inReplyTo,
				references,
				composition.from.toLowerCase(),
				JSON.stringify(composition.to),
				JSON.stringify(composition.cc ?? []),
				JSON.stringify(composition.bcc ?? []),
				composition.subject,
				text,
				snippetOf(text),
				composition.personIdentifier,
				sendAt,
				pause ? 1 : 0,
				composition.automatic ? 1 : 0,
				stamp
			)
	);
	for (const attachment of attachments) {
		const id = crypto.randomUUID();
		const key = bucketKeys.attachment(messageIdentifier, id);
		// Held until the virus check passes; sendMessage waits for it (site/SCANNING.md).
		await storeSentFile(
			context.database,
			context.bucket,
			{ objectKey: key, purpose: 'mail-outgoing', subject: messageIdentifier, bytes: attachment.content, httpMetadata: { contentType: attachment.mediaType } },
			at
		);
		statements.push(
			database
				.prepare(
					`INSERT INTO mail_attachments (identifier, message_identifier, filename, media_type, size, inline, bucket_key) VALUES (?, ?, ?, ?, ?, 0, ?)`
				)
				.bind(id, messageIdentifier, attachment.filename, attachment.mediaType, attachment.content.byteLength, key)
		);
	}
	statements.push(...joinStatements(context, links, messageIdentifier, expiresAt));
	if (composition.remindAt) {
		statements.push(
			database
				.prepare('UPDATE mail_threads SET remind_at = ?, remind_set_at = ? WHERE identifier = ?')
				.bind(new Date(composition.remindAt).toISOString(), sendAt ?? stamp, threadIdentifier)
		);
	}
	statements.push(
		actionStatement(context, {
			personIdentifier: composition.personIdentifier,
			action: composition.automatic
				? 'Sent the away message'
				: later
					? 'Scheduled a message'
					: forward
						? 'Forwarded'
						: composition.threadIdentifier
							? 'Replied'
							: 'Wrote a new message',
			threadIdentifier,
			note: later
		})
	);
	await database.batch(statements);
	return { messageIdentifier, threadIdentifier, scheduled: later !== null, pause };
}

/** The chosen attachments of a message in this conversation, read back from the bucket to forward. */
async function forwardedAttachments(
	context: MailContext,
	threadIdentifier: string,
	forward: { message: string; attachments: string[] }
): Promise<{ filename: string; mediaType: string; content: Uint8Array }[]> {
	const chosen = [...new Set(forward.attachments)].slice(0, 50);
	if (chosen.length === 0) return [];
	const { results } = await context.database
		.prepare(
			`SELECT a.filename, a.media_type, a.bucket_key, m.direction FROM mail_attachments a JOIN mail_messages m ON m.identifier = a.message_identifier
			 WHERE m.thread_identifier = ? AND a.message_identifier = ? AND a.identifier IN (${chosen.map(() => '?').join(', ')})`
		)
		.bind(threadIdentifier, forward.message, ...chosen)
		.all<{ filename: string; media_type: string; bucket_key: string; direction: string }>();
	const found = [];
	for (const row of results) {
		// A file goes on only once the virus check has passed (site/SCANNING.md).
		const opened = await openScannedFile(context.database, context.bucket, row.bucket_key);
		if (opened.state === 'missing') throw new CompositionError(`The attachment ${row.filename} is no longer stored, so it cannot be forwarded.`);
		if (opened.state === 'held') {
			throw new CompositionError(`The attachment ${row.filename} is held until the virus check passes, so it cannot be forwarded yet. Untick it to forward the message without it.`);
		}
		const object = opened.object;
		found.push({ filename: row.filename, mediaType: row.media_type, content: new Uint8Array(await object.arrayBuffer()) });
	}
	return found;
}

interface MessageRow {
	identifier: string;
	thread_identifier: string;
	status: string;
	from_address: string;
	to_list: string;
	cc_list: string;
	bcc_list: string;
	subject: string;
	text_body: string;
	in_reply_to: string | null;
	reference_ids: string | null;
	reply_to: string | null;
	outreach_recipient_identifier: string | null;
	sent_by: string | null;
	send_attempts: number;
}

export interface SendOptions {
	/** Headers to add, such as List-Unsubscribe for outreach. */
	headers?: Record<string, string>;
	/** The From name; the project's sender name when not given. */
	fromName?: string;
	/** Where replies should go. */
	replyTo?: string | null;
}

/**
 * Sends one waiting message through its carrier. The row is claimed first,
 * so two runs can never send the same message twice.
 */
export async function sendMessage(
	context: MailContext,
	carriers: MailCarriers,
	messageIdentifier: string,
	options: SendOptions = {}
): Promise<{ sent: boolean; held?: boolean; error?: string }> {
	const database = context.database;
	const at = currentTime(context);
	// A message another run started sending is left to it, unless that run stopped partway (ten minutes on).
	const claim = await database
		.prepare(
			`UPDATE mail_messages SET status = 'sending', error = NULL, claimed_at = ?1 WHERE identifier = ?2
			 AND (status = 'scheduled' OR (status = 'sending' AND sent_at IS NULL AND (claimed_at IS NULL OR claimed_at < ?3)))`
		)
		.bind(at.toISOString(), messageIdentifier, new Date(at.getTime() - 10 * 60_000).toISOString())
		.run();
	if ((claim.meta.changes ?? 0) === 0) return { sent: false, error: 'The message was already sent or cancelled.' };
	const row = await database.prepare('SELECT * FROM mail_messages WHERE identifier = ?').bind(messageIdentifier).first<MessageRow>();
	if (!row) return { sent: false, error: 'The message is gone.' };
	const outreach = row.outreach_recipient_identifier !== null;
	const carrier = outreach ? carriers.outreach : carriers.replies;
	const fail = async (message: string) => {
		await database.batch([
			database.prepare(`UPDATE mail_messages SET status = 'failed', error = ? WHERE identifier = ?`).bind(message, messageIdentifier),
			actionStatement(context, { personIdentifier: null, action: 'A message could not be sent', threadIdentifier: row.thread_identifier, note: message })
		]);
		return { sent: false, error: message };
	};
	if (!carrier || !context.settings.domain) {
		return fail(outreach ? 'The outreach mail service is not set up yet (site/MAIL.md, "Outreach").' : 'Sending is not switched on yet (site/MAIL.md, "Switching email on").');
	}

	const { results: attachmentRows } = await database
		.prepare('SELECT filename, media_type, content_id, bucket_key FROM mail_attachments WHERE message_identifier = ?')
		.bind(messageIdentifier)
		.all<{ filename: string; media_type: string; content_id: string | null; bucket_key: string }>();
	// Nothing goes out until every attachment has passed the virus check
	// (site/SCANNING.md). While a check is still running, the message waits as
	// scheduled and the five-minute run tries it again.
	const attachments: OutgoingAttachment[] = [];
	for (const item of attachmentRows) {
		const opened = await openScannedFile(database, context.bucket, item.bucket_key);
		if (opened.state === 'missing') return fail(`The attachment ${item.filename} is missing from storage.`);
		if (opened.state === 'held') {
			const scan = opened.scan;
			if (stillScanning(scan)) {
				await database
					.prepare(`UPDATE mail_messages SET status = 'scheduled', scheduled_for = ?, held_for_undo = 0, error = ? WHERE identifier = ?`)
					.bind(new Date(at.getTime() + 60_000).toISOString(), heldForVirusCheck, messageIdentifier)
					.run();
				return { sent: false, held: true, error: heldForVirusCheck };
			}
			return fail(
				scan?.status === 'flagged'
					? `The virus check found ${scan.reason ? `“${scan.reason}”` : 'something harmful'} in the attachment ${item.filename}, so the message was not sent. Remove it and send again.`
					: `The attachment ${item.filename} could not be checked for viruses, so the message was not sent. Remove it and send again.`
			);
		}
		const object = opened.object;
		attachments.push({
			filename: item.filename,
			mediaType: item.media_type,
			content: new Uint8Array(await object.arrayBuffer()),
			...(item.content_id ? { contentId: item.content_id } : {})
		});
	}
	// Files sent as links wait for the virus check like attachments, so a link never points at a file that will be held.
	const linked = await linkedFilesState(context, messageIdentifier);
	if (linked.state === 'refused') return fail(linked.reason);
	if (linked.state === 'waiting') {
		await database
			.prepare(`UPDATE mail_messages SET status = 'scheduled', scheduled_for = ?, held_for_undo = 0, error = ? WHERE identifier = ?`)
			.bind(new Date(at.getTime() + 60_000).toISOString(), heldForVirusCheck, messageIdentifier)
			.run();
		return { sent: false, held: true, error: heldForVirusCheck };
	}
	const headers: Record<string, string> = { ...options.headers };
	if (row.in_reply_to) headers['In-Reply-To'] = `<${row.in_reply_to}>`;
	if (row.reference_ids) headers.References = row.reference_ids.split(/\s+/).filter(Boolean).map((id) => `<${id}>`).join(' ');
	const fromDomain = row.from_address.split('@')[1] ?? context.settings.domain;
	const mail: OutgoingMail = {
		from: { email: row.from_address, name: options.fromName ?? context.settings.senderName },
		to: JSON.parse(row.to_list) as MailAddress[],
		cc: JSON.parse(row.cc_list) as MailAddress[],
		bcc: JSON.parse(row.bcc_list) as MailAddress[],
		replyTo: options.replyTo ? { email: options.replyTo } : null,
		subject: row.subject,
		text: row.text_body,
		html: textToHtml(row.text_body),
		headers,
		attachments,
		messageId: newMessageIdentifier(fromDomain),
		date: at
	};

	let sentIdentifiers: { messageId: string; providerMessageId: string | null };
	try {
		sentIdentifiers = await carrier.send(mail);
	} catch (problem) {
		const reason = problem instanceof Error ? problem.message : String(problem);
		// A reply that failed for a reason that may pass waits and is tried again by the mail run (site/MAIL.md, "When something fails").
		// Outreach keeps its own pace and is not tried again here.
		const attempts = (row.send_attempts ?? 0) + 1;
		if (!outreach && mayPass(problem) && attempts <= sendRetryMinutes.length) {
			const next = new Date(at.getTime() + sendRetryMinutes[attempts - 1] * 60_000);
			const note = `Not sent yet: ${reason} It is tried again by itself, ${attempts === sendRetryMinutes.length ? 'one last time' : `try ${attempts + 1} of ${sendRetryMinutes.length + 1}`}, at ${next.toISOString().slice(11, 16)} UTC.`;
			await database
				.prepare(`UPDATE mail_messages SET status = 'scheduled', scheduled_for = ?, held_for_undo = 0, send_attempts = ?, error = ? WHERE identifier = ?`)
				.bind(next.toISOString(), attempts, note, messageIdentifier)
				.run();
			return { sent: false, held: true, error: note };
		}
		return fail(attempts > 1 ? `${reason} (after ${attempts} tries)` : reason);
	}

	// Keep a copy as sent, with the Message-ID the other side sees.
	const copy = buildRawMessage({ ...mail, messageId: sentIdentifiers.messageId });
	const rawKey = bucketKeys.raw(messageIdentifier, at);
	await context.bucket.put(rawKey, copy, { httpMetadata: { contentType: 'message/rfc822' } });
	const stamp = at.toISOString();
	await database.batch([
		database
			.prepare(
				`UPDATE mail_messages SET status = 'sent', sent_at = ?, message_id = ?, provider_message_id = ?, carrier = ?, raw_key = ?, size = ?, reply_to = ?
				 WHERE identifier = ?`
			)
			.bind(stamp, sentIdentifiers.messageId, sentIdentifiers.providerMessageId, carrier.name, rawKey, copy.length, options.replyTo ?? null, messageIdentifier),
		database
			.prepare(
				`UPDATE mail_threads SET message_count = message_count + 1, last_message_at = ?1, last_outbound_at = ?1, updated_at = ?1 WHERE identifier = ?2`
			)
			.bind(stamp, row.thread_identifier),
		database
			.prepare('INSERT INTO mail_search (subject, sender, body, message_identifier, thread_identifier) VALUES (?, ?, ?, ?, ?)')
			.bind(row.subject, row.from_address, row.text_body.slice(0, 100_000), messageIdentifier, row.thread_identifier)
	]);
	return { sent: true };
}

/**
 * Sends a message when the pause before it goes has ended, unless it was
 * pulled back or sent at once meanwhile. Run after the page has answered
 * (src/lib/server/environment.ts, afterResponse); the mail tick sends it if
 * this never runs.
 */
export async function sendWhenPauseEnds(context: MailContext, carriers: MailCarriers, messageIdentifier: string, seconds: number): Promise<void> {
	await new Promise((resolve) => setTimeout(resolve, seconds * 1000 + 200));
	const row = await context.database
		.prepare(`SELECT 1 AS waiting FROM mail_messages WHERE identifier = ? AND status = 'scheduled' AND held_for_undo = 1`)
		.bind(messageIdentifier)
		.first();
	if (row) await sendMessage(context, carriers, messageIdentifier);
}

/** Sends scheduled messages whose time has come (not outreach, which paces itself). Run by the mail tick. */
export async function sendDueMessages(context: MailContext, carriers: MailCarriers, limit = 20): Promise<number> {
	const { results } = await context.database
		.prepare(
			`SELECT identifier FROM mail_messages WHERE status = 'scheduled' AND scheduled_for <= ? AND outreach_recipient_identifier IS NULL
			 ORDER BY scheduled_for LIMIT ?`
		)
		.bind(currentTime(context).toISOString(), limit)
		.all<{ identifier: string }>();
	let sent = 0;
	for (const { identifier } of results) if ((await sendMessage(context, carriers, identifier)).sent) sent += 1;
	return sent;
}

export async function cancelScheduled(context: MailContext, personIdentifier: string, messageIdentifier: string): Promise<boolean> {
	const row = await context.database
		.prepare(`SELECT thread_identifier FROM mail_messages WHERE identifier = ? AND status IN ('scheduled', 'failed')`)
		.bind(messageIdentifier)
		.first<{ thread_identifier: string }>();
	if (!row) return false;
	await context.database.batch([
		context.database.prepare(`UPDATE mail_messages SET status = 'cancelled' WHERE identifier = ?`).bind(messageIdentifier),
		actionStatement(context, { personIdentifier, action: 'Cancelled a message', threadIdentifier: row.thread_identifier })
	]);
	return true;
}

/** Puts a failed message back to be sent, or a scheduled one to go now. */
export async function sendAgain(context: MailContext, personIdentifier: string, messageIdentifier: string): Promise<boolean> {
	const at = currentTime(context).toISOString();
	const result = await context.database
		.prepare(`UPDATE mail_messages SET status = 'scheduled', scheduled_for = ?, held_for_undo = 0, error = NULL WHERE identifier = ? AND status IN ('scheduled', 'failed')
			 AND outreach_recipient_identifier IS NULL`)
		.bind(at, messageIdentifier)
		.run();
	if ((result.meta.changes ?? 0) === 0) return false;
	await actionStatement(context, { personIdentifier, action: 'Sent a message again', note: messageIdentifier }).run();
	return true;
}

// ---------------------------------------------------------------------------
// Delivery reports from Cloudflare Email Service (Queues event subscription)
// ---------------------------------------------------------------------------

const deliveryOrder = ['deferred', 'delivered', 'failed', 'rejected', 'bounced', 'complained'];

/**
 * Records one Email Sending event ("Event subscriptions", event schema
 * version 1): the type, such as cf.email.sending.message.bounced, and a
 * payload with messageId, recipient, delivery and bounce details. A hard
 * bounce or a spam complaint puts the address on the do-not-email list.
 */
export async function recordDeliveryEvent(context: MailContext, event: unknown): Promise<boolean> {
	if (!event || typeof event !== 'object') return false;
	const { type, payload, metadata } = event as {
		type?: string;
		payload?: {
			messageId?: string;
			recipient?: string;
			delivery?: { status?: string; smtpResponse?: string };
			bounce?: { type?: string; reason?: string };
			rejection?: { reason?: string; detail?: string };
			failure?: { reason?: string };
			complaint?: { type?: string };
		};
		metadata?: { eventTimestamp?: string };
	};
	const kind = /message\.(delivered|deferred|bounced|failed|rejected|complained)$/.exec(type ?? '')?.[1];
	if (!kind || !payload?.messageId) return false;
	const providerMessageIdentifier = payload.messageId.replace(/^<|>$/g, '');
	const message = await context.database
		.prepare('SELECT identifier, delivery_status FROM mail_messages WHERE provider_message_id = ?1 OR message_id = ?1 LIMIT 1')
		.bind(providerMessageIdentifier)
		.first<{ identifier: string; delivery_status: string | null }>();
	const detail =
		payload.delivery?.smtpResponse ?? payload.bounce?.reason ?? payload.rejection?.detail ?? payload.failure?.reason ?? payload.complaint?.type ?? null;
	const occurred = metadata?.eventTimestamp ?? currentTime(context).toISOString();
	const received = currentTime(context).toISOString();
	const statements = [
		context.database
			.prepare(
				`INSERT INTO mail_delivery_events (identifier, message_identifier, provider_message_id, recipient, event_type, detail, occurred_at, received_at)
				 VALUES (?, ?, ?, ?, ?, ?, ?, ?)`
			)
			.bind(crypto.randomUUID(), message?.identifier ?? null, providerMessageIdentifier, payload.recipient?.toLowerCase() ?? null, kind, detail, occurred, received)
	];
	// A later, weaker event (a delay after delivery) does not replace a stronger one.
	if (message && deliveryOrder.indexOf(kind) >= deliveryOrder.indexOf(message.delivery_status ?? 'deferred')) {
		statements.push(
			context.database
				.prepare('UPDATE mail_messages SET delivery_status = ?, delivery_detail = ?, delivery_at = ? WHERE identifier = ?')
				.bind(kind, detail, occurred, message.identifier)
		);
	}
	await context.database.batch(statements);
	if (payload.recipient && ((kind === 'bounced' && payload.bounce?.type !== 'soft') || kind === 'complained')) {
		await suppress(context, payload.recipient, kind === 'complained' ? 'complaint' : 'hard-bounce', { source: 'Cloudflare Email Service', note: detail });
	}
	return true;
}

// ---------------------------------------------------------------------------
// Acknowledgments
// ---------------------------------------------------------------------------

/** Records the recipient's use of the visible "let us know you got this" link. */
export async function acknowledge(context: MailContext, messageIdentifier: string): Promise<boolean> {
	const at = currentTime(context).toISOString();
	const row = await context.database
		.prepare(`SELECT thread_identifier FROM mail_messages WHERE identifier = ? AND direction = 'out'`)
		.bind(messageIdentifier)
		.first<{ thread_identifier: string }>();
	if (!row) return false;
	await context.database.batch([
		context.database.prepare('UPDATE mail_messages SET acknowledged_at = COALESCE(acknowledged_at, ?) WHERE identifier = ?').bind(at, messageIdentifier),
		context.database
			.prepare(`UPDATE mail_threads SET remind_at = NULL, remind_set_at = NULL, unread = 1, updated_at = ? WHERE identifier = ?`)
			.bind(at, row.thread_identifier),
		actionStatement(context, { personIdentifier: null, action: 'The recipient said they got the message', threadIdentifier: row.thread_identifier })
	]);
	return true;
}


// See https://svelte.dev/docs/kit/types#app.d.ts
import type { D1Database, DurableObjectNamespace, Fetcher, R2Bucket, RateLimit } from '@cloudflare/workers-types/index.ts';
import type { ActiveSession } from '#lib/server/accounts.ts';
import type { SignedInAccount } from '#lib/server/contributor-profiles.ts';
import type { EmailSendBinding } from '#lib/server/mail/carriers.ts';
import type { SignInEmailBinding } from '#lib/server/sign-in-email.ts';
import type { UpdateEmailBinding } from '#lib/server/following-email.ts';
import type { SignedInPerson } from '#lib/server/people.ts';

declare global {
	namespace App {
		interface Error {
			/**
			 * The reference of a reported problem, such as P-4F7K-92QD, shown on
			 * the error page so a reader's report can be matched to the log
			 * (src/lib/server/report.ts, site/ERRORS.md).
			 */
			reference?: string;
		}
		interface Locals {
			/** The signed-in person, set by src/hooks.server.ts on pages the Worker renders. */
			person: SignedInPerson | undefined;
			/**
			 * Whoever is signed in, with or without workspace access. Set on the
			 * workspace and profile pages (src/lib/server/accounts.ts).
			 */
			account: SignedInAccount | undefined;
			/** The current session, for changing a password or signing out. */
			session: ActiveSession | undefined;
			/** Why a permission check refused this request, for the activity log (src/hooks.server.ts). */
			refused: string | undefined;
			/**
			 * A session that has passed the first step of sign-in but not yet the
			 * second (src/lib/server/two-step.ts). It reaches only /sign-in/two-step.
			 */
			waitingSession: ActiveSession | undefined;
			/**
			 * Set when the person's role needs two-step sign-in and they have not
			 * set it up: the workspace stays closed until they do
			 * (src/lib/server/workspace.ts, requirePerson).
			 */
			twoStepNeeded: boolean;
		}
		// interface PageData {}
		// interface PageState {}
	}

	/**
	 * Bindings and variables in wrangler.jsonc, and settings made in the
	 * Cloudflare dashboard (decision record 0006). Settings are optional here
	 * because the site still builds and serves its public pages without them.
	 */
	interface WorkerEnvironment {
		database: D1Database;
		sourceDocuments: R2Bucket;
		/** The project inbox's private bucket (site/MAIL.md, "Storage"). */
		mailFiles?: R2Bucket;
		/** The built site's own files, set by @sveltejs/adapter-cloudflare (the ZIP downloads read the copy lists from it). */
		ASSETS?: { fetch(request: Request | string): Promise<Response> };
		/** The source library's cases and nation law (src/lib/server/source-library.ts, decision record 0051). */
		sourceLibraryCases?: D1Database;
		/** The source library's federal law and agency decisions (src/lib/server/source-library.ts, decision record 0051). */
		sourceLibraryFederalLaw?: D1Database;
		/** The source library's congressional documents (src/lib/server/source-library.ts, decision record 0051). */
		sourceLibraryCongress?: D1Database;
		/** The source library's serial set to serial 2499, american state papers (src/lib/server/source-library.ts, decision record 0051). */
		sourceLibrarySerialSetEarly?: D1Database;
		/** The source library's serial set from serial 2500, commissioner reports (src/lib/server/source-library.ts, decision record 0051). */
		sourceLibrarySerialSetLate?: D1Database;
		/** The source library's floor debate to 1979 (src/lib/server/source-library.ts, decision record 0051). */
		sourceLibraryFloorDebateEarly?: D1Database;
		/** The source library's floor debate from 1980 (src/lib/server/source-library.ts, decision record 0051). */
		sourceLibraryFloorDebateLate?: D1Database;
		requestFormLimit?: RateLimit;
		workspaceChangeLimit?: RateLimit;
		signInLimit?: RateLimit;
		signInNetworkLimit?: RateLimit;
		/** Files one account can start sending in a minute (src/routes/uploads/pieces). */
		uploadLimit?: RateLimit;
		/** Problems one network address's browsers can report in a minute (src/routes/problems, site/ERRORS.md). */
		problemReportLimit?: RateLimit;
		/** The live editing rooms, one per essay, in the tribal-law-project-live Worker (src/lib/server/live-editing.ts). */
		essayRooms?: DurableObjectNamespace;
		/** The virus scanner's desk, in tribal-law-project-scanner (src/lib/server/scanner-wake.ts). */
		scanDesks?: DurableObjectNamespace;
		/** The Wayback Worker, tribal-law-project-wayback, for its progress (src/lib/server/wayback.ts). */
		waybackWorker?: Fetcher;
		/** Cloudflare Email Service, for sign-in codes (src/lib/server/sign-in-email.ts). */
		signInEmail?: SignInEmailBinding;
		/** The address sign-in codes come from, on a domain onboarded in Email Service. */
		SIGN_IN_EMAIL_FROM?: string;
		/** Cloudflare Email Service, for summaries of followed pages (src/lib/server/following-email.ts). */
		updateEmail?: UpdateEmailBinding;
		/** The address summaries come from. Empty until the project has a domain, which keeps the emails off. */
		UPDATE_EMAIL_FROM?: string;
		/** The site's public address, for links in emails, such as https://example.org. */
		SITE_ADDRESS?: string;
		/**
		 * Secret: a Workers Builds deploy hook for this Worker. Publishing site
		 * text calls it, so the site rebuilds with the new words (docs/site-text.md).
		 */
		SITE_REBUILD_HOOK_URL?: string;
		/** The first lead author's email address (site/COLLABORATION.md, "First sign-in"). */
		LEAD_AUTHOR_EMAIL?: string;
		/** Cloudflare Email Service, for replies from the project inbox (site/MAIL.md). */
		projectEmail?: EmailSendBinding;
		/** The project's mail domain, such as example.org; empty while email is off (site/MAIL.md, "Switching email on"). */
		MAIL_DOMAIN?: string;
		/** Where the "new mail" notice goes, if anywhere. Not one of the project's own addresses. */
		/** The sender's name on mail from the project. */
		MAIL_SENDER_NAME?: string;
		/** Secret: signs unsubscribe and acknowledgment links. Set as a Secret in the dashboard. */
		MAIL_SIGNING_KEY?: string;
		/** Which service carries outreach: "smtp" (src/lib/server/mail/carriers.ts). Empty while outreach is off. */
		OUTREACH_CARRIER?: string;
		/** The address outreach comes from, on the outreach mail service. */
		OUTREACH_FROM?: string;
		/** Where replies to outreach should go, normally an address in the project inbox. */
		OUTREACH_REPLY_TO?: string;
		OUTREACH_SMTP_HOST?: string;
		/** 465 (TLS from the start, the default) or 587 (STARTTLS). */
		OUTREACH_SMTP_PORT?: string;
		/** The SMTP user name; the From address when empty. */
		OUTREACH_SMTP_USERNAME?: string;
		/** Secret: the mailbox's app password. Set as a Secret in the dashboard. */
		OUTREACH_SMTP_PASSWORD?: string;
		/**
		 * The secret key every password hash also goes through
		 * (src/lib/server/sign-in-secrets.ts, passwordHash). A Secret in the
		 * Cloudflare dashboard, at least 32 random characters, never in GitHub.
		 * Once set it must never be removed or changed, or passwords made with
		 * it stop working.
		 */
		PASSWORD_KEY?: string;
		/**
		 * Cloudflare Turnstile, the "are you a person?" check on public forms
		 * (src/lib/server/turnstile.ts). The site key and host names are in
		 * wrangler.jsonc; the secret key is a Secret in the dashboard. The check
		 * is on only when the site key and the secret are both set.
		 */
		TURNSTILE_SITE_KEY?: string;
		TURNSTILE_SECRET_KEY?: string;
		TURNSTILE_HOSTNAMES?: string;
		/**
		 * Google and Microsoft sign-in (src/lib/server/outside-sign-in.ts). Each
		 * client identifier is public, in wrangler.jsonc; each client secret is
		 * a Secret in the dashboard. A provider is on only when both are set.
		 */
		GOOGLE_CLIENT_ID?: string;
		GOOGLE_CLIENT_SECRET?: string;
		MICROSOFT_CLIENT_ID?: string;
		MICROSOFT_CLIENT_SECRET?: string;
		/**
		 * Printed copies (docs/book-orders.md). Ordering stays off unless
		 * BOOK_ORDERS is "test" (Stripe test keys and Lulu's sandbox only) or
		 * "live"; the keys and secrets are set in the Cloudflare dashboard.
		 */
		BOOK_ORDERS?: string;
		/** Where Lulu sends questions about a print job: the project's own address, never the reader's. */
		BOOK_ORDERS_CONTACT_EMAIL?: string;
		/** Added to each copy's price, in cents, toward copies sent to nations. */
		BOOK_MARGIN_CENTS?: string;
		/** Signs the links Lulu uses to download a book's files. */
		BOOK_FILE_LINK_SECRET?: string;
		/** "sandbox" or "production". */
		LULU_ENVIRONMENT?: string;
		LULU_CLIENT_KEY?: string;
		LULU_CLIENT_SECRET?: string;
		STRIPE_SECRET_KEY?: string;
		STRIPE_WEBHOOK_SECRET?: string;
		/**
		 * Sponsor gifts (docs/sponsorship.md). Off unless SPONSOR_GIFTS is
		 * "test" (a Stripe test key only) or "live" (a live key, and
		 * SPONSOR_GIFTS_RECEIVER naming who receives the money).
		 */
		SPONSOR_GIFTS?: string;
		/** The signing secret of the Stripe webhook endpoint at /sponsorship/payment-webhook. */
		STRIPE_SPONSOR_WEBHOOK_SECRET?: string;
		/** Who receives sponsors' gifts, as the gift form names them. */
		SPONSOR_GIFTS_RECEIVER?: string;
		/**
		 * The events video room on Cloudflare RealtimeKit (site/COLLABORATION.md,
		 * "The video room"). The room stays off until all three are set, as
		 * Secrets in the dashboard so a deploy never clears them: the Cloudflare
		 * account's id, the RealtimeKit app's id, and an API token with the
		 * Realtime permission.
		 */
		VIDEO_ROOM_ACCOUNT?: string;
		VIDEO_ROOM_APPLICATION?: string;
		VIDEO_ROOM_TOKEN?: string;
	}
}

declare module 'virtual:design-tokens.css';

export {};

<script lang="ts">
	// The two columns the workspace's mail pages share (the inbox,
	// design/email-inbox, and outreach, design/outreach-redesign): a left
	// column of views, lists and tools beside the page. On a phone the views
	// are a row of chips that scroll sideways above the page, the left column
	// folds away under a summary, and the main action (Write, New batch) is a
	// floating button. The layouts fill it with snippets; the chips, the
	// left column's lists and its section heads take the class names below.
	import type { Snippet } from 'svelte';
	import ChevronDown from '@lucide/svelte/icons/chevron-down';
	import Pencil from '@lucide/svelte/icons/pencil';

	let {
		open = $bindable(true),
		chipsLabel,
		foldLabel,
		navLabel,
		writeHref,
		writeLabel,
		chips,
		nav,
		children
	}: {
		/** Whether the left column is unfolded on a phone. */
		open?: boolean;
		/** The accessible names of the chips' and the left column's navigation. */
		chipsLabel: string;
		navLabel: string;
		/** The summary that folds the left column on a phone. */
		foldLabel: string;
		/** The floating button on a phone, on the list pages only. */
		writeHref?: string;
		writeLabel: string;
		/** The chips' <li> items. */
		chips: Snippet;
		/** The left column: a .compose button, .nav-list lists, .section-head headings, .empty notes and a .nav-list.tools list. */
		nav: Snippet;
		children: Snippet;
	} = $props();
</script>

<div class="mail">
	<nav class="view-chips" aria-label={chipsLabel}>
		<ul>
			{@render chips()}
		</ul>
	</nav>
	<details class="mail-nav" bind:open>
		<summary><ChevronDown size={18} aria-hidden="true" class="fold" />{foldLabel}</summary>
		<nav aria-label={navLabel}>
			{@render nav()}
		</nav>
	</details>

	<div class="mail-main">
		{@render children()}
	</div>
	{#if writeHref}
		<a class="button write" href={writeHref}><Pencil size={18} aria-hidden="true" /> {writeLabel}</a>
	{/if}
</div>

<style>
	.mail {
		display: grid;
		/* One column on a phone, no wider than the screen however long the row of chips is. */
		grid-template-columns: minmax(0, 1fr);
		gap: var(--space-5);
		align-items: start;
	}
	.mail-nav > summary {
		font-weight: var(--font-weight-semibold);
		min-height: var(--layout-target-minimum);
		display: flex;
		align-items: center;
		gap: var(--space-2);
		cursor: pointer;
		list-style: none;
	}
	.mail-nav > summary::-webkit-details-marker {
		display: none;
	}
	.mail-nav:not([open]) > summary :global(.fold) {
		transform: rotate(-90deg);
	}
	/* Phones: the views as chips that scroll sideways, and Write as a floating button (design/email-inbox, 4-phone). */
	.view-chips ul {
		display: flex;
		gap: var(--space-2);
		margin: 0;
		padding: 0 0 var(--space-1);
		list-style: none;
		overflow-x: auto;
		scrollbar-width: none;
	}
	.view-chips :global(a) {
		display: inline-flex;
		align-items: center;
		gap: var(--space-1);
		min-height: var(--layout-target-minimum);
		padding: 0 var(--space-3);
		border: 1px solid var(--color-control-border);
		border-radius: 999px;
		color: var(--color-ink);
		text-decoration: none;
		white-space: nowrap;
	}
	.view-chips :global(a[aria-current='page']) {
		background: var(--color-band);
		border-color: var(--color-band);
		color: var(--color-band-text);
		font-weight: var(--font-weight-semibold);
	}
	.view-chips :global(.chip-count) {
		font-variant-numeric: tabular-nums;
	}
	.write {
		position: fixed;
		right: var(--space-4);
		bottom: var(--space-4);
		z-index: 5;
		gap: var(--space-2);
		border-radius: 999px;
		padding-inline: var(--space-5);
		box-shadow: 0 var(--space-1) var(--space-3) color-mix(in srgb, var(--color-ink) 30%, transparent);
	}
	@media (max-width: 49.99rem) {
		.mail {
			gap: var(--space-3);
		}
		.mail-nav :global(.compose),
		.mail-nav :global(.nav-list.views) {
			display: none;
		}
		/* Room under the last row for the floating button. */
		.mail-main {
			padding-bottom: calc(var(--layout-target-minimum) + var(--space-5));
		}
	}
	@media (min-width: 50rem) {
		.mail {
			grid-template-columns: 15rem minmax(0, 1fr);
		}
		.view-chips,
		.write {
			display: none;
		}
		.mail-nav {
			grid-column: 1;
			grid-row: 1;
			position: sticky;
			top: var(--space-4);
		}
		.mail-main {
			grid-column: 2;
			grid-row: 1;
		}
		.mail-nav > summary {
			display: none;
		}
	}
	.mail-nav :global(.compose) {
		width: 100%;
		justify-content: center;
		gap: var(--space-2);
		margin-bottom: var(--space-4);
		border-radius: 999px;
		box-shadow: 0 1px 3px color-mix(in srgb, var(--color-ink) 20%, transparent);
	}
	.mail-nav :global(.nav-list) {
		list-style: none;
		margin: 0 0 var(--space-3);
		padding: 0;
	}
	.mail-nav :global(.nav-list a) {
		display: flex;
		align-items: center;
		gap: var(--space-3);
		min-height: 2.5rem;
		padding: 0 var(--space-3) 0 var(--space-2);
		border-radius: 0 999px 999px 0;
		color: var(--color-ink);
		text-decoration: none;
	}
	.mail-nav :global(.nav-list a:hover) {
		background: var(--color-surface);
	}
	.mail-nav :global(.nav-list a[aria-current='page']) {
		background: color-mix(in srgb, var(--color-link) 16%, transparent);
		font-weight: var(--font-weight-semibold);
		box-shadow: inset 3px 0 0 var(--color-link);
	}
	.mail-nav :global(.nav-list svg) {
		flex: none;
		color: var(--color-ink-muted);
	}
	.mail-nav :global(.nav-list a[aria-current='page'] svg) {
		color: var(--color-link);
	}
	.mail-nav :global(.name) {
		flex: 1;
		min-width: 0;
		overflow: hidden;
		text-overflow: ellipsis;
		white-space: nowrap;
	}
	.mail-nav :global(.section-head) {
		display: flex;
		align-items: center;
		justify-content: space-between;
		margin: var(--space-4) 0 var(--space-1);
		padding-left: var(--space-2);
	}
	.mail-nav :global(.section-head h2) {
		margin: 0;
		font-size: var(--font-size-small);
		font-weight: var(--font-weight-semibold);
		color: var(--color-ink-muted);
		text-transform: uppercase;
		letter-spacing: 0.06em;
	}
	.mail-nav :global(.empty) {
		padding-left: var(--space-2);
		margin: 0 0 var(--space-3);
	}
	.mail-nav :global(.tools) {
		border-top: 1px solid var(--color-line);
		padding-top: var(--space-3);
		margin-top: var(--space-4);
	}
	.mail-main {
		min-width: 0;
	}
	.mail-main > :global(.notice:first-child) {
		margin-top: 0;
	}
</style>

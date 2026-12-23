<!--
	@component
	A code's outline in the side column (Trevor chose on Nov. 27, 2026,
	design/title-25-navigation, option A): a box to find a section, then the
	chapter's subchapters and parts, which fold, and its sections, the one
	being read marked. Every name is shown whole, wrapping onto more lines
	("we should be able to fully read the name in the left sidebar"). Runs of
	sections no longer in force read as one quieter row. Nested rows step in
	as the side column's other nested lists do (PR 575).

	Its first row, "All chapters", opens the level above in the column the way
	a file list opens the folder above, styled as one more row (Trevor chose on
	Dec. 3, 2026, design/left-nav-title-25/file-row): the title's chapters,
	the one being read marked; choosing it opens its sections again, and any
	other chapter opens that chapter's page.
-->
<script lang="ts">
	import { tick } from 'svelte';
	import ChevronRight from '@lucide/svelte/icons/chevron-right';
	import CornerLeftUp from '@lucide/svelte/icons/corner-left-up';
	import Search from '@lucide/svelte/icons/search';
	import type { CodeTree, CodeTreeItem } from '#lib/code-outline.ts';

	let { tree, idSuffix }: { tree: CodeTree; idSuffix: string } = $props();
	let list: HTMLUListElement | undefined = $state();
	/** Showing the level above, such as the title's chapters, in place of the outline. */
	let showingUp = $state(false);
	/** Title 25's chapter rows end with an arrow into the chapter; a state code's, some of which leave the site, do not. */
	const drill = $derived(tree.up?.drill !== false);
	const countTitle = $derived(tree.up?.drill === false ? 'Indian law sections' : 'Sections in force');

	// A new page opens on its own outline.
	$effect(() => {
		void tree;
		showingUp = false;
	});

	/** Switches level and puts the keyboard on the row it came from: the chapter being read going up, the row that goes up coming back. */
	function switchLevel(up: boolean) {
		showingUp = up;
		tick().then(() => {
			const row = list?.querySelector<HTMLElement>(up ? '.here' : 'button.entry');
			if (!row) return;
			// The box that scrolls the column: the wide column's own, or the phone sheet's.
			let column = row.parentElement;
			while (column && !(column.scrollHeight > column.clientHeight && /auto|scroll/.test(getComputedStyle(column).overflowY))) column = column.parentElement;
			if (column) column.scrollTop += row.getBoundingClientRect().top - column.getBoundingClientRect().top - column.clientHeight / 3;
			row.focus({ preventScroll: Boolean(column) });
		});
	}

	// With every name shown whole, a long chapter can push the section being read below the column's fold: bring it into view in the column, not the page.
	$effect(() => {
		const current = list?.querySelector<HTMLElement>('[aria-current="page"]');
		const column = list?.closest<HTMLElement>('.sidebar-wide');
		if (!current || !column || column.scrollHeight <= column.clientHeight) return;
		const offset = current.getBoundingClientRect().top - column.getBoundingClientRect().top;
		if (offset > column.clientHeight * 0.75) column.scrollTop += offset - column.clientHeight / 3;
	});
</script>

{#snippet row(item: CodeTreeItem)}
	{#if item.children}
		<details class="group" open={item.open}>
			<summary>
				<ChevronRight size={14} aria-hidden="true" class="caret" />
				<span class="name"><span class="number">{item.number}{item.label ? '.' : ''}</span> {item.label}</span>
				{#if item.count}<span class="count" title={countTitle}>{item.count}</span>{/if}
			</summary>
			<ul>
				{#each item.children as child, index (index)}<li>{@render row(child)}</li>{/each}
			</ul>
		</details>
	{:else}
		<!-- The section being read is named but not linked, as in the rest of the side column (Trevor, Nov. 27, 2026). -->
		{#if item.current}
			<span class="entry" class:gone={item.gone} aria-current="page">
				<span class="number">{item.number}</span>
				<span class="name">{item.label}{#if item.count}<span class="count inline" title={countTitle}>{item.count}</span>{/if}</span>
			</span>
		{:else if item.external}
			<!-- A section with no page here (a state statute that is not Indian law) opens on the official site. -->
			<a class="entry external" class:gone={item.gone} href={item.link} target="_blank" rel="noopener noreferrer" aria-describedby="new-tab-note">
				<span class="number">{item.number}</span>
				<span class="name">{item.label}</span>
			</a>
		{:else}
			<a class="entry" class:gone={item.gone} href={item.link}>
				<span class="number">{item.number}</span>
				<span class="name">{item.label}{#if item.count}<span class="count inline" title={countTitle}>{item.count}</span>{/if}</span>
			</a>
		{/if}
	{/if}
{/snippet}

<!-- The level above: its groups fold, and the row holding the page being read opens the outline again. -->
{#snippet upRow(item: CodeTreeItem)}
	{#if item.children}
		<details class="group" open={item.open}>
			<summary>
				<ChevronRight size={14} aria-hidden="true" class="caret" />
				<span class="name"><span class="number">{item.number}{item.label ? '.' : ''}</span> {item.label}</span>
				{#if item.count}<span class="count" title={countTitle}>{item.count}</span>{/if}
			</summary>
			<ul>
				{#each item.children as child, index (index)}<li>{@render upRow(child)}</li>{/each}
			</ul>
		</details>
	{:else if item.current}
		<button type="button" class="entry here" class:gone={item.gone} onclick={() => switchLevel(false)}>
			<span class="number">{item.number}</span>
			<span class="name">{item.label}{#if item.count}<span class="count inline" title={countTitle}>{item.count}</span>{/if}</span>
			{#if drill}<ChevronRight size={14} aria-hidden="true" class="drill" />{/if}
		</button>
	{:else if item.external}
		<a class="entry external" class:gone={item.gone} href={item.link} target="_blank" rel="noopener noreferrer" aria-describedby="new-tab-note">
			<span class="number">{item.number}</span>
			<span class="name">{item.label}</span>
		</a>
	{:else}
		<a class="entry" class:gone={item.gone} href={item.link}>
			<span class="number">{item.number}</span>
			<span class="name">{item.label}{#if item.count}<span class="count inline" title={countTitle}>{item.count}</span>{/if}</span>
			{#if drill}<ChevronRight size={14} aria-hidden="true" class="drill" />{/if}
		</a>
	{/if}
{/snippet}

{#if showingUp && tree.up}
	<p class="level-title">{tree.up.title}</p>
{/if}
<form class="find" action={tree.find.link} method="get" role="search">
	<label class="visually-hidden" for="code-find-{idSuffix}">{tree.find.label}</label>
	<Search size={16} aria-hidden="true" />
	<input id="code-find-{idSuffix}" name="find" type="search" placeholder={tree.find.label} autocomplete="off" />
</form>
{#if showingUp && tree.up}
	<ul class="code-outline level-up" bind:this={list}>
		{#each tree.up.items as item, index (index)}<li>{@render upRow(item)}</li>{/each}
	</ul>
{:else}
	<ul class="code-outline" class:flow={tree.flow} bind:this={list}>
		{#if tree.up}
			<li>
				<button type="button" class="entry" onclick={() => switchLevel(true)}>
					<span class="number up"><CornerLeftUp size={16} aria-hidden="true" /></span>
					<span class="name">{tree.up.label}</span>
				</button>
			</li>
		{/if}
		{#each tree.items as item, index (index)}<li>{@render row(item)}</li>{/each}
	</ul>
{/if}

<style>
	.find {
		display: flex;
		align-items: center;
		gap: 0.5rem;
		margin: 0.25rem 0 0.9rem;
		padding: 0 0.6rem;
		border: 1px solid var(--color-control-border);
		border-radius: 8px;
		background: var(--color-surface-raised);
		color: var(--color-ink-muted);
	}

	/* The box is the field: the input fills its height, 2.25rem, which is still a comfortable target. */
	.find input[type='search'] {
		flex: 1;
		min-width: 0;
		border: 0;
		padding: 0;
		min-height: 2.25rem;
		background: transparent;
		color: var(--color-ink);
		font: inherit;
		font-size: 0.95rem;
		line-height: 1.4;
	}

	.find input[type='search']:focus {
		outline: none;
	}

	.find:focus-within {
		outline: 3px solid var(--color-focus-ring);
	}

	.code-outline,
	.code-outline ul {
		list-style: none;
		margin: 0;
		padding: 0;
		font-size: 0.9rem;
		line-height: 1.35;
	}

	/* Each level steps in 1.25rem, with a guide line from the parent's caret (PR 575). */
	.code-outline ul {
		margin-left: 0.55rem;
		padding-left: 0.7rem;
		border-left: 1px solid var(--color-line);
	}

	.entry,
	summary {
		display: flex;
		align-items: baseline;
		gap: 0.4rem;
		padding: 0.3rem 0.5rem;
		border-radius: 6px;
		color: var(--color-ink);
		text-decoration: none;
	}

	summary {
		cursor: pointer;
		font-weight: 600;
		list-style: none;
	}

	summary::-webkit-details-marker {
		display: none;
	}

	summary :global(.caret) {
		flex: none;
		align-self: center;
		color: var(--color-ink-muted);
		transition: transform var(--motion-duration-short);
	}

	details[open] > summary :global(.caret) {
		transform: rotate(90deg);
	}

	.entry:hover,
	summary:hover {
		background: var(--color-surface);
	}

	.number {
		flex: none;
		color: var(--color-ink-muted);
		font-variant-numeric: tabular-nums;
	}

	.entry .number {
		min-width: 3.4rem;
	}

	.name {
		flex: 1;
		min-width: 0;
		overflow-wrap: break-word;
	}

	summary .number {
		color: inherit;
	}

	.count {
		flex: none;
		border: 1px solid var(--color-line);
		border-radius: 999px;
		padding: 0 0.4rem;
		color: var(--color-ink-muted);
		font-size: 0.75rem;
		font-weight: 400;
	}

	/* A row's count sits after its name, as on a state code's chapter. */
	.count.inline {
		display: inline-block;
		margin-left: 0.35rem;
		vertical-align: 1px;
	}

	/* A long number ("§ 25.25.101") reads with its name as one line that wraps under the number. */
	.code-outline.flow .entry:not(button) {
		display: block;
		padding-left: 2.1rem;
		text-indent: -1.6rem;
	}

	.code-outline.flow .entry:not(button) .number {
		margin-right: 0.45rem;
	}

	.code-outline.flow .entry:not(button) .number,
	.code-outline.flow .entry:not(button) .name {
		text-indent: 0;
	}

	/* A row that opens the official site reads quieter than a page here; its arrow is the site's mark for a link that leaves it (a.external). */
	.entry.external .number,
	.entry.external .name {
		color: var(--color-ink-muted);
	}

	.entry.gone .name {
		color: var(--color-ink-muted);
		font-style: italic;
	}

	/* The level's name heads the column while it is open, in place of the chapter's (the side column's own heading, .local-title). */
	.level-title {
		margin: 0 0 var(--space-2);
		color: var(--color-ink);
		font-size: 1.15rem;
		font-weight: var(--font-weight-bold);
		line-height: 1.3;
	}

	:global(.local-column:has(.level-title) > .local-head) {
		display: none;
	}

	/* A row that switches level is a button that reads as one more row. */
	button.entry {
		width: 100%;
		border: 0;
		background: none;
		font: inherit;
		text-align: left;
		cursor: pointer;
	}

	.number.up {
		display: inline-flex;
		align-self: center;
	}

	.entry :global(.drill) {
		flex: none;
		align-self: center;
		color: var(--color-ink-muted);
	}

	.entry[aria-current='page'],
	.entry.here {
		background: var(--color-surface);
		box-shadow: inset 3px 0 0 var(--color-action);
		font-weight: 600;
	}

	.entry[aria-current='page'] .number,
	.entry.here .number {
		color: var(--color-ink);
	}
</style>

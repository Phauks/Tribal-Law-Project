<!--
	@component
	The key above a Supreme Court table with vote tags (VoteTag.svelte): each
	side's mark and name on one line that wraps.
-->
<script lang="ts">
	import { voteSideLabels } from '#lib/vote-side.ts';
	import VoteSideMark from './VoteSideMark.svelte';
</script>

<ul class="vote-key" aria-label="Key">
	{#each Object.entries(voteSideLabels) as [side, label] (side)}
		<li>
			{#if side === 'none'}<VoteSideMark side="none" /><VoteSideMark side="unknown" />{:else}<VoteSideMark side={side as keyof typeof voteSideLabels} />{/if}{label}
		</li>
	{/each}
</ul>

<style>
	.vote-key {
		display: flex;
		flex-wrap: wrap;
		gap: var(--space-2) var(--space-4);
		margin: 0 0 var(--space-3);
		padding: 0;
		list-style: none;
		color: var(--color-ink-muted);
		font-size: var(--font-size-small);
	}

	.vote-key li {
		display: inline-flex;
		align-items: center;
		gap: var(--space-1);
	}
</style>

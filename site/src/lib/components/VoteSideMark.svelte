<!--
	@component
	The small mark for one side a Justice took (vote-side.ts), for the vote
	tags in the Supreme Court tables and their key: a dot for the majority and
	for a concurrence (in its own color), a cross for a dissent, a dot and a
	cross for a Justice who dissented in part, a dash for took no part and a
	dotted ring where the record does not say. The same shapes as the Justice
	timelines (VoteMark.svelte), so no reader needs the color.

	<VoteSideMark side="dissent" />
-->
<script lang="ts">
	import type { VoteSide } from '#lib/vote-side.ts';

	let { side }: { side: VoteSide } = $props();
</script>

{#if side !== 'other'}
	<svg class="vote-side-mark" width={side === 'partly' ? 26 : 14} height="14" viewBox="0 0 {side === 'partly' ? 26 : 14} 14" aria-hidden="true">
		{#if side === 'majority' || side === 'partly'}
			<circle class="majority" cx="7" cy="7" r="5" />
		{:else if side === 'concurring'}
			<circle class="concurring" cx="7" cy="7" r="5" />
		{:else if side === 'none'}
			<path class="none" d="M2.5 7H11.5" />
		{:else if side === 'unknown'}
			<circle class="unknown" cx="7" cy="7" r="4.2" />
		{/if}
		{#if side === 'dissent'}
			<path class="dissent" d="M2.8 2.8L11.2 11.2M11.2 2.8L2.8 11.2" />
		{:else if side === 'partly'}
			<path class="dissent" d="M14.8 2.8L23.2 11.2M23.2 2.8L14.8 11.2" />
		{/if}
	</svg>
{/if}

<style>
	.vote-side-mark {
		flex: none;
	}

	.majority {
		fill: var(--color-vote-majority);
	}

	.concurring {
		fill: var(--color-vote-concurring);
	}

	.dissent {
		fill: none;
		stroke: var(--color-vote-dissent);
		stroke-width: 2.6;
		stroke-linecap: round;
	}

	.none {
		stroke: var(--color-ink-muted);
		stroke-width: 2.4;
		stroke-linecap: round;
	}

	.unknown {
		fill: none;
		stroke: var(--color-ink-muted);
		stroke-width: 1.5;
		stroke-dasharray: 2 2;
	}

	@media (forced-colors: active) {
		.majority,
		.concurring {
			fill: CanvasText;
		}

		.dissent,
		.none,
		.unknown {
			stroke: CanvasText;
		}
	}
</style>

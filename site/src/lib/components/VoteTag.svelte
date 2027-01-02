<!--
	@component
	One Justice's opinion or vote in a Supreme Court table, as a tag tinted
	with the color of the side they took (vote-side.ts), with its mark before
	the words (Trevor chose tinted tags, Dec. 18, 2026; mockup
	design/justice-vote-colors). A written opinion is in bold. The words are
	the page's own: "Dissenting opinion", or a Justice's linked name.

	<VoteTag side="dissent" wrote>Dissenting opinion</VoteTag>
-->
<script lang="ts">
	import type { Snippet } from 'svelte';
	import type { VoteSide } from '#lib/vote-side.ts';
	import VoteSideMark from './VoteSideMark.svelte';

	let { side, wrote = false, children }: { side: VoteSide; wrote?: boolean; children: Snippet } = $props();
</script>

<span class="vote-tag side-{side}" class:wrote><VoteSideMark {side} /><span>{@render children()}</span></span>

<style>
	.vote-tag {
		--tag-color: var(--color-control-border);
		display: inline-flex;
		align-items: center;
		gap: var(--space-1);
		min-height: 1.5rem;
		padding: 1px var(--space-2);
		border: 1px solid color-mix(in srgb, var(--tag-color) 60%, transparent);
		border-radius: 0.75rem;
		background: color-mix(in srgb, var(--tag-color) 13%, var(--color-paper));
		font-size: var(--font-size-small);
		line-height: 1.5;
		vertical-align: middle;
	}

	.side-majority {
		--tag-color: var(--color-vote-majority);
	}

	.side-concurring {
		--tag-color: var(--color-vote-concurring);
	}

	.side-dissent {
		--tag-color: var(--color-vote-dissent);
	}

	/* Dissented in part: the majority's tint fading into the dissent's. */
	.side-partly {
		border-color: color-mix(in srgb, var(--color-vote-majority) 50%, var(--color-vote-dissent));
		background: linear-gradient(
			90deg,
			color-mix(in srgb, var(--color-vote-majority) 13%, var(--color-paper)),
			color-mix(in srgb, var(--color-vote-dissent) 13%, var(--color-paper))
		);
	}

	.side-none,
	.side-unknown,
	.side-other {
		border-color: var(--color-control-border);
		background: var(--color-surface);
	}

	.wrote {
		font-weight: var(--font-weight-semibold);
	}

	@media (forced-colors: active) {
		.vote-tag {
			border-color: CanvasText;
			background: Canvas;
		}
	}
</style>

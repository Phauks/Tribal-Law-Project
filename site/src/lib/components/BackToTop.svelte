<!--
	@component
	A round button back to the top of a long page, on phones and narrow
	windows, once the reader is two screens down (Trevor, Dec. 23, 2026,
	mockup long-page-new-phone.png in design/visitor-review: a nation's page
	can be 70,000 pixels tall on a phone). It stays out of the way of the
	player that an argument's page holds at the bottom of the screen.
-->
<script lang="ts">
	import ArrowUp from '@lucide/svelte/icons/arrow-up';
	import { motionReduced } from '#lib/motion.ts';

	let shown = $state(false);

	function measure(): void {
		shown = window.scrollY > window.innerHeight * 2;
	}

	function toTop(): void {
		window.scrollTo({ top: 0, behavior: motionReduced() ? 'auto' : 'smooth' });
		// The keyboard starts again from the top of the page too.
		document.getElementById('main-content')?.focus({ preventScroll: true });
	}
</script>

<svelte:window onscroll={measure} onresize={measure} />

{#if shown}
	<button type="button" class="back-to-top no-print" aria-label="Back to top" title="Back to top" onclick={toTop}><ArrowUp size={22} aria-hidden="true" /></button>
{/if}

<style>
	.back-to-top {
		position: fixed;
		right: 16px;
		bottom: 20px;
		z-index: 4;
		display: grid;
		place-items: center;
		width: 48px;
		height: 48px;
		padding: 0;
		border: 1px solid var(--color-control-border);
		border-radius: 50%;
		background: var(--color-paper);
		color: inherit;
		box-shadow: 0 2px 8px var(--color-menu-shadow);
		cursor: pointer;
	}

	:global(body:has(.ap-player)) .back-to-top {
		display: none;
	}

	@media (min-width: 64rem) {
		.back-to-top {
			display: none;
		}
	}
</style>

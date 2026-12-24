<!--
	@component
	The map of a map history page (Land Cessions, Indian Claims Commission Homelands, Reservations Over Time; mockups approved Dec. 3, 2026): the shared map, as wide as the page's column and nearly as tall as the window, with its controls floating on it, as on the Map and Removals pages. The page gives the tiled map and, once it is ready, the controls (MapExplorer.svelte).
-->
<script lang="ts">
	import type { Snippet } from 'svelte';

	let { ready, map, explorer }: { ready: boolean; map: Snippet; explorer: Snippet } = $props();
</script>

<div class="map-frame explorer-frame live-frame no-print" data-map-full-screen>
	<div class="map-drawing" class:tiled={ready}>
		<div class="tile-holder">
			{@render map()}
		</div>
	</div>
	{#if ready}
		<div class="explorer">
			{@render explorer()}
		</div>
	{/if}
</div>

<style>
	.map-frame {
		container: map-frame / inline-size;
		position: relative;
	}

	.live-frame {
		margin: var(--space-5) 0;
	}

	/* Without scripts there is no map; the table under it lists everything it draws. */
	:global(html:not([data-scripts='on'])) .live-frame {
		display: none;
	}

	@media screen {
		.map-frame.explorer-frame {
			height: clamp(28rem, calc(100vh - 12rem), 50rem);
			overflow: hidden;
			border: 1px solid var(--color-line);
			border-radius: var(--radius-panel);
			background: var(--color-surface);
		}

		.map-frame.explorer-frame:fullscreen {
			height: 100%;
			border: 0;
			border-radius: 0;
		}

		.explorer-frame .map-drawing {
			position: absolute;
			inset: 0;
			max-width: none;
		}

		.explorer-frame .map-drawing:not(.tiled) :global(.tile-map) {
			inset: 0;
		}

		.explorer-frame :global(.tile-holder) {
			height: 100%;
		}
	}

	.explorer {
		position: absolute;
		inset: 0;
		pointer-events: none;
	}

	/* The strip that holds the map's top controls lets clicks through to the map and to the Key button under it. */
	.explorer > :global(*:not(.explorer-top)) {
		pointer-events: auto;
	}

	@media screen and (max-width: 40rem) {
		.map-frame.explorer-frame {
			height: clamp(26rem, calc(100vh - 10rem), 40rem);
			margin-inline: calc(var(--space-4) * -1);
			border-inline: 0;
			border-radius: 0;
		}
	}

	/* On a phone the map's credits take up to four lines here (the history layer's source, the Newberry Library's borders, the stars and the base map), so the timeline sits clear of them rather than over them. */
	@container map-frame (max-width: 40rem) {
		.explorer :global(.explorer-timeline) {
			bottom: 5.25rem;
		}

		/* The map's buttons stand above the timeline (TileMap.svelte), so they move up with it. */
		.map-drawing :global(.tile-map.explorer .maplibregl-ctrl-top-right) {
			bottom: 13.5rem;
		}
	}
</style>

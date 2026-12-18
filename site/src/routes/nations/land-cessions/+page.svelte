<!--
	@component
	The Land Cessions page (Trevor approved the mockups on Dec. 3, 2026, design/map-history-pages, screens 1 to 3): the land Native nations ceded to the United States, as Charles C. Royce mapped it in 1899, on the site's one map with its controls floating on it (MapExplorer.svelte). No Layers button: the map draws the cessions alone. The timeline runs over the years cessions were made and rests on All years; choosing a cession goes to its year and opens the Map page's cession details. Under the map, every cession in a table, and References.
-->
<script lang="ts">
	import { onMount, tick } from 'svelte';
	import Breadcrumbs from '#lib/components/Breadcrumbs.svelte';
	import Collapsible from '#lib/components/Collapsible.svelte';
	import DataTable from '#lib/components/DataTable.svelte';
	import MapDetails from '#lib/components/MapDetails.svelte';
	import MapExplorer from '#lib/components/MapExplorer.svelte';
	import MapHistoryFrame from '#lib/components/MapHistoryFrame.svelte';
	import MapHistoryKey from '#lib/components/MapHistoryKey.svelte';
	import ReviewStatus from '#lib/components/ReviewStatus.svelte';
	import SourceList from '#lib/components/SourceList.svelte';
	import TileMap, { type TileMapFeature, type TileMapLayers } from '#lib/components/TileMap.svelte';
	import type { SearchableChoice } from '#lib/components/SearchableDropdown.svelte';
	import { cessionLines, cessionNeighbors, type CessionDetail } from '#lib/historic-map.ts';
	import type { MapDetails as MapDetailsType } from '#lib/map-details.ts';
	import { borderPanel } from '#lib/map-history.ts';
	import { sendProblem } from '#lib/problem-reports.ts';
	import { readableDate } from '#lib/readable-date.ts';
	import { nationVerification } from '#lib/review-status.ts';
	import type { TableColumn, TableRow } from '#lib/tables/table-definition.ts';
	import type { PageProps } from './$types';

	let { data }: PageProps = $props();

	const byRoyce = $derived(new Map(data.cessions.map((cession) => [cession.royce, cession])));
	const yearOf = (dates: string[]) => (dates[0] ? Number(dates[0].slice(0, 4)) : undefined);
	/** The timeline runs from the first cession to the last, as Royce's schedule does (mockup 1). */
	const first = $derived(data.cessionYears[0] ?? 1784);
	const last = $derived(data.cessionYears[data.cessionYears.length - 1] ?? 1893);

	let tileMap = $state<ReturnType<typeof TileMap>>();
	let tileMapReady = $state(false);
	let mapShape = $state<'flat' | 'globe'>('globe');
	// The map draws only the cessions (and, when the timeline turns them on, the borders of the year); the Map page's other layers stay off.
	let layers = $state<TileMapLayers>({ lands: false, states: false, offices: false, regions: false, borders: false, routes: false, homelands: false, reservations1909: false, scan1909: false });
	let cessions = $state(true);
	let colorBy = $state('');
	let statesColor = $state('');
	let baseMap = $state<'map' | 'satellite' | 'terrain' | 'topographic'>('map');
	/** The timeline's year; undefined is all years. */
	let year = $state<number | undefined>(undefined);

	/** The cessions' maps and details, fetched the first time a reader opens one (the Map page's own file). */
	let details = $state.raw<CessionDetail[] | undefined>();
	let loading: Promise<void> | undefined;
	function loadDetails(): Promise<void> {
		loading ??= fetch('/nations/map/land-cessions.json')
			.then((response) => {
				if (!response.ok) throw new Error(`land-cessions.json: ${response.status}`);
				return response.json() as Promise<CessionDetail[]>;
			})
			.then((body) => {
				details = body;
			})
			.catch((problem: unknown) => {
				sendProblem(problem, { code: 'land-cessions.details' });
				loading = undefined;
			});
		return loading;
	}

	let chosen = $state<string | undefined>(undefined);
	/** A state or territory of the year, chosen on the map while the borders are on. */
	let chosenBorder = $state<Extract<TileMapFeature, { kind: 'border' }> | undefined>();
	const chosenDetail = $derived(chosen ? details?.find((entry) => entry.royce === chosen) : undefined);
	const panel = $derived<MapDetailsType | undefined>(
		chosenDetail ? { kind: 'Land cession', title: `Royce cession ${chosenDetail.royce}`, lines: cessionLines(chosenDetail, data.volume), table: true } : chosenBorder ? borderPanel(chosenBorder, year) : undefined
	);

	/** Where the open cession stands among all of them, earliest first, for the arrows in its details (Trevor, Dec. 18, 2026). */
	const neighbors = $derived(chosen ? cessionNeighbors(data.cessions, chosen) : undefined);

	/** Opens a cession: its year on the timeline, without turning the borders on, and its details (mockup 1). The map draws it alone. */
	async function choose(royce: string, options: { show?: boolean } = {}): Promise<void> {
		const cession = byRoyce.get(royce);
		if (!cession) return;
		chosen = royce;
		chosenBorder = undefined;
		const at = yearOf(cession.dates);
		year = at !== undefined && at < last ? at : undefined;
		const search = new URLSearchParams(location.search);
		search.set('cession', royce);
		history.replaceState(history.state, '', `${location.pathname}?${search}`);
		await loadDetails();
		if (options.show) showOnMap(cession.bounds);
	}

	function close(): void {
		chosen = undefined;
		chosenBorder = undefined;
		const search = new URLSearchParams(location.search);
		search.delete('cession');
		history.replaceState(history.state, '', `${location.pathname}${search.size > 0 ? `?${search}` : ''}`);
	}

	// Back at All years the borders are off, so a state or territory chosen on them closes.
	$effect(() => {
		if (year === undefined && chosenBorder) chosenBorder = undefined;
	});

	onMount(() => {
		const named = new URLSearchParams(location.search).get('cession');
		if (named) void choose(named, { show: true });
	});

	/** An address that names a cession is read before the map is ready, so the map goes to it once it is. */
	let shownOnReady = false;
	$effect(() => {
		if (!tileMapReady || shownOnReady || !chosen) return;
		shownOnReady = true;
		const cession = byRoyce.get(chosen);
		if (cession) showOnMap(cession.bounds);
	});

	function showOnMap(bounds: [number, number, number, number]): void {
		const narrow = matchMedia('(max-width: 40rem)').matches;
		tileMap?.showBounds(bounds, narrow ? 24 : { top: 72, right: 360, bottom: 120, left: 24 });
	}

	/** What the search finds: each cession, by its number, its treaty, the names in Royce's schedule and the nations today. */
	const searchChoices = $derived<SearchableChoice<string>[]>(
		data.cessions.map((cession) => ({
			value: cession.royce,
			label: `Royce cession ${cession.royce}`,
			description: [cession.treaties[0]?.name ?? cession.schedule, cession.dates[0]?.slice(0, 4)].filter(Boolean).join(', '),
			keywords: [cession.schedule, ...cession.treaties.map((treaty) => treaty.name), ...cession.nations.map((nation) => nation.name), ...cession.otherNations]
		}))
	);

	const columns: TableColumn[] = [
		{ key: 'royce', header: 'Royce number', isRowHeader: true, sortable: true, searchable: true, custom: true },
		{ key: 'date', header: 'Date', sortable: true, custom: true },
		{ key: 'schedule', header: 'Ceded by', sortable: true, searchable: true },
		{ key: 'treaty', header: 'Treaty or act', sortable: true, searchable: true, custom: true },
		{ key: 'states', header: 'States', sortable: true, filterable: true },
		{ key: 'nations', header: 'Nations today', sortable: true, searchable: true, custom: true }
	];
	const rows = $derived<TableRow[]>(
		data.cessions.map((cession) => ({
			key: cession.royce,
			anchor: `cession-${cession.royce}`,
			cells: {
				royce: { text: cession.royce, sortValue: Number.parseFloat(cession.royce) || 0, href: `/nations/land-cessions?cession=${encodeURIComponent(cession.royce)}` },
				date: { text: cession.dates.map((date) => readableDate(date)).join('; '), sortValue: cession.dates[0] ?? '' },
				schedule: { text: cession.schedule.split('; ').join(', ') },
				treaty: { text: cession.treaties.length > 0 ? cession.treaties.map((treaty) => treaty.name).join('; ') : 'None Identified' },
				states: { text: cession.states.join(', '), values: cession.states },
				nations: { text: [...cession.nations.map((nation) => nation.name), ...cession.otherNations].join('; ') || 'None Identified', values: [...cession.nations.map((nation) => nation.name), ...cession.otherNations] }
			}
		}))
	);

	/** A Royce number in the table opens the cession on the map above, rather than loading the page again. */
	async function openFromTable(event: MouseEvent, royce: string): Promise<void> {
		if (event.metaKey || event.ctrlKey || event.shiftKey || event.button !== 0) return;
		event.preventDefault();
		await choose(royce, { show: true });
		await tick();
		document.querySelector('.live-frame')?.scrollIntoView({ behavior: 'smooth', block: 'start' });
	}
</script>

<svelte:head>
	<title>Land Cessions · Nations · Tribal Law Project</title>
	<meta name="description" content="Land Native nations ceded to the United States, {first} to {last}, as Charles C. Royce mapped it in 1899: every cession on the map, with its treaty and the nations today." />
</svelte:head>

<Breadcrumbs trail={[{ label: 'Nations', href: '/nations' }]} current="Land cessions" />

<div class="reading">
	<h1>Land Cessions</h1>
	<p class="lead">Land Native nations ceded to the United States, {first} to {last}, as Charles C. Royce mapped it in 1899.</p>
	<div class="status-badges">
		<ReviewStatus status={nationVerification(undefined)} description="Review by the nations:">
			<p><strong>Unverified.</strong> The nations named here have not reviewed this page yet.</p>
		</ReviewStatus>
	</div>
</div>

<MapHistoryFrame ready={tileMapReady}>
	{#snippet map()}
		<TileMap
			bind:this={tileMap}
			view="lands"
			label="Land ceded to the United States, {first} to {last}"
			bind:shape={mapShape}
			{year}
			bind:cessions
			cessionChosen={chosen}
			remembersCessions={false}
			oncession={(royce) => void choose(royce)}
			onfeature={(feature: TileMapFeature) => {
				if (feature.kind !== 'border') return;
				close();
				chosenBorder = feature;
			}}
			layerSwitches={layers}
			bind:baseMap
			onready={() => (tileMapReady = true)}
			onfail={() => (tileMapReady = false)}
		/>
	{/snippet}
	{#snippet explorer()}
		<MapExplorer
			bind:layers
			bind:cessions
			bind:colorBy
			colorChoices={[]}
			bind:statesColor
			statesColorChoices={[]}
			bind:baseMap
			bind:year
			{first}
			{last}
			marks={data.cessionYears}
			ticks={[first, 1800, 1825, 1850, 1875, last]}
			thinMarks={false}
			restLabel="All years"
			searchLabel="Find a nation or treaty"
			layerList={false}
			places={searchChoices}
			onplace={(royce) => void choose(royce, { show: true })}
			key={cessionKey}
			details={panel ? cessionDetails : undefined}
		/>
	{/snippet}
</MapHistoryFrame>

{#snippet cessionKey()}
	<MapHistoryKey cessions={{ year, chosen: chosenDetail?.royce }} borders={layers.borders && year !== undefined}>
		<p class="history-note">Shapes are Royce’s 1899 drawings, traced by the U.S. Forest Service.</p>
	</MapHistoryKey>
{/snippet}

{#snippet cessionDetails()}
	{#if panel}
		<MapDetails
			details={panel}
			back={{ label: 'Close', onclick: close }}
			steps={chosenDetail && neighbors
				? {
						position: `${neighbors.position.toLocaleString('en-US')} of ${neighbors.count.toLocaleString('en-US')}`,
						previous: neighbors.previous ? { label: `Royce cession ${neighbors.previous.royce}`, onclick: () => void choose(neighbors.previous!.royce, { show: true }) } : undefined,
						next: neighbors.next ? { label: `Royce cession ${neighbors.next.royce}`, onclick: () => void choose(neighbors.next!.royce, { show: true }) } : undefined
					}
				: undefined}
		/>
	{/if}
{/snippet}

<div class="history-below">
	<Collapsible heading="Cessions" identifier="cessions" count={data.cessions.length}>
		<DataTable identifier="land-cessions" label="Table: land cessions" title="" count={false} filters download="land-cessions" {columns} {rows} defaultSort={{ key: 'date', direction: 'ascending' }} {cell} />
	</Collapsible>
	<SourceList sources={data.sources} />
</div>

{#snippet cell(row: TableRow, column: TableColumn)}
	{@const cession = byRoyce.get(row.key)}
	{#if cession && column.key === 'royce'}
		<a href="/nations/land-cessions?cession={encodeURIComponent(cession.royce)}" onclick={(event) => void openFromTable(event, cession.royce)}>{cession.royce}</a>
	{:else if cession && column.key === 'date'}
		<span class="nowrap">{cession.dates[0] ? readableDate(cession.dates[0]) : 'None Identified'}</span>
		{#if cession.dates.length > 1}<span class="more">and {cession.dates.length - 1} later</span>{/if}
	{:else if cession && column.key === 'treaty'}
		{#if cession.treaties.length > 0}
			<span class="link-stack">{#each cession.treaties as treaty (treaty.key)}<a href="/laws/{treaty.key}">{treaty.name}</a>{/each}</span>
		{:else}
			None Identified
		{/if}
	{:else if cession && column.key === 'nations'}
		{@const names = [...cession.nations.map((nation) => ({ label: nation.name, href: `/nations/${nation.id}` })), ...cession.otherNations.map((name) => ({ label: name, href: undefined }))]}
		{#if names.length === 0}
			None Identified
		{:else}
			<span class="link-stack">
				{#each names.slice(0, 3) as name (name.label)}{#if name.href}<a href={name.href}>{name.label}</a>{:else}<span>{name.label}</span>{/if}{/each}
				{#if names.length > 3}<span class="more">and {names.length - 3} more</span>{/if}
			</span>
		{/if}
	{/if}
{/snippet}

<style>
	.lead {
		margin: var(--space-1) 0 var(--space-3);
		max-width: none;
	}

	.history-below {
		margin-top: var(--space-4);
	}

	.nowrap {
		white-space: nowrap;
	}

	.more {
		display: block;
		color: var(--color-ink-muted);
	}

	/* Several links in one cell, one to a line, each a full touch target (WCAG 2.2, 2.5.8). */
	.link-stack {
		display: flex;
		flex-direction: column;
		align-items: flex-start;
	}

	.link-stack > :global(*) {
		min-height: 1.5rem;
		line-height: 1.5rem;
	}
</style>

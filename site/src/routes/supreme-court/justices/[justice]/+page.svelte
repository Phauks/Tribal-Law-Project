<!--
	@component
	One Justice of the Supreme Court of the United States (Trevor, Nov. 24,
	2026: "sub-pages for each justice ... to show their relationship to cases
	and such", "want pictures"). A record page: the portrait and key facts At a
	glance, then the Justice's time on the Court with each case on this site
	marked, the cases with the Justice's vote and opinion, and the Justice's
	career, each fact with its source.
-->
<script lang="ts">
	import BenchChart from '#lib/components/BenchChart.svelte';
	import CitationMarks from '#lib/components/CitationMarks.svelte';
	import Collapsible from '#lib/components/Collapsible.svelte';
	import DataTable from '#lib/components/DataTable.svelte';
	import InfoPage from '#lib/components/InfoPage.svelte';
	import VoteKey from '#lib/components/VoteKey.svelte';
	import VoteTag from '#lib/components/VoteTag.svelte';
	import type { TableColumn, TableRow } from '#lib/tables/table-definition.ts';
	import type { PageProps } from './$types';

	let { data }: PageProps = $props();

	// The Justice's own opinion or vote stands next to the case, where it stays on screen beside Key facts, as a tag colored by the side taken (Trevor chose this on Dec. 18, 2026, design/justice-vote-colors/).
	const caseColumns: TableColumn[] = [
		{ key: 'name', header: 'Case', isRowHeader: true, sortable: true, custom: true },
		{ key: 'part', header: 'Opinion or vote', sortable: true, custom: true },
		{ key: 'decided', header: 'Decided', type: 'date', sortable: true },
		{ key: 'court', header: 'Court', sortable: true },
		{ key: 'vote', header: 'Vote', sortable: true }
	];

	const caseRows: TableRow[] = $derived(
		data.cases.map((item) => ({
			key: item.key,
			cells: {
				name: { text: `${item.name}, ${item.citation}`, href: item.link, sortValue: item.name },
				decided: { text: item.decidedText ?? '', sortValue: item.decided ?? '' },
				court: { text: item.court, href: item.courtLink },
				vote: { text: item.vote ?? '' },
				// Measured as tags, which do not break, so the column is wide enough for each on one line.
				part: { text: item.parts.map((part) => part.part).join('; '), values: item.parts.map((part) => part.part) }
			}
		}))
	);
	const caseByKey = $derived(new Map(data.cases.map((item) => [item.key, item])));
</script>

<svelte:head>
	<title>{data.name} · Supreme Court · Tribal Law Project</title>
	<meta name="description" content="{data.name}, {data.summary}: votes and opinions in the cases on this site." />
</svelte:head>

<InfoPage
	title={data.name}
	lead={data.summary}
	picture={data.portrait}
	glance={data.glance}
	sources={data.sources}
	trail={[
		{ label: 'Courts and cases', href: '/cases' },
		{ label: 'Supreme Court', href: '/supreme-court' }
	]}
>
	<Collapsible heading="On the Court" identifier="service">
		<BenchChart rows={data.rows} start={data.start} end={data.end} cases={data.chartCases} self={data.key} width={560} labelWidth={110} />
	</Collapsible>

	<Collapsible heading="Cases on this site" identifier="cases" count={data.cases.length}>
		{#if data.cases.length > 0}
			<DataTable
				identifier="cases-{data.key}"
				label="Table: cases on this site in which {data.name} took part"
				columns={caseColumns}
				rows={caseRows}
				rowName={['case', 'cases']}
				download="{data.key}-cases"
			>
				{#snippet legend()}<VoteKey />{/snippet}
				{#snippet cell(row, column)}
					{@const item = caseByKey.get(row.key)}
					{#if item && column.key === 'part'}
						{#each item.parts as part (part.part)}<VoteTag side={part.side} wrote={part.wrote}>{part.part}</VoteTag>{/each}
					{:else if item}{#if item.link}<a href={item.link}><i>{item.name}</i></a>{:else}<i>{item.name}</i>{/if}, {item.citation}{/if}
				{/snippet}
			</DataTable>
		{/if}
	</Collapsible>

	{#if data.career.length > 0}
		<Collapsible heading="Career" identifier="career">
			<ul class="career">
				{#each data.career as line, index (index)}
					<li><span class="years">{line.years}</span><span>{line.text}</span></li>
				{/each}
			</ul>
			<p class="small muted source-line">Source<CitationMarks marks={data.careerMarks} /></p>
		</Collapsible>
	{/if}
</InfoPage>

<style>
	/* One line each, with a thin rule between, as Key facts stacks values: no bullets (Trevor, Nov. 23, 2026). The years stand first, in their own column ("segment by year"). */
	.career {
		display: flow-root;
		padding: 0;
		list-style: none;
	}

	.career li {
		display: grid;
		grid-template-columns: 9rem 1fr;
		gap: var(--space-3);
		padding: var(--space-2) 0;
		border-bottom: 1px solid var(--color-line);
	}

	.years {
		font-weight: 700;
		font-variant-numeric: tabular-nums;
	}

	@media (max-width: 30rem) {
		.career li {
			grid-template-columns: 1fr;
			gap: var(--space-1);
		}
	}

	.source-line {
		margin-top: var(--space-2);
	}

</style>

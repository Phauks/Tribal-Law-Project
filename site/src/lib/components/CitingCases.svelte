<!--
	@component
	The cases whose opinions cite a law (src/lib/server/cases-citing-law.ts),
	in the "On this site" list of the law's page: the first few, and the rest
	behind a line that says how many (design/visitor-review, related-desktop.png).
-->
<script lang="ts">
	import type { CitingCases } from '#lib/server/cases-citing-law.ts';

	let { citing }: { citing: CitingCases } = $props();

	const shown = 5;
	// One case past the first few is shown rather than put behind a line of its own.
	const first = $derived(citing.cases.length <= shown + 1 ? citing.cases : citing.cases.slice(0, shown));
	const rest = $derived(citing.cases.slice(first.length));
	const notListed = $derived(citing.total - citing.cases.length);
	const counted = (number: number) => number.toLocaleString('en-US');
</script>

{#snippet row(citingCase: CitingCases['cases'][number])}
	<p><a href="/cases/{citingCase.key}"><cite>{citingCase.name}</cite>{#if citingCase.citation}, {citingCase.citation}{/if}</a>{#if citingCase.court}<span class="muted">&nbsp;› {citingCase.court}</span>{/if}</p>
{/snippet}

<div>
	<dt>Cases that cite it</dt>
	<dd>
		{#each first as citingCase (citingCase.key)}{@render row(citingCase)}{/each}
		{#if rest.length > 0}
			<details>
				<summary>{counted(citing.total - first.length)} more</summary>
				{#each rest as citingCase (citingCase.key)}{@render row(citingCase)}{/each}
				{#if notListed > 0}<p class="muted">{counted(notListed)} other cases on this site also cite it.</p>{/if}
			</details>
		{/if}
	</dd>
</div>

<style>
	dd p {
		margin: 0;
	}
</style>

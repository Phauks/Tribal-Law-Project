<!--
	@component
	"Cited by Tribal courts" on a case's page: each nation whose courts cite
	the case, with their opinions beside it, newest first (Trevor chose this
	over a table on Jan. 1, 2027, design/cited-by-tribal-courts/, A). A nation
	with more than six opinions shows five and a button for the rest; paper
	and a page without scripts have them all.

	Use:
	<CitedByTribalCourts list={data.citedByTribalCourts} />
-->
<script lang="ts">
	import { tick } from 'svelte';
	import ChevronDown from '@lucide/svelte/icons/chevron-down';
	import { citingOpinionCount, shownCount, type CitedByTribalCourts } from '#lib/cited-by-tribal-courts.ts';
	import Collapsible from './Collapsible.svelte';
	import CountBadge from './CountBadge.svelte';

	let { list }: { list: CitedByTribalCourts } = $props();
	const idOf = (group: CitedByTribalCourts['groups'][number]) => group.nations.map((nation) => nation.id).join();

	// The nations whose opinions a reader asked to see in full, of the list they were asked for in.
	// Raw, because plain $state would wrap the list and it would never equal the page's own.
	let opened = $state.raw<{ list: CitedByTribalCourts; groups: string[] }>();
	const shownInFull = (id: string) => opened?.list === list && opened.groups.includes(id);

	async function showAll(event: MouseEvent, id: string, from: number) {
		const rows = (event.currentTarget as HTMLElement).closest('dd');
		opened = { list, groups: [...(opened?.list === list ? opened.groups : []), id] };
		// The button is gone, so the keyboard goes on from the first opinion it showed.
		await tick();
		const opinion = rows?.querySelectorAll<HTMLElement>('.citing-opinion')[from];
		if (!opinion) return;
		// An opinion its nation lets the site only cite has no link, so the line itself takes the keyboard.
		opinion.tabIndex = -1;
		(opinion.querySelector('a') ?? opinion).focus();
	}
</script>

<Collapsible heading="Cited by Tribal courts" identifier="cited-by-tribal-courts" count={citingOpinionCount(list)}>
	<dl class="summary-list">
		{#each list.groups as group (idOf(group))}
			{@const total = group.opinions.length}
			{@const first = shownCount(total)}
			{@const cut = total > first && !shownInFull(idOf(group))}
			<div>
				<dt>
					{#each group.nations as nation, index (nation.id)}{#if index > 0}{', '}{/if}{#if nation.link}<a href={nation.link}>{nation.name}</a>{:else}{nation.name}{/if}{/each}
					{#if list.groups.length > 1}<CountBadge count={total} label={total === 1 ? 'opinion' : 'opinions'} />{/if}
				</dt>
				<dd>
					{#each group.opinions as opinion, index (opinion.printings[0].key)}
						<p class="citing-opinion" class:after-button={cut && index >= first}>
							{#if opinion.printings[0].link}<a href={opinion.printings[0].link}><i>{opinion.name}</i></a>{:else}<i>{opinion.name}</i>{/if}, {opinion.printings
								.map((printing) => printing.citation)
								.join(', ')} ({opinion.court}{' '}{opinion.decided.slice(0, 4)})
						</p>
					{/each}
					{#if cut}
						<p class="show-rest no-print needs-scripts">
							<button type="button" class="show-more-button" onclick={(event) => showAll(event, idOf(group), first)}><ChevronDown size={18} strokeWidth={2} aria-hidden="true" />Show all {total.toLocaleString('en-US')}</button>
						</p>
					{/if}
				</dd>
			</div>
		{/each}
	</dl>
	<p class="small muted">Opinions printed in the American Tribal Law Reporter or the Navajo Reporter, {list.years[0]} to {list.years[1]}.</p>
</Collapsible>

<style>
	dd p {
		margin: 0;
	}

	.citing-opinion + .citing-opinion {
		margin-top: 0.3rem;
	}

	.show-rest {
		margin-top: 0.6rem;
	}

	dt :global(.count-badge) {
		font-weight: 400;
	}

	/* The opinions the button stands for. Without scripts there is no button, and paper has no use for one, so both keep them all. */
	@media screen {
		:global(:root[data-scripts='on']) .after-button {
			display: none;
		}
	}
</style>

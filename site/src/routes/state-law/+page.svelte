<script lang="ts">
	// The State Law section's own page (Trevor chose a section of its own on Dec. 18, 2026): a card for each group of its menu, by who made the law, each with its years, as on the Federal Law page.
	import SectionHome from '#lib/components/SectionHome.svelte';
	import { sectionCardsOf } from '#lib/components/SectionCards.svelte';
	import { navigationSections } from '#lib/site-navigation.ts';
	import type { PageProps } from './$types';

	let { data }: PageProps = $props();
	const section = navigationSections.find((item) => item.key === 'state-law')!;
	const cards = $derived(
		sectionCardsOf(section, data.counts).map((card) => {
			const years = data.home.groupYears[card.title];
			return { ...card, line: years ? `${card.line}, ${years}.` : `${card.line}.` };
		})
	);
</script>

<svelte:head>
	<title>State law · Tribal Law Project</title>
	<meta name="description" content="The states’ statutes, regulations, Attorney General opinions and Indian affairs reports about Native nations and people." />
</svelte:head>

<SectionHome {section} {cards} lead="What the states have made about Native nations and people{data.home.years ? `, ${data.home.years},` : ''} by who made it." />

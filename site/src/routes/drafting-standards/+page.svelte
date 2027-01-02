<script lang="ts">
	// The drafting standards for the model code, with the Word document and the PDF of the same text.
	import Breadcrumbs from '#lib/components/Breadcrumbs.svelte';
	import FileDownload from '#lib/components/FileDownload.svelte';
	import { readableDate } from '#lib/readable-date.ts';
	import type { PageProps } from './$types';

	let { data }: PageProps = $props();
	const standards = $derived(data.standards);
	const files = $derived(
		['docx', 'pdf'].map((extension) => ({
			address: `/drafting-standards/drafting-standards-${standards.revised}.${extension}`,
			name: `drafting-standards-${standards.revised}.${extension}`
		}))
	);
	const kit = $derived(`drafting-standards-tests-${standards.revised}.zip`);
</script>

<svelte:head>
	<title>{standards.title} · Tribal Law Project</title>
	<meta name="description" content="The rules the model code, its comments, and its essays have to meet, with a test and a source for each." />
</svelte:head>

<Breadcrumbs trail={[{ label: 'Writing', href: '/writing' }]} current="Drafting standards" />

<div class="reading">
	<h1>{standards.title}</h1>
	<p class="lead">{standards.lead}</p>
	<p class="revision">
		<span class="muted">By {standards.author}. Revised <time datetime={standards.revised}>{readableDate(standards.revised)}</time></span>
		<FileDownload {files} label="Drafting Standards" />
	</p>

	{#each standards.sections as section (section.id)}
		<section aria-labelledby={section.id}>
			<h2 id={section.id}>{section.title}</h2>
			{#each section.paragraphs as paragraph (paragraph)}<p>{paragraph}</p>{/each}
			{#if section.steps}
				<ol>
					{#each section.steps as step (step)}<li>{step}</li>{/each}
				</ol>
			{/if}
			{#if section.table}
				{@const [, ...labels] = section.table.columns}
				{#each section.table.rows as [question, ...answers] (question)}
					<h3>{question}</h3>
					<dl class="choice">
						{#each labels as label, index (label)}
							<div><dt>{label}</dt><dd>{answers[index]}</dd></div>
						{/each}
					</dl>
				{/each}
			{/if}
			{#each section.after ?? [] as paragraph (paragraph)}<p>{paragraph}</p>{/each}
			{#if section.id === 'checking'}
				<p><FileDownload files={[{ address: `/drafting-standards/${kit}`, name: kit }]} label="Drafting Standards test kit" text="Test kit" /></p>
			{/if}
		</section>
	{/each}

	{#each standards.parts as part (part.number)}
		<section class="part" aria-labelledby="part-{part.number}">
			<h2 id="part-{part.number}">{part.number}. {part.title}</h2>
			{#each part.rules as rule (rule.number)}
				<div class="rule">
					<span class="number" aria-hidden="true">{rule.number}</span>
					<div>
						<h3 id="rule-{rule.number.replace('.', '-')}"><span class="visually-hidden">{rule.number} </span>{rule.title}</h3>
						<p>{rule.rule}</p>
						{#if rule.avoid && rule.use}
							<dl class="examples">
								<div class="use"><dt>Use</dt><dd>{rule.use}</dd></div>
								<div class="avoid"><dt>Avoid</dt><dd>{#each rule.avoid.split('**') as words, index (index)}{#if index % 2}<strong>{words}</strong>{:else}{words}{/if}{/each}</dd></div>
							</dl>
						{/if}
						<p class="small muted">Test: {rule.test}. Source: {rule.source}.</p>
					</div>
				</div>
			{/each}
		</section>
	{/each}

	<section class="part" aria-labelledby="sample">
		<h2 id="sample">{standards.sample.title}</h2>
		<p>{standards.sample.introduction}</p>
		<div class="sample">
			{#each standards.sample.blocks as block (block.text)}
				{#if 'level' in block}
					<p class="unit" style:--level={block.level}><span>({block.label})</span> <span>{block.text}</span></p>
				{:else if block.kind === 'text'}
					<p>{block.text}</p>
				{:else if block.kind === 'heading'}
					<h3 id="sample-section">{block.text}</h3>
				{:else}
					<p class="label">{block.text}</p>
				{/if}
			{/each}
		</div>
	</section>

	<section aria-labelledby="references">
		<h2 id="references">References</h2>
		<dl class="references">
			{#each standards.sources as source (source.name)}
				<div>
					<dt>{source.name}</dt>
					<!-- eslint-disable-next-line svelte/no-at-html-tags -- escaped in src/lib/server/drafting-standards.ts -->
					<dd>{@html source.citation}</dd>
				</div>
			{/each}
		</dl>
	</section>
</div>

<style>
	.revision {
		display: flex;
		flex-wrap: wrap;
		align-items: center;
		gap: var(--space-2) var(--space-4);
	}

	/* A numbered part opens under a band of color, and each rule in it has a heading of its own beside its number, as in the Word document and the PDF. */
	.part > h2 {
		margin-top: var(--space-7);
		padding: var(--space-3) var(--space-4);
		background: var(--color-band);
		color: var(--color-band-text);
	}

	.rule {
		display: grid;
		grid-template-columns: 3rem 1fr;
		padding: var(--space-4) 0;
		border-bottom: 1px solid var(--color-line);
	}

	.rule :is(h3, p) {
		margin: 0;
	}

	.number,
	.rule h3 {
		color: var(--color-link);
		font-size: var(--font-size-large);
		font-weight: var(--font-weight-semibold);
		line-height: 1.5;
	}

	.rule h3 {
		margin-bottom: var(--space-1);
	}

	dl {
		margin: var(--space-2) 0;
	}

	dl > div {
		display: grid;
		grid-template-columns: 4.5rem 1fr;
		gap: var(--space-2);
	}

	dt {
		font-weight: var(--font-weight-semibold);
	}

	dd {
		margin: 0;
	}

	/* The two examples are striped (Trevor, Jan. 2, 2027), in the shades the Word document uses. */
	.examples > div {
		padding: var(--space-1) var(--space-3);
		background: var(--color-surface);
	}

	.examples > .use {
		background: var(--color-notice-background);
	}

	.choice > div {
		grid-template-columns: 7rem 1fr;
		padding: var(--space-1) 0;
	}

	.avoid dt {
		color: var(--color-action);
	}

	.use dt {
		color: var(--color-link);
	}

	.sample {
		padding: var(--space-3) var(--space-4);
		border: 1px solid var(--color-line);
	}

	.sample > h3 {
		margin-top: 0;
	}

	/* A subdivision starts a step further in for each level, and its later lines line up with its words (rule 10.7). */
	.unit {
		display: grid;
		grid-template-columns: 2.25rem 1fr;
		margin: 0 0 var(--space-2) calc((var(--level) - 1) * 2.25rem + 1rem);
	}

	.label {
		margin: var(--space-4) 0 var(--space-1);
		color: var(--color-link);
		font-weight: var(--font-weight-semibold);
	}

	.references > div {
		grid-template-columns: 11rem 1fr;
		padding: var(--space-2) 0;
	}

	@media (max-width: 40rem) {
		.rule {
			grid-template-columns: 2.5rem 1fr;
		}

		.references > div {
			grid-template-columns: 1fr;
			gap: 0;
		}
	}
</style>

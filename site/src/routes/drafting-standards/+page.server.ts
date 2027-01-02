import { draftingStandards } from '#lib/server/drafting-standards.ts';
import type { PageOutline } from '#lib/site-sections.ts';
import type { PageServerLoad } from './$types';

// The drafting standards, built ahead of time from content/drafting-standards/standards.yaml.
export const load: PageServerLoad = () => {
	const standards = draftingStandards();
	const outline: PageOutline = {
		title: 'Drafting Standards',
		items: [
			...standards.sections.map((section) => ({ label: section.title, link: `#${section.id}` })),
			...standards.parts.map((part) => ({
				number: String(part.number),
				label: part.title,
				link: `#part-${part.number}`,
				children: part.rules.map((rule) => ({ number: rule.number, label: rule.title, link: `#rule-${rule.number.replace('.', '-')}` }))
			})),
			{ label: 'References', link: '#references' }
		]
	};
	return { standards, outline };
};

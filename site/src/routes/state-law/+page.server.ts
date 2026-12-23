import { sectionYears } from '#lib/server/federal-home.ts';
import { navigationCounts } from '#lib/server/navigation-counts.ts';
import type { PageServerLoad } from './$types';

// The State Law section's own page: its menu's groups as picture cards (SectionCards.svelte), each link's count and each group's years.
export const load: PageServerLoad = () => ({ counts: navigationCounts(), home: sectionYears('state-law') });

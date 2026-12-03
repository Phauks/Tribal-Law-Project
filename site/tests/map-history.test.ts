import { describe, expect, it } from 'vitest';
import { landAreaPanel, nationPanel, reservation1909Panel } from '#lib/map-history.ts';
import { homelandsPage, landCessionsPage, reservationsOverTimePage } from '#lib/server/map-history.ts';

describe('the map history pages', () => {
	it('lists every land cession with its states and bounds', () => {
		const page = landCessionsPage();
		expect(page.cessions).toHaveLength(717);
		const navajo = page.cessions.find((cession) => cession.royce === '519');
		expect(navajo?.dates[0]).toBe('1868-06-01');
		expect(navajo?.states.length).toBeGreaterThan(0);
		for (const cession of page.cessions) expect(cession.bounds).toHaveLength(4);
		// Royce's volume and the Forest Service's tracing come first in the References, then the treaties.
		expect(page.sources.slice(0, 2).map((source) => source.key)).toEqual(['royce-1899-indian-land-cessions-in-the-united-states', 'forest-service-indian-land-cessions']);
		expect(page.sources.length).toBeGreaterThan(100);
	});

	it('lists the 176 Commission areas with the nations today and their decisions', () => {
		const { areas, sources } = homelandsPage();
		expect(areas).toHaveLength(176);
		const shoshone = areas.find((area) => area.area === 119);
		expect(shoshone?.named).toBe('Western Shoshone');
		expect(shoshone?.nations.map((nation) => nation.id)).toContain('te-moak-tribe-of-western-shoshone-indians-of-nevada');
		expect(shoshone?.bounds).toHaveLength(4);
		expect(areas.filter((area) => area.decisions > 0).length).toBeGreaterThan(100);
		expect(areas.find((area) => area.area === 118)?.note).toMatch(/California/);
		expect(sources[0].key).toBe('indian-land-areas-judicially-established-1978');
	});

	it('lists the 1909 map and every Census year, with the site’s copies', () => {
		const { censusYears, maps } = reservationsOverTimePage();
		expect(censusYears[0]).toBe(1990);
		expect(maps).toHaveLength(1 + censusYears.length);
		expect(maps[0].year).toBe(1909);
		expect(maps[0].copies[0]).toEqual({ label: 'Original', href: 'https://catalog.archives.gov/id/655555952' });
		for (const map of maps.slice(1)) expect(map.madeBy).toBe('Census Bureau');
	});

	it('opens a land area held by one nation as that nation', () => {
		const rows = [
			{ anchor: 'land-area-0010', name: 'Navajo Nation Reservation', kindLabel: 'Federal reservation', nations: [{ id: 'navajo-nation', name: 'Navajo Nation' }] },
			{ anchor: 'land-area-0020', name: 'Shared area', kindLabel: 'Federal reservation', nations: [{ id: 'one', name: 'One' }, { id: 'two', name: 'Two' }] }
		];
		expect(landAreaPanel('land-area-0010', rows)).toEqual(nationPanel({ id: 'navajo-nation', name: 'Navajo Nation' }, [{ label: 'Federal reservation', value: 'Navajo Nation Reservation' }]));
		expect(landAreaPanel('land-area-0020', rows)?.lines[0].links).toHaveLength(2);
		expect(landAreaPanel('/nations/two', rows)?.title).toBe('Two');
		expect(landAreaPanel('land-area-9999', rows)).toBeUndefined();
	});

	it('shows a 1909 reservation as the Map page does', () => {
		const panel = reservation1909Panel(
			{ kind: 'reservation1909', n: 1, id: 'oia-1909-001', name: 'Moqui', status: 'Reservation', nations: ['hopi-tribe-of-arizona'], label: true, neighbors: ['Navajo'], placed: true, panel: '', note: '', review: '', surveyed: false, boundary: '' },
			(id) => (id === 'hopi-tribe-of-arizona' ? 'Hopi Tribe of Arizona' : undefined)
		);
		expect(panel.kind).toBe('Reservation, 1909 map');
		expect(panel.lines.map((line) => line.label)).toEqual(['As printed', 'Nation today', 'Line', 'Line with Navajo', 'Review', 'Source']);
		expect(panel.lines[1].links?.[0].label).toBe('Hopi Tribe of Arizona');
	});
});

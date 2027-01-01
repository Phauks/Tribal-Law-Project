-- Gives the source watch's first runs their starting day, Nov. 26, 2026, when the watch was set up (docs/source-watch.md, "Change detection").
-- Without a starting day, the Federal Register watchers look back 14 days and the eCFR watcher only notes where it stands, so what was published since the watch was set up would be missed.
-- A watcher that already has a cursor keeps it.
INSERT OR IGNORE INTO watch_cursors (watcher, cursor, updated_at) VALUES
	('federal-register', '2026-11-26', '2026-12-24T00:00:00.000Z'),
	('federal-register-search', '2026-11-26', '2026-12-24T00:00:00.000Z'),
	('ecfr', '{"25":"2026-11-26","42":"2026-11-26","43":"2026-11-26"}', '2026-12-24T00:00:00.000Z');

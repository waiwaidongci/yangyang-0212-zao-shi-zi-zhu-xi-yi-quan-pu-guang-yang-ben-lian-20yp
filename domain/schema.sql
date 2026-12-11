CREATE TABLE laundromats (
    site TEXT PRIMARY KEY,
    neighborhood TEXT NOT NULL,
    open_minute INTEGER NOT NULL CHECK(open_minute BETWEEN 0 AND 1439),
    close_minute INTEGER NOT NULL CHECK(close_minute BETWEEN 1 AND 1440),
    CHECK(close_minute>open_minute)
);
CREATE TABLE wash_offers (
    offer TEXT PRIMARY KEY,
    site TEXT NOT NULL REFERENCES laundromats(site),
    active INTEGER NOT NULL DEFAULT 1 CHECK(active IN (0,1)),
    live_revision INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE wash_offer_terms (
    offer TEXT NOT NULL REFERENCES wash_offers(offer),
    revision INTEGER NOT NULL CHECK(revision>=1),
    effective_at INTEGER NOT NULL,
    window_seconds INTEGER NOT NULL CHECK(window_seconds BETWEEN 30 AND 86400),
    late_seconds INTEGER NOT NULL CHECK(late_seconds BETWEEN 0 AND 7200),
    cents INTEGER NOT NULL CHECK(cents>0),
    PRIMARY KEY(offer,revision),
    UNIQUE(offer,effective_at)
);
CREATE INDEX wash_offer_terms_by_time ON wash_offer_terms(offer,effective_at DESC);
CREATE TABLE wash_stops (
    offer TEXT PRIMARY KEY REFERENCES wash_offers(offer),
    stopped_at INTEGER NOT NULL,
    reason TEXT NOT NULL
);

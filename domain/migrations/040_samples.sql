CREATE TABLE wash_freezes (
    snapshot TEXT PRIMARY KEY,
    offer TEXT NOT NULL REFERENCES wash_offers(offer),
    asof INTEGER NOT NULL CHECK(asof>=1),
    observed_end INTEGER NOT NULL,
    digest TEXT NOT NULL,
    entries INTEGER NOT NULL,
    UNIQUE(offer,asof)
);
CREATE TABLE wash_sample_rows (
    snapshot TEXT NOT NULL REFERENCES wash_freezes(snapshot),
    impression TEXT NOT NULL REFERENCES coupon_impressions(impression),
    terms_revision INTEGER NOT NULL,
    exposure_at INTEGER NOT NULL,
    channel TEXT NOT NULL,
    state TEXT NOT NULL,
    feature_sampled INTEGER,
    feature_revision INTEGER,
    queue_size INTEGER,
    wait_minutes INTEGER,
    observed_conversion INTEGER NOT NULL CHECK(observed_conversion IN (0,1)),
    receipt TEXT REFERENCES wash_redemptions(receipt),
    PRIMARY KEY(snapshot,impression)
);
CREATE INDEX wash_samples_label ON wash_sample_rows(snapshot,observed_conversion,feature_revision);

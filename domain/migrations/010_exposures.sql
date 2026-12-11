CREATE TABLE coupon_impressions (
    impression TEXT PRIMARY KEY,
    offer TEXT NOT NULL,
    revision INTEGER NOT NULL,
    visitor TEXT NOT NULL,
    channel TEXT NOT NULL CHECK(channel IN ('kiosk','app','receipt')),
    happened_at INTEGER NOT NULL,
    observed_at INTEGER NOT NULL CHECK(observed_at>=happened_at),
    minute_of_day INTEGER NOT NULL CHECK(minute_of_day BETWEEN 0 AND 1439),
    status TEXT NOT NULL CHECK(status IN ('serve','blocked')),
    UNIQUE(offer,visitor,channel,happened_at),
    FOREIGN KEY(offer,revision) REFERENCES wash_offer_terms(offer,revision)
);
CREATE INDEX coupons_by_visitor ON coupon_impressions(visitor,happened_at DESC);
CREATE INDEX coupons_by_offer_clock ON coupon_impressions(offer,happened_at);
CREATE TABLE exposure_diagnostics (
    id INTEGER PRIMARY KEY,
    offer TEXT NOT NULL,
    received_at INTEGER NOT NULL,
    code TEXT NOT NULL CHECK(code IN ('offer_inactive','clock_outside_site','missing_terms','dirty_visitor'))
);
CREATE VIEW wash_channel_inflow AS
    SELECT offer,channel,count(*) AS served,max(observed_at) AS latest
    FROM coupon_impressions WHERE status='serve' GROUP BY offer,channel;

CREATE TABLE wash_redemptions (
    receipt TEXT PRIMARY KEY,
    impression TEXT NOT NULL REFERENCES coupon_impressions(impression),
    visitor TEXT NOT NULL,
    redeemed_at INTEGER NOT NULL,
    received_at INTEGER NOT NULL CHECK(received_at>=redeemed_at),
    cents INTEGER NOT NULL CHECK(cents>0)
);
CREATE INDEX wash_redemptions_by_impression ON wash_redemptions(impression,received_at);
CREATE TABLE wash_refunds (
    receipt TEXT PRIMARY KEY REFERENCES wash_redemptions(receipt),
    revoked_at INTEGER NOT NULL,
    received_at INTEGER NOT NULL CHECK(received_at>=revoked_at),
    reason TEXT NOT NULL
);
CREATE VIEW wash_receipt_status AS
    SELECT r.*,refund.received_at AS refunded_at
    FROM wash_redemptions r LEFT JOIN wash_refunds refund USING(receipt);

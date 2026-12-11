CREATE TABLE washer_telemetry (
    site TEXT NOT NULL REFERENCES laundromats(site),
    device TEXT NOT NULL,
    sampled_at INTEGER NOT NULL,
    available_at INTEGER NOT NULL CHECK(available_at>=sampled_at),
    queue_size INTEGER,
    remaining_minutes INTEGER,
    quality TEXT NOT NULL CHECK(quality IN ('ok','invalid')),
    revision INTEGER NOT NULL CHECK(revision>=1),
    PRIMARY KEY(site,device,sampled_at)
);
CREATE INDEX washer_prior_observation ON washer_telemetry(site,device,sampled_at DESC,available_at);
CREATE TABLE washer_adjustments (
    site TEXT NOT NULL,
    device TEXT NOT NULL,
    sampled_at INTEGER NOT NULL,
    revision INTEGER NOT NULL CHECK(revision>=2),
    corrected_at INTEGER NOT NULL,
    queue_size INTEGER,
    remaining_minutes INTEGER,
    quality TEXT NOT NULL CHECK(quality IN ('ok','invalid')),
    PRIMARY KEY(site,device,sampled_at,revision),
    FOREIGN KEY(site,device,sampled_at) REFERENCES washer_telemetry(site,device,sampled_at)
);
CREATE INDEX washer_corrections_asof ON washer_adjustments(site,device,sampled_at,corrected_at DESC);

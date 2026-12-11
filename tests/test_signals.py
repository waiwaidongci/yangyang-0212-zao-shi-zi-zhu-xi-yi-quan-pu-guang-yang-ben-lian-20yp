"""机器观测与特征对齐 business behavior."""
from tests.support import ServiceCase


class SignalsTests(ServiceCase):
    def test_delay_never_leaks_future_feature_into_exposure(self):
        response = self.call('impression-feature-view', {'impression': 'imp-a'})
        self.subset(
            response,
            {'features': {'state': 'ok', 'queued': 2, 'sampled': 95}},
        )

    def test_later_touch_uses_late_observation(self):
        response = self.call('impression-feature-view', {'impression': 'imp-b'})
        self.subset(
            response,
            {'features': {'state': 'ok', 'queued': 8, 'sampled': 100}},
        )

    def test_dirty_telemetry_is_retained_as_missing(self):
        self.call(
            'log-washer-signal',
            {'site': 'OAK',
             'sampled': 101,
             'available': 101,
             'queue': -5,
             'minutes': 14},
        )
        response = self.call('impression-feature-view', {'impression': 'imp-b'})
        self.subset(
            response,
            {'features': {'state': 'invalid',
                          'queued': None,
                          'wait_minutes': None}},
        )

    def test_correction_after_exposure_does_not_rewrite_features(self):
        self.call(
            'correct-washer-signal',
            {'site': 'OAK',
             'sampled': 95,
             'corrected': 110,
             'expected': 1,
             'queue': 12,
             'minutes': 30},
        )
        response = self.call('impression-feature-view', {'impression': 'imp-a'})
        self.subset(response, {'features': {'queued': 2, 'revision': 1}})

    def test_correction_available_in_time_changes_features(self):
        self.call(
            'correct-washer-signal',
            {'site': 'OAK',
             'sampled': 95,
             'corrected': 96,
             'expected': 1,
             'queue': 12,
             'minutes': 30},
        )
        response = self.call('impression-feature-view', {'impression': 'imp-a'})
        self.subset(response, {'features': {'queued': 12, 'revision': 2}})

    def test_stale_correction_revision_rejected(self):
        self.reject(
            'correct-washer-signal',
            {'site': 'OAK',
             'sampled': 95,
             'corrected': 102,
             'expected': 2,
             'queue': 12,
             'minutes': 30},
            409,
            'business_rule',
        )

    def test_correction_of_missing_signal_rejected(self):
        self.reject(
            'correct-washer-signal',
            {'site': 'OAK',
             'sampled': 80,
             'corrected': 102,
             'expected': 1,
             'queue': 12,
             'minutes': 30},
            404,
            'not_found',
        )

    def test_watch_signal_history_reports_late_samples(self):
        response = self.call(
            'washer-signal-history',
            {'site': 'OAK', 'start': 94, 'until': 102},
        )
        self.subset(
            response,
            {'available_in_interval': 1,
             'recorded': [{'sampled_at': 95},
                          {'sampled_at': 100, 'available_at': 103}]},
        )


"""触点与曝光归档 business behavior."""
from tests.support import ServiceCase


class ExposuresTests(ServiceCase):
    def test_exposure_hides_visitor_from_service_reply(self):
        response = self.call('view-impression', {'impression': 'imp-a'})
        self.subset(
            response,
            {'channel': 'kiosk', 'revision': 1, 'status': 'serve'},
        )

    def test_same_impression_twice_reuses_original_revision(self):
        response = self.call(
            'observe-wash-offer',
            {'impression': 'imp-a',
             'offer': 'evening',
             'visitor': 'vis-usa',
             'channel': 'kiosk',
             'happened': 100,
             'observed': 102,
             'minute': 1080},
        )
        self.subset(response, {'state': 'unchanged', 'revision': 1})

    def test_dirty_visitor_generates_diagnostic(self):
        response = self.call(
            'observe-wash-offer',
            {'impression': 'imp-c',
             'offer': 'evening',
             'visitor': ['oops'],
             'channel': 'kiosk',
             'happened': 110,
             'observed': 112,
             'minute': 1080},
        )
        self.subset(response, {'state': 'excluded', 'reason': 'dirty_visitor'})

    def test_shop_closed_excludes_impression(self):
        response = self.call(
            'observe-wash-offer',
            {'impression': 'imp-c',
             'offer': 'evening',
             'visitor': 'vis-utc',
             'channel': 'app',
             'happened': 120,
             'observed': 121,
             'minute': 1430},
        )
        self.subset(
            response,
            {'state': 'excluded', 'reason': 'clock_outside_site'},
        )

    def test_retirement_stops_new_impressions(self):
        self.call(
            'retire-wash-offer',
            {'offer': 'evening', 'at': 115, 'reason': 'end'},
        )
        response = self.call(
            'observe-wash-offer',
            {'impression': 'imp-c',
             'offer': 'evening',
             'visitor': 'vis-utc',
             'channel': 'app',
             'happened': 116,
             'observed': 121,
             'minute': 1100},
        )
        self.subset(response, {'state': 'excluded', 'reason': 'offer_inactive'})

    def test_out_of_order_import_preserves_offer_revision(self):
        self.call(
            'publish-wash-terms',
            {'offer': 'evening',
             'at': 125,
             'expected': 1,
             'window': 40,
             'late': 10,
             'cents': 100},
        )
        response = self.call(
            'observe-wash-offer',
            {'impression': 'imp-c',
             'offer': 'evening',
             'visitor': 'vis-utc',
             'channel': 'app',
             'happened': 116,
             'observed': 127,
             'minute': 1100},
        )
        self.subset(response, {'state': 'seen', 'revision': 1})

    def test_inflow_report_uses_ingest_time(self):
        response = self.call(
            'exposure-intake-health',
            {'offer': 'evening', 'start': 101, 'stop': 103},
        )
        self.subset(response, {'accepted': 1, 'channels': {'kiosk': 1}})

    def test_delay_report_excludes_not_yet_seen_touches(self):
        response = self.call(
            'exposure-latency',
            {'offer': 'evening', 'asof': 106, 'minimum_latency': 1},
        )
        self.subset(
            response,
            {'peak_delay': 2, 'slow_exposures': [{'impression': 'imp-a'}]},
        )


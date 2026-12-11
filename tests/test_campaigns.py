"""门店优惠版本 business behavior."""
from tests.support import ServiceCase


class CampaignsTests(ServiceCase):
    def test_preactivation_has_no_revision(self):
        response = self.call(
            'inspect-wash-offer',
            {'offer': 'evening', 'at': 89},
        )
        self.subset(response, {'status': 'scheduled', 'revision': None})

    def test_publish_rejects_stale_revision(self):
        self.reject(
            'publish-wash-terms',
            {'offer': 'evening',
             'at': 115,
             'expected': 0,
             'window': 40,
             'late': 10,
             'cents': 100},
            409,
            'business_rule',
        )

    def test_publish_must_advance_activation(self):
        self.reject(
            'publish-wash-terms',
            {'offer': 'evening',
             'at': 80,
             'expected': 1,
             'window': 40,
             'late': 10,
             'cents': 100},
            409,
            'business_rule',
        )

    def test_terms_kept_by_event_time(self):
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
            'inspect-wash-offer',
            {'offer': 'evening', 'at': 115},
        )
        self.subset(
            response,
            {'status': 'active', 'revision': 1, 'current_revision': 2},
        )

    def test_retired_offer_reports_cutoff(self):
        self.call(
            'retire-wash-offer',
            {'offer': 'evening',
             'at': 125,
             'reason': 'Summer coupons ended'},
        )
        response = self.call(
            'inspect-wash-offer',
            {'offer': 'evening', 'at': 125},
        )
        self.subset(
            response,
            {'status': 'retired', 'revision': 1, 'sunset': 125},
        )

    def test_invalid_operating_window(self):
        self.reject(
            'register-laundromat',
            {'site': 'RIDGE',
             'neighborhood': 'Wren Hill',
             'opens': 750,
             'closes': 700},
            409,
            'business_rule',
        )

    def test_operator_cannot_retire_offer(self):
        self.reject(
            'retire-wash-offer',
            {'offer': 'evening', 'at': 125, 'reason': 'Desk note'},
            403,
            'forbidden',
            'operator',
        )

    def test_terms_history_clips_to_actual_serving_interval(self):
        self.call(
            'publish-wash-terms',
            {'offer': 'evening',
             'at': 125,
             'expected': 1,
             'window': 40,
             'late': 10,
             'cents': 100},
        )
        self.call(
            'retire-wash-offer',
            {'offer': 'evening', 'at': 130, 'reason': 'end'},
        )
        response = self.call(
            'list-wash-term-windows',
            {'offer': 'evening', 'start': 120, 'stop': 150},
        )
        self.subset(
            response,
            {'intervals': [{'revision': 1,
                            'from': 120,
                            'until_exclusive': 125},
                           {'revision': 2,
                            'from': 125,
                            'until_exclusive': 130}]},
        )


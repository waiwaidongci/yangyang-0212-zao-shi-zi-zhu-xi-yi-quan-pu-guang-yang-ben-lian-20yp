"""核销与归因修订 business behavior."""
from tests.support import ServiceCase


class RedemptionsTests(ServiceCase):
    def test_recorded_redemption_invisible_until_received(self):
        response = self.call(
            'attribution-receipts',
            {'impression': 'imp-b', 'asof': 170},
        )
        self.subset(response, {'receipts': []})

    def test_late_redemption_becomes_visible(self):
        response = self.call(
            'attribution-receipts',
            {'impression': 'imp-b', 'asof': 178},
        )
        self.subset(response, {'receipts': [{'receipt': 'receipt-late'}]})

    def test_mismatched_amount_refuses_older_terms(self):
        self.reject(
            'redeem-wash-coupon',
            {'receipt': 'R2',
             'impression': 'imp-a',
             'visitor': 'vis-usa',
             'redeemed': 120,
             'received': 121,
             'cents': 35},
            409,
            'business_rule',
        )

    def test_receipt_must_be_in_conversion_window(self):
        self.reject(
            'redeem-wash-coupon',
            {'receipt': 'R2',
             'impression': 'imp-a',
             'visitor': 'vis-usa',
             'redeemed': 164,
             'received': 165,
             'cents': 200},
            409,
            'business_rule',
        )

    def test_implicit_attribution_uses_last_eligible_touch(self):
        response = self.call(
            'redeem-wash-coupon',
            {'receipt': 'R2',
             'offer': 'evening',
             'visitor': 'vis-usa',
             'redeemed': 120,
             'received': 125,
             'cents': 200},
        )
        self.subset(response, {'state': 'attributed', 'attributed_to': 'imp-b'})

    def test_revocation_respects_arrival_cutoff(self):
        self.call(
            'void-wash-redemption',
            {'receipt': 'receipt-late',
             'revoked': 164,
             'received': 181,
             'reason': 'duplicate kiosk charge'},
        )
        response = self.call(
            'attribution-receipts',
            {'impression': 'imp-b', 'asof': 181},
        )
        self.subset(response, {'receipts': []})

    def test_receipt_identity_cannot_move_to_earlier_touch(self):
        self.reject(
            'redeem-wash-coupon',
            {'receipt': 'receipt-late',
             'impression': 'imp-a',
             'visitor': 'vis-usa',
             'redeemed': 147,
             'received': 178,
             'cents': 200},
            409,
            'business_rule',
        )

    def test_audit_flags_late_reconciliations_after_delivery(self):
        response = self.call(
            'audit-wash-receipt',
            {'receipt': 'receipt-late', 'asof': 179},
        )
        self.subset(
            response,
            {'settlement_deadline': 165,
             'flags': ['offline_reconciliation']},
        )


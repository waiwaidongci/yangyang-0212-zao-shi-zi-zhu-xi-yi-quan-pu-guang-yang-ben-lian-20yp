"""成熟队列与样本快照 business behavior."""
from tests.support import ServiceCase


class SamplesTests(ServiceCase):
    def test_premature_cutoff_returns_no_row(self):
        response = self.call(
            'preview-wash-training-set',
            {'offer': 'evening', 'asof': 155},
        )
        self.subset(response, {'rows': [], 'pending': ['imp-a', 'imp-b']})

    def test_cutoff_marks_missing_late_receipt_negative(self):
        response = self.call(
            'preview-wash-training-set',
            {'offer': 'evening', 'asof': 166},
        )
        self.subset(
            response,
            {'rows': [{'impression': 'imp-a', 'observed_conversion': 0},
                      {'impression': 'imp-b', 'observed_conversion': 0}]},
        )

    def test_later_freeze_includes_late_receipt(self):
        response = self.call(
            'preview-wash-training-set',
            {'offer': 'evening', 'asof': 179},
        )
        self.subset(
            response,
            {'rows': [{'impression': 'imp-a', 'observed_conversion': 0},
                      {'impression': 'imp-b', 'observed_conversion': 1}]},
        )

    def test_freeze_with_no_mature_rows_refused(self):
        self.reject(
            'freeze-wash-training-set',
            {'snapshot': 'early', 'offer': 'evening', 'asof': 155},
            409,
            'business_rule',
        )

    def test_duplicate_freeze_cannot_be_repurposed(self):
        self.call(
            'freeze-wash-training-set',
            {'snapshot': 'close', 'offer': 'evening', 'asof': 166},
        )
        self.reject(
            'freeze-wash-training-set',
            {'snapshot': 'close', 'offer': 'evening', 'asof': 180},
            409,
            'business_rule',
        )

    def test_recorded_freeze_is_immutable_after_refund(self):
        self.call(
            'freeze-wash-training-set',
            {'snapshot': 'close', 'offer': 'evening', 'asof': 180},
        )
        self.call(
            'void-wash-redemption',
            {'receipt': 'receipt-late',
             'revoked': 165,
             'received': 181,
             'reason': 'duplicate charge'},
        )
        response = self.call('read-wash-snapshot', {'snapshot': 'close'})
        self.subset(
            response,
            {'asof': 180,
             'rows': [{'impression': 'imp-a', 'observed_conversion': 0},
                      {'impression': 'imp-b', 'observed_conversion': 1}]},
        )

    def test_compare_reveals_conversion_label_change(self):
        self.call(
            'freeze-wash-training-set',
            {'snapshot': 'early', 'offer': 'evening', 'asof': 166},
        )
        self.call(
            'freeze-wash-training-set',
            {'snapshot': 'late', 'offer': 'evening', 'asof': 180},
        )
        response = self.call(
            'compare-wash-snapshots',
            {'baseline': 'early', 'candidate': 'late'},
        )
        self.subset(
            response,
            {'additions': [],
             'label_changes': [{'impression': 'imp-b',
                                'observed_conversion': 1}]},
        )

    def test_coverage_keeps_channels_and_conversion_counts_separate(self):
        self.call(
            'freeze-wash-training-set',
            {'snapshot': 'close', 'offer': 'evening', 'asof': 180},
        )
        response = self.call('snapshot-feature-coverage', {'snapshot': 'close'})
        self.subset(
            response,
            {'signals': {'app': {'samples': 1, 'converted': 1},
                         'kiosk': {'samples': 1, 'converted': 0}}},
        )


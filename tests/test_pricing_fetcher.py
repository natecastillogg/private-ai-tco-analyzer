"""
Unit tests for engine/pricing_fetcher.py — cloud_provider_label.

The TCO comparison is Platform vs a public cloud, so it names the provider the spend
actually came from. Token-level economics keeps naming the model. These tests pin
that split so the two never drift back together.
"""

import pytest
from engine.pricing_fetcher import cloud_provider_label


def _svc(provider, monthly_usd):
    return {"provider": provider, "monthly_usd": monthly_usd, "service": "x"}


class TestNoSpend:

    def test_none_is_unnamed(self):
        assert cloud_provider_label(None) == "Public Cloud"

    def test_empty_list_is_unnamed(self):
        assert cloud_provider_label([]) == "Public Cloud"

    def test_only_other_provider_is_unnamed(self):
        # 'Other' is not a cloud name, so it cannot label the comparison.
        assert cloud_provider_label([_svc("Other", 5_000)]) == "Public Cloud"

    def test_zero_dollar_lines_are_unnamed(self):
        assert cloud_provider_label([_svc("AWS", 0)]) == "Public Cloud"


class TestSingleProvider:

    def test_single_provider_wins(self):
        assert cloud_provider_label([_svc("AWS", 40_000)]) == "AWS"

    def test_multiple_lines_same_provider(self):
        services = [_svc("Azure", 10_000), _svc("Azure", 25_000)]
        assert cloud_provider_label(services) == "Azure"

    def test_named_provider_beats_untagged_other(self):
        services = [_svc("GCP", 30_000), _svc("Other", 90_000)]
        assert cloud_provider_label(services) == "GCP"


class TestMultipleProviders:

    def test_dominant_provider_labels_the_comparison(self):
        # 95% AWS still reads as an AWS bill.
        services = [_svc("AWS", 95_000), _svc("Azure", 5_000)]
        assert cloud_provider_label(services) == "AWS"

    def test_exactly_at_threshold_is_dominant(self):
        services = [_svc("AWS", 80_000), _svc("Azure", 20_000)]
        assert cloud_provider_label(services) == "AWS"

    def test_genuinely_split_reports_mixed(self):
        services = [_svc("AWS", 50_000), _svc("Azure", 50_000)]
        assert cloud_provider_label(services) == "Cloud (mixed)"

    def test_just_below_threshold_reports_mixed(self):
        services = [_svc("AWS", 79_000), _svc("GCP", 21_000)]
        assert cloud_provider_label(services) == "Cloud (mixed)"

    def test_weighted_by_spend_not_line_count(self):
        # Azure has more line items but AWS carries the bill.
        services = [
            _svc("AWS", 90_000),
            _svc("Azure", 3_000),
            _svc("Azure", 3_000),
            _svc("Azure", 4_000),
        ]
        assert cloud_provider_label(services) == "AWS"


class TestMalformedInput:

    def test_missing_provider_key_treated_as_other(self):
        assert cloud_provider_label([{"monthly_usd": 1_000}]) == "Public Cloud"

    def test_none_provider_treated_as_other(self):
        assert cloud_provider_label([_svc(None, 1_000)]) == "Public Cloud"

    def test_missing_amount_defaults_to_zero(self):
        assert cloud_provider_label([{"provider": "AWS"}]) == "Public Cloud"

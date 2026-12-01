"""
Unit tests for engine/config_validator.py — Config Validator math.

Characterization + behavior tests for VRAM fit, model-instance counts,
fine-tuning capacity, and peak throughput extracted from the Config Validator
tab. Characterization tests re-implement the original inline arithmetic against
the real MODEL_VRAM_GB / PRECISION_SPECS catalogs and assert a match.
"""

import pytest

from engine.config_validator import (
    model_fit_table,
    finetune_table,
    peak_throughput,
)
from data.constants import MODEL_VRAM_GB, PRECISION_SPECS


# ── model_fit_table ──────────────────────────────────────────────────────────────

class TestModelFitTable:

    def test_matches_inline_formula_across_catalog(self):
        total_vram, single = 640, 141
        table = model_fit_table(total_vram, single, MODEL_VRAM_GB)
        assert list(table.keys()) == list(MODEL_VRAM_GB.keys())  # order preserved
        for size, vram in MODEL_VRAM_GB.items():
            mf = table[size]
            fp16, fp8, int4 = vram["fp16"], vram["fp8"], vram["int4"]
            assert mf.fp16_instances == (total_vram // fp16 if fp16 <= total_vram else None)
            assert mf.fp8_instances == (total_vram // fp8 if fp8 <= total_vram else None)
            assert mf.int4_instances == total_vram // int4
            assert mf.tensor_parallel_required == (fp16 > single)

    def test_none_when_model_does_not_fit(self):
        # 1 GB total VRAM: nothing fits at FP16
        table = model_fit_table(total_vram=1, single_gpu_vram=1, model_vram_gb=MODEL_VRAM_GB)
        assert all(mf.fp16_instances is None for mf in table.values())

    def test_instances_scale_with_vram(self):
        catalog = {"10B": {"fp16": 20, "fp8": 10, "int8": 10, "int4": 5}}
        small = model_fit_table(40, 80, catalog)["10B"]
        big = model_fit_table(80, 80, catalog)["10B"]
        assert small.fp16_instances == 2
        assert big.fp16_instances == 4
        assert big.int4_instances == 16

    def test_tensor_parallel_required_when_model_exceeds_single_gpu(self):
        catalog = {"big": {"fp16": 200, "fp8": 100, "int8": 100, "int4": 50}}
        mf = model_fit_table(total_vram=400, single_gpu_vram=141, model_vram_gb=catalog)["big"]
        assert mf.tensor_parallel_required is True
        assert mf.fp16_instances == 2

    def test_tensor_parallel_not_needed_when_model_fits_one_gpu(self):
        catalog = {"small": {"fp16": 80, "fp8": 40, "int8": 40, "int4": 20}}
        mf = model_fit_table(total_vram=400, single_gpu_vram=141, model_vram_gb=catalog)["small"]
        assert mf.tensor_parallel_required is False


# ── finetune_table ───────────────────────────────────────────────────────────────

class TestFineTuneTable:

    def test_matches_inline_formula(self):
        total_vram = 640
        table = finetune_table(total_vram, MODEL_VRAM_GB)
        for size, vram in MODEL_VRAM_GB.items():
            fp16 = vram["fp16"]
            ft_vram = fp16 * 3
            ff = table[size]
            assert ff.full_finetune_vram == ft_vram
            assert ff.can_finetune == (total_vram >= ft_vram)
            assert ff.can_infer_while_finetuning == (total_vram >= fp16 + ft_vram)

    def test_finetune_needs_3x_weights(self):
        catalog = {"m": {"fp16": 100, "fp8": 50, "int8": 50, "int4": 25}}
        # exactly 3× fits fine-tune but not inference+finetune (needs 4×)
        ff = finetune_table(total_vram=300, model_vram_gb=catalog)["m"]
        assert ff.full_finetune_vram == 300
        assert ff.can_finetune is True
        assert ff.can_infer_while_finetuning is False

    def test_infer_while_finetune_needs_4x(self):
        catalog = {"m": {"fp16": 100, "fp8": 50, "int8": 50, "int4": 25}}
        ff = finetune_table(total_vram=400, model_vram_gb=catalog)["m"]
        assert ff.can_infer_while_finetuning is True

    def test_cannot_finetune_when_insufficient(self):
        catalog = {"m": {"fp16": 100, "fp8": 50, "int8": 50, "int4": 25}}
        ff = finetune_table(total_vram=250, model_vram_gb=catalog)["m"]
        assert ff.can_finetune is False


# ── peak_throughput ──────────────────────────────────────────────────────────────

class TestPeakThroughput:

    def test_matches_inline_formula(self):
        base = 1600 * 8
        pt = peak_throughput(1600, 8, PRECISION_SPECS)
        assert pt.fp16_tps == int(base)
        assert pt.fp8_tps == int(base * PRECISION_SPECS["FP8"]["throughput_multiplier"])
        assert pt.int4_tps == int(base * PRECISION_SPECS["INT4 (AWQ)"]["throughput_multiplier"])

    def test_scales_with_gpu_count(self):
        one = peak_throughput(1000, 1, PRECISION_SPECS)
        four = peak_throughput(1000, 4, PRECISION_SPECS)
        assert four.fp16_tps == 4 * one.fp16_tps

    def test_fp8_and_int4_faster_than_fp16(self):
        pt = peak_throughput(1000, 4, PRECISION_SPECS)
        assert pt.fp8_tps >= pt.fp16_tps
        assert pt.int4_tps >= pt.fp16_tps

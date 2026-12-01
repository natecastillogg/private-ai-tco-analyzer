"""
engine/config_validator.py — Config Validator math, as pure functions.

The Config Validator tab (VRAM fit, model instances, fine-tuning capacity, peak
tokens/sec) was 100% UI-side in app.py and untested. This module holds that math
so it is tested and reusable; the tab now formats the display rows/emoji from
these structured results.

Pure functions. No Streamlit, no I/O.
"""

from typing import Dict, Optional

from pydantic import BaseModel, Field

from data.constants import MODEL_VRAM_GB, PRECISION_SPECS


class ModelFit(BaseModel):
    """How a model size fits into total VRAM at each precision."""
    size: str = Field(..., description="Model size label (e.g. '70B')")
    fp16_vram: float = Field(..., description="Weights VRAM at FP16 (GB)")
    fp8_vram: float = Field(..., description="Weights VRAM at FP8 (GB)")
    int8_vram: float = Field(..., description="Weights VRAM at INT8 (GB)")
    int4_vram: float = Field(..., description="Weights VRAM at INT4 (GB)")
    fp16_instances: Optional[int] = Field(None, description="Simultaneous FP16 instances that fit; None if one won't fit")
    fp8_instances: Optional[int] = Field(None, description="Simultaneous FP8 instances that fit; None if one won't fit")
    int4_instances: int = Field(..., description="Simultaneous INT4 instances that fit")
    tensor_parallel_required: bool = Field(..., description="True if one FP16 instance exceeds a single GPU's VRAM")


class FineTuneFit(BaseModel):
    """Full fine-tuning capacity for a model size at the given total VRAM."""
    size: str = Field(..., description="Model size label")
    full_finetune_vram: float = Field(..., description="VRAM for full fine-tune ≈ 3× FP16 weights (GB)")
    can_finetune: bool = Field(..., description="Total VRAM covers a full fine-tune")
    can_infer_while_finetuning: bool = Field(..., description="Total VRAM covers one inference instance + a full fine-tune")


class PeakThroughput(BaseModel):
    """Peak inference throughput (tokens/sec) at each precision."""
    fp16_tps: int = Field(..., description="Peak tokens/sec at FP16")
    fp8_tps: int = Field(..., description="Peak tokens/sec at FP8")
    int4_tps: int = Field(..., description="Peak tokens/sec at INT4 (AWQ)")


def _instances(total_vram: float, model_vram: float) -> Optional[int]:
    """Whole instances of a model that fit in total VRAM; None if not even one fits."""
    return int(total_vram // model_vram) if model_vram <= total_vram else None


def model_fit_table(
    total_vram: float,
    single_gpu_vram: float,
    model_vram_gb: Optional[dict] = None,
) -> Dict[str, ModelFit]:
    """VRAM-fit + instance counts per model size, keyed by size (insertion order preserved)."""
    catalog = model_vram_gb if model_vram_gb is not None else MODEL_VRAM_GB
    out: Dict[str, ModelFit] = {}
    for size, vram in catalog.items():
        fp16, fp8, int8, int4 = vram["fp16"], vram["fp8"], vram["int8"], vram["int4"]
        out[size] = ModelFit(
            size=size,
            fp16_vram=fp16,
            fp8_vram=fp8,
            int8_vram=int8,
            int4_vram=int4,
            fp16_instances=_instances(total_vram, fp16),
            fp8_instances=_instances(total_vram, fp8),
            int4_instances=int(total_vram // int4),
            tensor_parallel_required=fp16 > single_gpu_vram,
        )
    return out


def finetune_table(
    total_vram: float,
    model_vram_gb: Optional[dict] = None,
) -> Dict[str, FineTuneFit]:
    """Full-fine-tune capacity per model size, keyed by size."""
    catalog = model_vram_gb if model_vram_gb is not None else MODEL_VRAM_GB
    out: Dict[str, FineTuneFit] = {}
    for size, vram in catalog.items():
        fp16 = vram["fp16"]
        ft_vram = fp16 * 3
        out[size] = FineTuneFit(
            size=size,
            full_finetune_vram=ft_vram,
            can_finetune=total_vram >= ft_vram,
            can_infer_while_finetuning=total_vram >= (fp16 + ft_vram),
        )
    return out


def peak_throughput(
    tokens_per_sec_inference: float,
    gpu_count: int,
    precision_specs: Optional[dict] = None,
) -> PeakThroughput:
    """Peak tokens/sec at FP16 and the FP8 / INT4 multiples of it."""
    specs = precision_specs if precision_specs is not None else PRECISION_SPECS
    base = tokens_per_sec_inference * gpu_count
    return PeakThroughput(
        fp16_tps=int(base),
        fp8_tps=int(base * specs["FP8"]["throughput_multiplier"]),
        int4_tps=int(base * specs["INT4 (AWQ)"]["throughput_multiplier"]),
    )

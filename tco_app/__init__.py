"""Platform TCO Analyzer - Private AI Platform Total Cost of Ownership Calculator"""

__version__ = "1.0.0"
__author__ = "Nate Castillo"

from .engine import (
    PlatformPricingInputs,
    HyperscalerPricing,
    ChatbotInputs,
    DevWorkloadInputs,
    InfraInputs,
    TCOBaseline,
    SizingResult,
    TCOResult,
    calculate_gpu_requirements,
    calculate_tco,
    hyperscaler_pricing_for_model,
    cloud_provider_label,
)

__all__ = [
    "PlatformPricingInputs",
    "HyperscalerPricing",
    "ChatbotInputs",
    "DevWorkloadInputs",
    "InfraInputs",
    "TCOBaseline",
    "SizingResult",
    "TCOResult",
    "calculate_gpu_requirements",
    "calculate_tco",
    "hyperscaler_pricing_for_model",
    "cloud_provider_label",
]

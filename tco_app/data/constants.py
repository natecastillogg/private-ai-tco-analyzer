"""Hardware specs, configuration catalog, and model/precision metadata.

All pricing and cost-model assumptions live in data/pricing_assumptions.py
(re-exported below so existing imports keep working).
"""

# ── GPU SPECS (illustrative performance figures) ──
# RTX Pro 6000 Blackwell and H200 NVL only
GPU_SPECS = {
    "RTX Pro 6000 Blackwell": {
        "vram_gb": 96,
        "tdp_w": 300,
        "tokens_per_sec_inference": 650,
        "tflops_fp16": 210,    # FP16 dense TFLOPS
        "tflops_fp8": 420,     # FP8 Tensor Core TFLOPS (native Blackwell)
        # On-prem TTFT: GPU prefill only, no internet RTT, no shared-tenant queuing
        "ttft_ms_local": 80,
        "note": "Lower-cost inference configuration"
    },
    "H200 NVL": {
        "vram_gb": 141,
        "tdp_w": 600,
        "tokens_per_sec_inference": 1600,
        "tflops_fp16": 495,    # FP16 dense TFLOPS
        "tflops_fp8": 989,     # FP8 Tensor Core TFLOPS
        "ttft_ms_local": 55,
        "note": "Maximum training throughput configuration"
    }
}

# ── T-SHIRT CONFIGS ──
# Configuration shapes follow publicly available vendor product documentation
# (attested by the author; verify against current vendor specs before relying on them).
# NO pricing stored here — entered by user at runtime per actual quote
PLATFORM_CONFIGS = {
    "Developer Kit": {
        "gpu_type": "RTX Pro 6000 Blackwell",
        "gpu_count": 2,
        "total_vram_gb": 192,
        "storage_tb": 22,
        "worker_nodes": 1,
        "control_nodes": 1,
        "networking": "Customer-furnished (200Gb NICs)",
        "air_gapped": False,
        "expansion_supported": False,
        "subscription_years_options": [3, 5],
        "includes_install": False,
        "includes_advisory_days": 30,
        "workload_tiers": ["AI Inference", "RAG", "Developer/Prototyping"],
        "best_for": "Rapid prototyping and experimentation",
        "size_tier": "developer"
    },
    "Small Gen2 – 1 Node (4x RTX Pro 6000)": {
        "gpu_type": "RTX Pro 6000 Blackwell",
        "gpu_count": 4,
        "total_vram_gb": 384,
        "storage_tb": 109,
        "worker_nodes": 1,
        "control_nodes": 3,
        "networking": "2x 400GbE data switches + 2x management switches",
        "air_gapped": False,
        "expansion_supported": True,
        "max_expanded_gpus": 12,
        "subscription_years_options": [3, 5],
        "includes_install": True,
        "includes_advisory_days": 30,
        "workload_tiers": ["AI Inference", "RAG", "Visual Computing"],
        "best_for": "Department-scale inference and RAG",
        "size_tier": "small"
    },
    "Small Gen2 – 2 Node (8x RTX Pro 6000)": {
        "gpu_type": "RTX Pro 6000 Blackwell",
        "gpu_count": 8,
        "total_vram_gb": 768,
        "storage_tb": 109,
        "worker_nodes": 2,
        "control_nodes": 3,
        "networking": "2x 400GbE data switches + 2x management switches",
        "air_gapped": False,
        "expansion_supported": True,
        "max_expanded_gpus": 16,
        "subscription_years_options": [3, 5],
        "includes_install": True,
        "includes_advisory_days": 30,
        "workload_tiers": ["AI Inference", "RAG", "Visual Computing"],
        "best_for": "Department-scale inference, higher concurrency",
        "size_tier": "small"
    },
    "Medium Gen2 (8x H200)": {
        "gpu_type": "H200 NVL",
        "gpu_count": 8,
        "total_vram_gb": 1128,
        "storage_tb": 109,
        "worker_nodes": 2,
        "control_nodes": 3,
        "networking": "2x 400GbE data switches + 2x management switches",
        "air_gapped": True,
        "expansion_supported": True,
        "max_expanded_gpus": 24,
        "subscription_years_options": [3, 5],
        "includes_install": True,
        "includes_advisory_days": 30,
        "workload_tiers": ["AI Inference", "RAG", "Fine-tuning"],
        "best_for": "RAG and fine-tuning workloads",
        "size_tier": "medium"
    },
    "Large Gen2 H200 (16x H200)": {
        "gpu_type": "H200 NVL",
        "gpu_count": 16,
        "total_vram_gb": 2256,
        "storage_tb": 217,
        "worker_nodes": 2,
        "control_nodes": 3,
        "networking": "1x 400GbE data switch + 2x management switches",
        "air_gapped": True,
        "expansion_supported": True,
        "max_expanded_gpus": 80,  # base 16 + up to 4 racks × 16 H200
        "subscription_years_options": [3, 5],
        "includes_install": True,
        "includes_advisory_days": 30,
        "workload_tiers": ["AI Inference", "RAG", "Fine-tuning",
                           "Visual/Physical AI"],
        "best_for": "Multi-workload AI at scale",
        "size_tier": "large"
    },
    "Large Gen2 RTX (16x RTX Pro 6000)": {
        "gpu_type": "RTX Pro 6000 Blackwell",
        "gpu_count": 16,
        "total_vram_gb": 1536,
        "storage_tb": 217,
        "worker_nodes": 2,
        "control_nodes": 3,
        "networking": "1x 400GbE data switch + 2x management switches",
        "air_gapped": True,
        "expansion_supported": True,
        "max_expanded_gpus": 80,  # base 16 + up to 4 racks × 16 RTX Pro 6000
        "subscription_years_options": [3, 5],
        "includes_install": True,
        "includes_advisory_days": 30,
        "workload_tiers": ["AI Inference", "RAG", "Fine-tuning",
                           "Visual/Physical AI"],
        "best_for": "Visual/Physical AI and inference at scale, lower TCO",
        "size_tier": "large"
    }
}

# ── EXPANSION RACK SPECS ──
# Each rack: 2x AI-optimized server nodes + 42U rack + PDUs
# + Platform & NVAIE licensing and support for contracted term (3yr or 5yr)
EXPANSION_RACKS = {
    "G2 Small RTX Expansion Rack": {
        "display_name": "G2 Small RTX Expansion Rack",
        "gpu_type": "RTX Pro 6000 Blackwell",
        "nodes_per_rack": 2,
        "gpus_per_rack": 8,          # 2x server nodes × 4x RTX Pro 6000 each
        "compatible_base": [
            "Small Gen2 – 1 Node (4x RTX Pro 6000)",
            "Small Gen2 – 2 Node (8x RTX Pro 6000)",
        ],
        "max_racks_by_config": {
            "Small Gen2 – 1 Node (4x RTX Pro 6000)": 1,
            "Small Gen2 – 2 Node (8x RTX Pro 6000)": 1,
        },
        "air_gapped": False,
        "includes_licensing": True,
    },
    "G2 H200 Expansion Rack": {
        "display_name": "G2 H200 Expansion Rack",
        "gpu_type": "H200 NVL",
        "nodes_per_rack": 2,
        "gpus_per_rack": 16,         # 2x server nodes × 8x H200 NVL each
        "compatible_base": [
            "Medium Gen2 (8x H200)",
            "Large Gen2 H200 (16x H200)",
        ],
        "max_racks_by_config": {
            "Medium Gen2 (8x H200)":       1,
            "Large Gen2 H200 (16x H200)":  4,
        },
        "air_gapped": True,
        "includes_licensing": True,
    },
    "G2 Large RTX Expansion Rack": {
        "display_name": "G2 Large RTX Expansion Rack",
        "gpu_type": "RTX Pro 6000 Blackwell",
        "nodes_per_rack": 2,
        "gpus_per_rack": 16,         # 2x server nodes × 8x RTX Pro 6000 each
        "compatible_base": [
            "Large Gen2 RTX (16x RTX Pro 6000)",
        ],
        "max_racks_by_config": {
            "Large Gen2 RTX (16x RTX Pro 6000)": 4,
        },
        "air_gapped": True,
        "includes_licensing": True,
    },
}

# ── INFERENCE PRECISION / QUANTIZATION SPECS ──
# Throughput and VRAM multipliers relative to FP16 baseline.
# Sources: NVIDIA H200/Blackwell tensor core specs; vLLM, TensorRT-LLM benchmarks.
PRECISION_SPECS = {
    "FP16": {
        "throughput_multiplier": 1.0,
        "vram_multiplier": 1.0,
        "note": "Standard inference baseline. Supported on all hardware.",
    },
    "FP8": {
        "throughput_multiplier": 1.9,
        "vram_multiplier": 0.5,
        "note": "~2× throughput vs FP16, near-identical quality. Native tensor cores on RTX Pro 6000 Blackwell and H200 NVL. Recommended default.",
    },
    "INT8": {
        "throughput_multiplier": 1.5,
        "vram_multiplier": 0.5,
        "note": "Slight quality tradeoff. Broad compatibility with bitsandbytes and TensorRT-LLM.",
    },
    "INT4 (AWQ)": {
        "throughput_multiplier": 2.2,
        "vram_multiplier": 0.25,
        "note": "Fits 4× more model weight in VRAM. Small quality drop. Best for high concurrency and serving larger models on smaller configs.",
    },
}

# ── VRAM REQUIREMENTS BY MODEL SIZE ──
# fp8 and int8 = fp16 / 2; int4 = empirical AWQ figures.
MODEL_VRAM_GB = {
    "7B":   {"fp16": 14,  "fp8": 7,  "int8": 7,  "int4": 4},
    "13B":  {"fp16": 26,  "fp8": 13, "int8": 13, "int4": 7},
    "30B":  {"fp16": 60,  "fp8": 30, "int8": 30, "int4": 16},
    "70B":  {"fp16": 140, "fp8": 70, "int8": 70, "int4": 40},
    "70B+": {"fp16": 160, "fp8": 80, "int8": 80, "int4": 48},
}

# ── RAG VECTOR INDEX VRAM OVERHEAD ──
RAG_VRAM_OVERHEAD_GB = {
    "< 10 GB":       4,
    "10 – 100 GB":   8,
    "100 GB – 1 TB": 16,
    "> 1 TB":        32
}

# ── OSS MODELS FOR PRIVATE DEPLOYMENT ON Platform ──
# These run on Platform at zero marginal token cost — amortized from the subscription quote.
OSS_MODELS = [
    # ── General-purpose ───────────────────────────────────────────────────────
    "Qwen 3.7",
    "Kimi k3",
    "GLM 5.2",
    "GPT-OSS 120B",
    # ── Reasoning / coding ────────────────────────────────────────────────────
    "DeepSeek V4",
    "DeepSeek V4 Flash",
    "Qwen 4 Coder",
    # ── Custom ────────────────────────────────────────────────────────────────
    "Custom fine-tuned",
]

# ── OSS MODEL METADATA (quality tiers for on-prem Platform deployment) ──
# quality_tier: 1–5 intelligence score, consistent with CLOUD_MODEL_PRICES scale
OSS_MODEL_META = {
    "Qwen 3.7":               {"quality_tier": 4.6, "context_window_k": 128},
    "Kimi k3":                {"quality_tier": 4.7, "context_window_k": 256},
    "GLM 5.2":                {"quality_tier": 4.2, "context_window_k": 128},
    "GPT-OSS 120B":           {"quality_tier": 4.3, "context_window_k": 128},
    "DeepSeek V4":            {"quality_tier": 4.0, "context_window_k": 128},
    "DeepSeek V4 Flash":      {"quality_tier": 3.0, "context_window_k":  64},
    "Qwen 4 Coder":           {"quality_tier": 4.0, "context_window_k": 256},
    "Custom fine-tuned":      {"quality_tier": 4.0, "context_window_k": 128},
}


from .pricing_assumptions import (  # noqa: E402,F401  (re-exports)
    ASSUMPTIONS,
    POWER_CONSTANTS,
    BILLING_CONSTANTS,
    WORKLOAD_OUTPUT_PCT,
    CLOUD_CACHE_PRICING,
    CLOUD_PRICING_AS_OF,
    CLOUD_MODEL_PRICES,
    CODEGEN_TOOLS,
)

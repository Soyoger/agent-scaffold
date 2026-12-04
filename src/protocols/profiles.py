"""模型能力、上下文窗口和价格配置，未知模型回退到默认档位。"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class ModelProfile:
    """模型能力与计价元数据，用于上下文裁剪和费用预估。"""

    name: str
    protocol: str
    context_window: int
    output_reserve: int
    supports_tools: bool
    supports_parallel_tools: bool
    input_cost_per_1k: float
    output_cost_per_1k: float


DEFAULT_PROFILE = ModelProfile(
    name="default",
    protocol="openai",
    context_window=32_000,
    output_reserve=4_000,
    supports_tools=True,
    supports_parallel_tools=False,
    input_cost_per_1k=0.0,
    output_cost_per_1k=0.0,
)

KNOWN_PROFILES = {"default": DEFAULT_PROFILE}


def get_profile(name: str) -> ModelProfile:
    """查找模型档位；未配置的模型使用保守的默认能力。"""
    return KNOWN_PROFILES.get(name, DEFAULT_PROFILE)

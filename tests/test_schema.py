"""配置页里 Jev 那组的关键项不能走样。"""

import json
from pathlib import Path

SCHEMA = json.loads(
    (Path(__file__).resolve().parents[1] / "_conf_schema.json").read_text(encoding="utf-8")
)
JEV = SCHEMA["jev_decision"]["items"]

def test_decision_provider_is_a_provider_selector():
    """判断提供商走 AstrBot 的判断类选择器：只列判断类型的提供商。"""
    item = JEV["decision_provider_id"]
    assert item["type"] == "string"
    assert item["_special"] == "select_provider_decision"
    assert item["default"] == ""
    assert item["hint"]


def test_gateway_fields_are_gone():
    """网关地址与协议名随迁移移走：连接信息归宿主的判断提供商。"""
    for key in ("proxy_url", "proxy_protocol"):
        assert key not in JEV, f"不该再有网关字段 {key}"


def test_client_only_keeps_gateway_address_and_protocol():
    """Key、地址、协议、超时这些都归宿主，插件这边不该再有。"""
    for key in ("api_key", "base_url", "api_format", "endpoint_path", "model", "timeout_sec", "retries"):
        assert key not in JEV, f"客户端不该再有 {key}"


def test_jev_prompt_is_customizable():
    """Jev 提示词要能自己改，类型是 text（渲染成大文本框）。"""
    item = JEV["prompt"]
    assert item["type"] == "text"
    assert item["default"] == ""
    assert item["editor_mode"] is True


def test_image_handling_switches_exist():
    """图片处理两个开关都在，且默认关闭（保持原行为）。"""
    ignore = JEV["ignore_image_judgment"]
    transcribe = JEV["transcribe_image_with_model"]
    assert ignore["type"] == "bool"
    assert ignore["default"] is False
    assert transcribe["type"] == "bool"
    assert transcribe["default"] is False
    assert ignore["hint"] and transcribe["hint"]


def test_air_reading_switch_exists():
    """读空气增强开关存在，默认打开。"""
    item = JEV["air_reading"]
    assert item["type"] == "bool"
    assert item["default"] is True
    assert item["hint"]


def test_reply_bias_is_configurable():
    """回复倾向可调，用来微调模型整体偏保守的程度。"""
    item = JEV["reply_bias"]
    assert item["type"] == "float"
    assert item["default"] == 0.0
    assert item["hint"]

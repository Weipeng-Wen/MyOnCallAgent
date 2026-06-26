"""腾讯云 CLS (Cloud Log Service) MCP Server。

本服务使用 Python FastMCP 暴露 CLS 日志主题查询和日志检索工具。
真实 API 调用通过腾讯云 Python SDK 完成，凭证从环境变量或项目根目录
`.env` 文件读取。
"""

import functools
import json
import logging
import os
import time
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Dict, List, Optional
from dotenv import load_dotenv
from fastmcp import FastMCP


PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_CLS_REGION = "ap-beijing"
DEFAULT_CLS_ENDPOINT = "cls.tencentcloudapi.com"
load_dotenv(PROJECT_ROOT / ".env", override=True)


# 配置日志
logging.basicConfig(
    level=os.getenv("MCP_CLS_LOG_LEVEL", "INFO").upper(),
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
)
logger = logging.getLogger("CLS_MCP_Server")

mcp = FastMCP("CLS")


REGION_MAPPING: Dict[str, Dict[str, Any]] = {
    "北京": {"region_code": "ap-beijing", "region_name": "北京", "available": True},
    "上海": {"region_code": "ap-shanghai", "region_name": "上海", "available": True},
    "广州": {"region_code": "ap-guangzhou", "region_name": "广州", "available": True},
    "南京": {"region_code": "ap-nanjing", "region_name": "南京", "available": True},
    "成都": {"region_code": "ap-chengdu", "region_name": "成都", "available": True},
    "重庆": {"region_code": "ap-chongqing", "region_name": "重庆", "available": True},
    "中国香港": {"region_code": "ap-hongkong", "region_name": "中国香港", "available": True},
    "新加坡": {"region_code": "ap-singapore", "region_name": "新加坡", "available": True},
    "硅谷": {"region_code": "na-siliconvalley", "region_name": "硅谷", "available": True},
    "法兰克福": {"region_code": "eu-frankfurt", "region_name": "法兰克福", "available": True},
}


def log_tool_call(func):
    """记录工具调用参数、成功摘要和异常，方便排查 MCP 调用链路。"""

    @functools.wraps(func)
    def wrapper(*args, **kwargs):
        method_name = func.__name__
        logger.info("=" * 80)
        logger.info("调用方法: %s", method_name)

        try:
            params_str = json.dumps(kwargs, ensure_ascii=False, indent=2) if kwargs else "无"
        except (TypeError, ValueError):
            params_str = str(kwargs)
        logger.info("参数信息:\n%s", params_str)

        try:
            result = func(*args, **kwargs)
            if isinstance(result, dict) and (result.get("error") or result.get("error_code")):
                logger.warning("返回状态: BUSINESS_ERROR")
            else:
                logger.info("返回状态: SUCCESS")
            if isinstance(result, dict):
                priority_keys = [
                    "error_code",
                    "error_message",
                    "error",
                    "request_id",
                    "message",
                ]
                summary = {
                    k: v if not isinstance(v, (list, dict)) else f"<{type(v).__name__} with {len(v)} items>"
                    for k, v in list(result.items())[:8]
                }
                for key in priority_keys:
                    if key in result:
                        summary[key] = result[key]
                logger.info("返回结果摘要: %s", json.dumps(summary, ensure_ascii=False))
            else:
                logger.info("返回结果: %s", result)
            logger.info("=" * 80)
            return result
        except Exception as exc:
            logger.exception("返回状态: ERROR, 错误信息: %s", exc)
            logger.info("=" * 80)
            raise

    return wrapper


def parse_time_or_default(time_str: Optional[str], default_offset_hours: int = 0) -> datetime:
    """解析时间字符串或返回默认时间。"""
    if time_str:
        try:
            return datetime.strptime(time_str, "%Y-%m-%d %H:%M:%S")
        except ValueError:
            pass
    return datetime.now() + timedelta(hours=default_offset_hours)


def generate_time_series(base_time: datetime, minutes_offset: int) -> str:
    """生成基于基准时间的时间字符串。"""
    result_time = base_time + timedelta(minutes=minutes_offset)
    return result_time.strftime("%Y-%m-%d %H:%M:%S")


def resolve_region(region_code: Optional[str] = None) -> str:
    """统一解析 CLS 地域，优先使用工具参数，其次使用环境变量。"""
    return (
        region_code
        or os.getenv("TENCENTCLOUD_CLS_REGION")
        or os.getenv("TENCENTCLOUD_REGION")
        or DEFAULT_CLS_REGION
    )


def load_tencentcloud_sdk():
    """延迟导入 SDK，使服务启动阶段能给出更友好的缺依赖错误。"""
    try:
        from tencentcloud.cls.v20201016 import cls_client, models
        from tencentcloud.common import credential
        from tencentcloud.common.exception.tencent_cloud_sdk_exception import (
            TencentCloudSDKException,
        )
        from tencentcloud.common.profile.client_profile import ClientProfile
        from tencentcloud.common.profile.http_profile import HttpProfile
    except ImportError as exc:
        raise RuntimeError(
            "未安装腾讯云 Python SDK，请先执行: "
            "pip install tencentcloud-sdk-python"
        ) from exc

    return {
        "cls_client": cls_client,
        "models": models,
        "credential": credential,
        "TencentCloudSDKException": TencentCloudSDKException,
        "ClientProfile": ClientProfile,
        "HttpProfile": HttpProfile,
    }


def get_cls_client(region_code: Optional[str] = None):
    """创建腾讯云 CLS Client。

    SDK Client 很轻量，这里按请求创建，避免多地域调用时共享错误地域状态。
    """
    sdk = load_tencentcloud_sdk()

    secret_id = os.getenv("TENCENTCLOUD_SECRET_ID")
    secret_key = os.getenv("TENCENTCLOUD_SECRET_KEY")
    token = os.getenv("TENCENTCLOUD_TOKEN")
    region = resolve_region(region_code)

    if not secret_id or not secret_key:
        raise RuntimeError(
            "缺少腾讯云凭证，请配置 TENCENTCLOUD_SECRET_ID 和 "
            "TENCENTCLOUD_SECRET_KEY"
        )

    cred = sdk["credential"].Credential(secret_id, secret_key, token)

    http_profile = sdk["HttpProfile"]()
    http_profile.endpoint = os.getenv("TENCENTCLOUD_CLS_ENDPOINT", DEFAULT_CLS_ENDPOINT)
    http_profile.reqTimeout = int(os.getenv("TENCENTCLOUD_CLS_TIMEOUT", "30"))

    client_profile = sdk["ClientProfile"]()
    client_profile.httpProfile = http_profile

    return sdk["cls_client"].ClsClient(cred, region, client_profile)


def sdk_error_payload(exc: Exception) -> Dict[str, Any]:
    """把腾讯云 SDK 异常转成可被 Agent 消化的结构化错误。"""
    error_code = getattr(exc, "code", None) or getattr(exc, "get_code", lambda: None)()
    error_message = getattr(exc, "message", None) or getattr(exc, "get_message", lambda: None)()
    hint = None

    if error_code == "ClientNetworkError":
        hint = (
            "本机无法访问腾讯云 CLS API。请检查网络/DNS/代理："
            "1) nslookup cls.tencentcloudapi.com；"
            "2) Test-NetConnection cls.tencentcloudapi.com -Port 443；"
            "3) 如需代理，请配置 HTTPS_PROXY/HTTP_PROXY。"
        )

    return {
        "error": str(exc),
        "error_code": error_code,
        "error_message": error_message,
        "request_id": getattr(exc, "requestId", None) or getattr(exc, "get_request_id", lambda: None)(),
        "hint": hint,
        "retryable": error_code == "ClientNetworkError",
    }


def build_filter(models, key: str, values: List[str]):
    filter_obj = models.Filter()
    filter_obj.Key = key
    filter_obj.Values = values
    return filter_obj


def to_plain(value: Any) -> Any:
    """将腾讯云 SDK Model 转为 JSON 友好的 Python 基础类型。"""
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    if isinstance(value, list):
        return [to_plain(item) for item in value]
    if isinstance(value, tuple):
        return [to_plain(item) for item in value]
    if isinstance(value, dict):
        return {str(key): to_plain(item) for key, item in value.items()}
    if hasattr(value, "to_json_string"):
        try:
            return json.loads(value.to_json_string())
        except (TypeError, ValueError):
            pass
    if hasattr(value, "__dict__"):
        return {
            key: to_plain(item)
            for key, item in value.__dict__.items()
            if not key.startswith("_")
        }
    return str(value)


def parse_service_topic_mapping() -> Dict[str, Any]:
    """读取服务名到 CLS Topic 的可选映射。

    当服务名和 topicName 没有关联时，可在 .env 中配置：
    TENCENTCLOUD_CLS_SERVICE_TOPIC_MAPPING={"data-sync-service":{"topic_id":"xxx","topic_name":"yyy","region_code":"ap-beijing"}}
    """
    raw_mapping = os.getenv("TENCENTCLOUD_CLS_SERVICE_TOPIC_MAPPING", "").strip()
    if not raw_mapping:
        return {}

    try:
        parsed = json.loads(raw_mapping)
        return parsed if isinstance(parsed, dict) else {}
    except json.JSONDecodeError:
        logger.warning("TENCENTCLOUD_CLS_SERVICE_TOPIC_MAPPING 不是合法 JSON")
        return {}


def normalize_mapped_topic(
    service_name: str,
    mapped_item: Any,
    region_code: str,
) -> Dict[str, Any]:
    """把 .env 映射里的不同写法统一成 topic 字典。"""
    if isinstance(mapped_item, str):
        return {
            "topic_id": mapped_item,
            "topic_name": None,
            "service_name": service_name,
            "region_code": region_code,
            "source": "service_topic_mapping",
        }

    if isinstance(mapped_item, dict):
        return {
            "topic_id": mapped_item.get("topic_id") or mapped_item.get("TopicId"),
            "topic_name": mapped_item.get("topic_name") or mapped_item.get("TopicName"),
            "service_name": service_name,
            "region_code": mapped_item.get("region_code") or mapped_item.get("region") or region_code,
            "logset_id": mapped_item.get("logset_id") or mapped_item.get("LogsetId"),
            "description": mapped_item.get("description"),
            "source": "service_topic_mapping",
        }

    return {
        "topic_id": None,
        "topic_name": None,
        "service_name": service_name,
        "region_code": region_code,
        "source": "service_topic_mapping",
        "error": "映射项格式不支持",
    }


def get_mapped_topics(service_name: str, region_code: str) -> List[Dict[str, Any]]:
    """按服务名读取显式 Topic 映射，解决服务名和 topicName 不一致的问题。"""
    mapping = parse_service_topic_mapping()
    mapped_value = mapping.get(service_name)
    if mapped_value is None:
        mapped_value = mapping.get(service_name.lower())

    if mapped_value is None:
        return []

    if isinstance(mapped_value, list):
        return [
            normalize_mapped_topic(service_name, item, region_code)
            for item in mapped_value
        ]

    return [normalize_mapped_topic(service_name, mapped_value, region_code)]


def describe_topics(
    region_code: str,
    filters: Optional[List[Any]] = None,
    limit: int = 100,
    offset: int = 0,
    precise_search: int = 0,
):
    """调用 DescribeTopics 并返回原始响应和稳定 topic 字典列表。"""
    sdk = load_tencentcloud_sdk()
    client = get_cls_client(region_code)
    models = sdk["models"]

    req = models.DescribeTopicsRequest()
    if filters:
        req.Filters = filters
    req.Offset = max(0, int(offset))
    req.Limit = max(1, min(int(limit), 100))
    req.PreciseSearch = precise_search
    req.BizType = 0

    resp = client.DescribeTopics(req)
    topics = [
        topic_to_dict(topic, region_code)
        for topic in (getattr(resp, "Topics", None) or [])
    ]
    return resp, topics


def topic_to_dict(topic: Any, region_code: str, service_name: Optional[str] = None) -> Dict[str, Any]:
    """兼容 SDK TopicInfo 对象字段差异，输出稳定的工具返回结构。"""
    return to_plain({
        "topic_id": getattr(topic, "TopicId", None),
        "topic_name": getattr(topic, "TopicName", None),
        "service_name": service_name,
        "region_code": region_code,
        "logset_id": getattr(topic, "LogsetId", None),
        "create_time": getattr(topic, "CreateTime", None),
        "period": getattr(topic, "Period", None),
        "storage_type": getattr(topic, "StorageType", None),
        "index_enabled": getattr(topic, "Index", None),
        "status": getattr(topic, "Status", None),
        "description": getattr(topic, "Describes", None),
        "tags": getattr(topic, "Tags", None),
    })


def parse_log_json(log_json: Any) -> Dict[str, Any]:
    if isinstance(log_json, dict):
        return log_json
    if not log_json:
        return {}
    try:
        parsed = json.loads(log_json)
        return parsed if isinstance(parsed, dict) else {"raw_log_json": parsed}
    except (TypeError, json.JSONDecodeError):
        return {"raw_log_json": log_json}


def timestamp_to_text(timestamp_value: Any) -> Optional[str]:
    if timestamp_value is None:
        return None
    try:
        timestamp_num = int(timestamp_value)
    except (TypeError, ValueError):
        return str(timestamp_value)

    # CLS SearchLog 返回毫秒时间戳；这里兼容秒级时间戳，避免历史数据格式差异。
    if timestamp_num < 10_000_000_000:
        timestamp_num *= 1000
    return datetime.fromtimestamp(timestamp_num / 1000).strftime("%Y-%m-%d %H:%M:%S")


def log_item_to_dict(item: Any, topic_id: str) -> Dict[str, Any]:
    fields = parse_log_json(getattr(item, "LogJson", None))
    raw_log = getattr(item, "RawLog", None)
    message = (
        fields.get("message")
        or fields.get("msg")
        or fields.get("log")
        or fields.get("content")
        or raw_log
        or getattr(item, "LogJson", None)
    )

    timestamp_ms = getattr(item, "Time", None)
    return {
        "timestamp": timestamp_to_text(timestamp_ms),
        "timestamp_ms": timestamp_ms,
        "level": fields.get("level") or fields.get("severity") or fields.get("log_level"),
        "message": message,
        "fields": fields,
        "raw_log": raw_log,
        "source": getattr(item, "Source", None),
        "filename": getattr(item, "FileName", None),
        "hostname": getattr(item, "HostName", None),
        "topic_id": getattr(item, "TopicId", None) or topic_id,
        "topic_name": getattr(item, "TopicName", None),
        "pkg_id": getattr(item, "PkgId", None),
        "pkg_log_id": getattr(item, "PkgLogId", None),
    }


def is_placeholder_topic_id(topic_id: str) -> bool:
    """识别 LLM 常见占位符，避免把模板参数直接打到真实云 API。"""
    normalized = topic_id.strip().lower()
    return normalized in {
        "",
        "your-topic-id",
        "<your-topic-id>",
        "{topic_id}",
        "topic-id",
        "真实topic_id",
        "真实-topic-id",
    }


@mcp.tool()
@log_tool_call
def get_current_timestamp() -> int:
    """获取当前时间戳（以毫秒为单位）。"""
    return int(datetime.now().timestamp() * 1000)


@mcp.tool()
@log_tool_call
def get_region_code_by_name(region_name: str) -> Dict[str, Any]:
    """根据地区名称搜索对应的腾讯云地域代码。"""
    result = REGION_MAPPING.get(region_name)
    if result:
        return result

    normalized = region_name.strip()
    for item in REGION_MAPPING.values():
        if item["region_code"] == normalized:
            return item

    return {
        "region_code": None,
        "region_name": region_name,
        "available": False,
        "error": f"未找到地区: {region_name}",
    }


def list_cls_topics(
    region_code: Optional[str] = None,
    keyword: Optional[str] = None,
    limit: int = 50,
    offset: int = 0,
) -> Dict[str, Any]:
    """列出当前地域下的真实 CLS 日志主题。

    Args:
        region_code: 腾讯云地域代码，如 ap-beijing。不传则使用默认地域。
        keyword: 可选关键词；传入后在 topic_name / topic_id / description 中本地过滤。
        limit: 返回条数，最大 100。
        offset: 分页偏移量。
    """
    region = resolve_region(region_code)

    try:
        resp, topics = describe_topics(
            region_code=region,
            limit=limit,
            offset=offset,
            precise_search=0,
        )

        if keyword:
            keyword_lower = keyword.lower()
            topics = [
                topic
                for topic in topics
                if keyword_lower in str(topic.get("topic_name") or "").lower()
                or keyword_lower in str(topic.get("topic_id") or "").lower()
                or keyword_lower in str(topic.get("description") or "").lower()
            ]

        return {
            "total": len(topics),
            "topics": topics,
            "query": {
                "region_code": region,
                "keyword": keyword,
                "limit": limit,
                "offset": offset,
            },
            "request_id": getattr(resp, "RequestId", None),
            "message": (
                f"找到 {len(topics)} 个 CLS 日志主题"
                if topics
                else "未找到 CLS 日志主题"
            ),
        }

    except Exception as exc:
        logger.exception("列出 CLS 主题失败")
        return {
            "total": 0,
            "topics": [],
            "query": {
                "region_code": region,
                "keyword": keyword,
                "limit": limit,
                "offset": offset,
            },
            **sdk_error_payload(exc),
            "message": "列出 CLS 主题失败",
        }


@mcp.tool()
@log_tool_call
def get_topic_info_by_name(topic_name: str, region_code: Optional[str] = None) -> Dict[str, Any]:
    """根据 CLS 主题名称查询真实主题信息。

    Args:
        topic_name: CLS 日志主题名称。
        region_code: 腾讯云地域代码，如 ap-beijing。不传则使用环境变量默认值。
    """
    region = resolve_region(region_code)

    try:
        sdk = load_tencentcloud_sdk()
        models = sdk["models"]
        resp, topics = describe_topics(
            region_code=region,
            filters=[build_filter(models, "topicName", [topic_name])],
            limit=20,
            offset=0,
            precise_search=1,
        )
        if not topics:
            return {
                "topic_id": None,
                "topic_name": topic_name,
                "region_code": region,
                "error": f"未找到主题: {topic_name}",
                "request_id": getattr(resp, "RequestId", None),
            }

        result = topics[0]
        result["request_id"] = getattr(resp, "RequestId", None)
        return result

    except Exception as exc:
        logger.exception("查询 CLS 主题失败")
        return {
            "topic_id": None,
            "topic_name": topic_name,
            "region_code": region,
            **sdk_error_payload(exc),
        }


@mcp.tool()
@log_tool_call
def search_topic_by_service_name(
    service_name: str,
    region_code: Optional[str] = None,
    fuzzy: bool = True,
) -> Dict[str, Any]:
    """根据服务名称搜索 CLS 日志主题。

    默认约定 topicName 中包含 service_name；如果你们用标签管理服务归属，
    后续可以把这里的过滤条件替换为 tag:<key>。
    """
    region = resolve_region(region_code)

    try:
        mapped_topics = get_mapped_topics(service_name, region)
        if mapped_topics:
            return {
                "total": len(mapped_topics),
                "topics": mapped_topics,
                "region_code": region,
                "query": {
                    "service_name": service_name,
                    "region_code": region,
                    "fuzzy": fuzzy,
                },
                "message": f"从服务映射中找到 {len(mapped_topics)} 个日志主题",
            }

        sdk = load_tencentcloud_sdk()
        models = sdk["models"]
        resp, raw_topics = describe_topics(
            region_code=region,
            filters=[build_filter(models, "topicName", [service_name])],
            limit=int(os.getenv("TENCENTCLOUD_CLS_TOPIC_SEARCH_LIMIT", "100")),
            offset=0,
            precise_search=0 if fuzzy else 1,
        )
        topics = []
        for topic in raw_topics:
            topic["service_name"] = service_name
            topics.append(topic)

        available_topics_sample: List[Dict[str, Any]] = []
        if not topics:
            _, available_topics_sample = describe_topics(
                region_code=region,
                limit=int(os.getenv("TENCENTCLOUD_CLS_TOPIC_SAMPLE_LIMIT", "20")),
                offset=0,
                precise_search=0,
            )
        topic_candidates = [
            {
                "topic_id": topic.get("topic_id"),
                "topic_name": topic.get("topic_name"),
                "region_code": topic.get("region_code"),
            }
            for topic in available_topics_sample[:5]
        ]
        candidate_hint = ""
        if len(topic_candidates) == 1:
            candidate = topic_candidates[0]
            candidate_hint = (
                f" 当前地域存在 1 个候选主题: "
                f"topic_name={candidate.get('topic_name')}, "
                f"topic_id={candidate.get('topic_id')}, "
                f"region_code={candidate.get('region_code')}。"
            )
        elif len(topic_candidates) > 1:
            candidate_hint = f" 当前地域存在 {len(topic_candidates)} 个候选主题，请从 topic_candidates 中选择。"

        return {
            "total": len(topics),
            "topics": topics,
            "available_topics_sample": available_topics_sample,
            "topic_candidates": topic_candidates,
            "region_code": region,
            "query": {
                "service_name": service_name,
                "region_code": region,
                "fuzzy": fuzzy,
            },
            "request_id": getattr(resp, "RequestId", None),
            "message": (
                f"找到 {len(topics)} 个匹配的日志主题"
                if topics
                else (
                    f"未找到服务 '{service_name}' 的日志主题。"
                    f"{candidate_hint}"
                    "请先用 list_cls_topics 在正确地域列出真实主题；"
                    "如果服务名和 CLS topicName 不一致，请配置 TENCENTCLOUD_CLS_SERVICE_TOPIC_MAPPING。"
                )
            ),
        }

    except Exception as exc:
        logger.exception("根据服务名搜索 CLS 主题失败")
        return {
            "total": 0,
            "topics": [],
            "region_code": region,
            "query": {
                "service_name": service_name,
                "region_code": region,
                "fuzzy": fuzzy,
            },
            **sdk_error_payload(exc),
            "message": "搜索 CLS 主题失败",
        }


@mcp.tool()
@log_tool_call
def search_log(
    topic_id: str,
    start_time: int,
    end_time: int,
    query: Optional[str] = None,
    limit: int = 100,
    region_code: Optional[str] = None,
) -> Dict[str, Any]:
    """基于腾讯云 CLS SearchLog 查询真实日志。

    Args:
        topic_id: 真实 CLS 日志主题 ID。禁止传入 your-topic-id、{topic_id}
            等占位符；如果不知道 topic_id，请先调用 search_topic_by_service_name
            或 get_topic_info_by_name。
        start_time: 开始时间戳，单位毫秒。
        end_time: 结束时间戳，单位毫秒。
        query: CLS 检索语句，例如 `level:ERROR`；不传则查询全部。
        limit: 返回条数，自动限制在 1 到 1000 之间。
        region_code: 腾讯云地域代码，如 ap-beijing。
    """
    started_at = time.perf_counter()
    region = resolve_region(region_code)
    safe_limit = max(1, min(int(limit), 1000))

    if is_placeholder_topic_id(topic_id):
        error_message = (
            "topic_id 仍是占位符。请先调用 search_topic_by_service_name "
            "或 get_topic_info_by_name 获取真实 CLS TopicId，再调用 search_log。"
        )
        return {
            "topic_id": topic_id,
            "region_code": region,
            "start_time": start_time,
            "end_time": end_time,
            "query": query,
            "limit": safe_limit,
            "total": 0,
            "logs": [],
            "took_ms": 0,
            "error": error_message,
            "error_code": "InvalidParameter.PlaceholderTopicId",
            "error_message": error_message,
            "message": "查询参数错误",
        }

    if int(start_time) >= int(end_time):
        return {
            "topic_id": topic_id,
            "start_time": start_time,
            "end_time": end_time,
            "query": query,
            "limit": safe_limit,
            "total": 0,
            "logs": [],
            "took_ms": 0,
            "error": "start_time 必须小于 end_time",
            "message": "查询参数错误",
        }

    try:
        sdk = load_tencentcloud_sdk()
        client = get_cls_client(region)
        models = sdk["models"]

        req = models.SearchLogRequest()
        req.TopicId = topic_id
        req.From = int(start_time)
        req.To = int(end_time)
        req.QueryString = query or "*"
        req.Limit = safe_limit
        req.Sort = os.getenv("TENCENTCLOUD_CLS_SEARCH_SORT", "desc")
        req.UseNewAnalysis = True
        req.QuerySyntax = 1

        resp = client.SearchLog(req)
        logs = [
            log_item_to_dict(item, topic_id)
            for item in (getattr(resp, "Results", None) or [])
        ]

        analysis_results = getattr(resp, "AnalysisResults", None) or getattr(resp, "Analysis", None)
        return {
            "topic_id": topic_id,
            "region_code": region,
            "start_time": int(start_time),
            "end_time": int(end_time),
            "query": query or "*",
            "limit": safe_limit,
            "total": len(logs),
            "logs": logs,
            "context": getattr(resp, "Context", None),
            "list_over": getattr(resp, "ListOver", None),
            "analysis_results": to_plain(analysis_results),
            "col_names": to_plain(getattr(resp, "ColNames", None)),
            "request_id": getattr(resp, "RequestId", None),
            "took_ms": int((time.perf_counter() - started_at) * 1000),
            "message": f"成功查询 {len(logs)} 条真实 CLS 日志",
        }

    except Exception as exc:
        logger.exception("查询 CLS 日志失败")
        return {
            "topic_id": topic_id,
            "region_code": region,
            "start_time": start_time,
            "end_time": end_time,
            "query": query,
            "limit": safe_limit,
            "total": 0,
            "logs": [],
            "took_ms": int((time.perf_counter() - started_at) * 1000),
            **sdk_error_payload(exc),
            "message": "查询 CLS 日志失败",
        }


if __name__ == "__main__":
    mcp.run(
        transport=os.getenv("MCP_CLS_SERVER_TRANSPORT", "streamable-http"),
        host=os.getenv("MCP_CLS_HOST", "127.0.0.1"),
        port=int(os.getenv("MCP_CLS_PORT", "8003")),
        path=os.getenv("MCP_CLS_PATH", "/mcp"),
    )

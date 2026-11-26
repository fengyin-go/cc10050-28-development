"""发布对账单领域服务：把解析质量审计的指标发布固化为可持久留存、可复验的对账凭证。

数据链路位置：质量审计层与观测层之间。解析质量审计产出的命中数据先在对账单
暂存，值班员核对站点命中明细与审计窗口后确认发布，采集量指标才按签收结果
更新对应站点。

关键约束：
- 对账单落盘留存，服务重启后同一发布身份重投不叠加计数；
- 暂存数字与确认数字分开，接收方能回查本轮命中样本和发布凭据时才允许确认；
- 已对外确认的版本冻结确认时的样本标记与分子，后来的修订另起版本并附独立证据；
- 每次变更都记录原因，供确认后刷新比对实际发布口径。
"""
from __future__ import annotations

import re
from datetime import datetime, timezone
from typing import Any

from app.services.base import BaseModuleService
from app.store import store

PENDING = "待确认"
CONFIRMED = "已确认"
REVISED = "已修订"
SUPERSEDED = "被修订"


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _normalize_samples(raw: Any) -> list[str]:
    """命中样本兼容列表与分隔字符串，去重并保持先后顺序。"""
    if raw is None:
        return []
    parts: list[str]
    if isinstance(raw, str):
        parts = re.split(r"[,，;；\s\n]+", raw)
    elif isinstance(raw, (list, tuple)):
        parts = [str(item) for item in raw]
    else:
        parts = [str(raw)]
    seen: set[str] = set()
    samples: list[str] = []
    for part in parts:
        marker = part.strip()
        if marker and marker not in seen:
            seen.add(marker)
            samples.append(marker)
    return samples


class PublishReceiptService(BaseModuleService):
    MODULE = "publish_receipt"
    ENTITY = "对账单"
    OPERATION_TERM = "发布"
    LIST_FIELDS = ["发布凭据", "审计窗口", "站点名称", "暂存命中", "确认命中", "发布回执"]
    REQUIRED_FIELDS = ["发布凭据", "审计窗口", "站点名称"]
    STATUS_ORDER = [PENDING, CONFIRMED, REVISED]
    ACTION_RULES = {"确认发布": CONFIRMED, "复验分子": PENDING}
    NEGATIVE_ACTIONS: list[str] = []

    # ---- 内部辅助 ----

    def _metrics(self):
        from app.services import service_for

        return service_for("collect_metrics")

    def _find_by_credential(self, credential: str) -> dict[str, Any] | None:
        return next(
            (r for r in store.rows(self.MODULE) if r.get("发布凭据") == credential),
            None,
        )

    @staticmethod
    def _versions(receipt: dict[str, Any]) -> list[dict[str, Any]]:
        return receipt.setdefault("versions", [])

    def _latest_version(self, receipt: dict[str, Any]) -> dict[str, Any] | None:
        versions = self._versions(receipt)
        return versions[-1] if versions else None

    def _confirmed_version(self, receipt: dict[str, Any]) -> dict[str, Any] | None:
        confirmed = [v for v in self._versions(receipt) if v.get("状态") == CONFIRMED]
        return confirmed[-1] if confirmed else None

    def _sync_list_fields(self, receipt: dict[str, Any]) -> None:
        """列表字段由版本与回执推导：暂存看最新版本，确认看已冻结版本。"""
        latest = self._latest_version(receipt)
        confirmed = self._confirmed_version(receipt)
        receipt["暂存命中"] = str(latest["命中数"]) if latest else "0"
        receipt["确认命中"] = str(confirmed["命中数"]) if confirmed else ""
        receipt["样本标记"] = ";".join(latest["样本标记"]) if latest else ""
        receipt["发布回执"] = (
            f"{receipt['发布凭据']} 已签收 {confirmed['命中数']} 次命中" if confirmed else ""
        )
        if confirmed is None:
            receipt["status"] = PENDING
            receipt["pending"] = True
        elif latest is not None and latest.get("状态") != CONFIRMED:
            receipt["status"] = REVISED
            receipt["pending"] = True
        else:
            receipt["status"] = CONFIRMED
            receipt["pending"] = False

    @staticmethod
    def _log(receipt: dict[str, Any], content: str, reason: str) -> None:
        receipt.setdefault("变更记录", []).append(
            {"时间": _now(), "内容": content, "原因": reason}
        )

    def _persist(self) -> None:
        store.persist(self.MODULE)

    # ---- 通用骨架覆盖 ----

    def create_entry(self, values: dict[str, Any]) -> tuple[dict[str, Any] | None, list[str]]:
        """手工登记的对账单：结构先补齐，发布数据走 publish 流程进入。"""
        missing = [
            field for field in self.REQUIRED_FIELDS
            if not str(values.get(field) or "").strip()
        ]
        if missing:
            return None, missing
        if self._find_by_credential(str(values["发布凭据"]).strip()) is not None:
            return None, ["发布凭据（已存在，请使用发布/补报流程）"]
        rows = store.rows(self.MODULE)
        receipt = {
            "id": max((int(r.get("id", 0)) for r in rows), default=0) + 1,
            "发布凭据": str(values["发布凭据"]).strip(),
            "审计窗口": str(values["审计窗口"]).strip(),
            "站点名称": str(values["站点名称"]).strip(),
            "解析模板": str(values.get("解析模板") or "").strip(),
            "首次确认值": None,
            "回执": None,
            "versions": [],
            "变更记录": [],
            "abnormal": False,
        }
        self._sync_list_fields(receipt)
        self._log(receipt, "手工登记对账单", "值班员手工登记")
        rows.append(receipt)
        self._persist()
        return receipt, []

    def run_action(self, entry_id: int, action: str) -> tuple[dict[str, Any] | None, str]:
        if action == "确认发布":
            result = self.confirm(entry_id)
            return result.get("entry"), result["message"]
        if action == "复验分子":
            result = self.verify(entry_id)
            return result.get("entry"), result["message"]
        return None, f"动作「{action}」不属于{self.MODULE}可执行范围"

    # ---- 发布流程：幂等登记、修订冲突、确认、补报 ----

    def publish(self, values: dict[str, Any]) -> dict[str, Any]:
        """登记一次指标发布。同一发布凭据幂等：重投不叠加，同窗口新样本记为修订。"""
        credential = str(values.get("发布凭据") or "").strip()
        window = str(values.get("审计窗口") or "").strip()
        site = str(values.get("站点名称") or "").strip()
        template = str(values.get("解析模板") or "").strip()
        evidence = str(values.get("证据说明") or "").strip()
        samples = _normalize_samples(values.get("命中样本"))

        missing = [
            name for name, val in (("发布凭据", credential), ("审计窗口", window), ("站点名称", site))
            if not val
        ]
        if missing:
            return {"ok": False, "message": f"缺少必填字段：{'、'.join(missing)}"}
        if not samples:
            return {"ok": False, "message": "命中样本不能为空：接收方需回查本轮命中样本才能确认"}

        existing = self._find_by_credential(credential)
        if existing is None:
            rows = store.rows(self.MODULE)
            receipt = {
                "id": max((int(r.get("id", 0)) for r in rows), default=0) + 1,
                "发布凭据": credential,
                "审计窗口": window,
                "站点名称": site,
                "解析模板": template,
                "首次确认值": None,
                "回执": None,
                "versions": [],
                "变更记录": [],
                "abnormal": False,
            }
            receipt["versions"].append({
                "版本": 1,
                "命中数": len(samples),
                "样本标记": samples,
                "证据": evidence or "首次发布",
                "状态": PENDING,
                "提交时间": _now(),
                "确认时间": "",
            })
            self._sync_list_fields(receipt)
            self._log(receipt, f"首次发布，暂存命中 {len(samples)}", evidence or "首次发布")
            rows.append(receipt)
            self._metrics().stage_publish(site, credential, len(samples), window)
            self._persist()
            return {
                "ok": True,
                "message": f"对账单已创建，暂存 {len(samples)} 次命中待确认",
                "entry": receipt,
                "replayed": False,
                "conflict": False,
            }

        if existing.get("审计窗口") != window:
            return {
                "ok": False,
                "message": f"发布凭据 {credential} 已绑定审计窗口 {existing.get('审计窗口')}，不能跨窗口发布",
                "entry": existing,
            }

        submitted = set(samples)
        if any(set(v.get("样本标记", [])) == submitted for v in self._versions(existing)):
            return {
                "ok": True,
                "message": "同一发布身份重投，命中样本与既有版本一致，已忽略避免重复计数",
                "entry": existing,
                "replayed": True,
                "conflict": False,
            }

        # 同一窗口出现不同命中样本：修订冲突，另起版本并附独立证据。
        latest = self._latest_version(existing)
        if latest is not None and latest.get("状态") == PENDING:
            latest["状态"] = SUPERSEDED
        old_staged = existing.get("暂存命中", "0")
        versions = self._versions(existing)
        versions.append({
            "版本": len(versions) + 1,
            "命中数": len(samples),
            "样本标记": samples,
            "证据": evidence or f"同窗口修订（第{len(versions) + 1}版）",
            "状态": PENDING,
            "提交时间": _now(),
            "确认时间": "",
        })
        self._sync_list_fields(existing)
        self._log(
            existing,
            f"暂存命中 {old_staged} → {len(samples)}",
            evidence or "同窗口修订冲突，另起版本附独立证据",
        )
        self._metrics().stage_publish(site, credential, len(samples), window)
        self._persist()
        return {
            "ok": True,
            "message": f"同一窗口发生修订冲突，已登记版本{len(versions)}并附独立证据",
            "entry": existing,
            "replayed": False,
            "conflict": True,
        }

    def confirm(self, entry_id: int, version_no: int | None = None) -> dict[str, Any]:
        """值班员核对后确认发布：采集量指标按签收结果更新站点并写回凭据。"""
        receipt = store.find(self.MODULE, entry_id)
        if receipt is None:
            return {"ok": False, "message": f"{self.ENTITY} {entry_id} 不存在或已归档"}
        versions = self._versions(receipt)
        if not versions:
            return {"ok": False, "message": "对账单还没有发布版本，不能确认"}
        target = versions[-1] if version_no is None else next(
            (v for v in versions if int(v.get("版本", 0)) == version_no), None
        )
        if target is None:
            return {"ok": False, "message": f"版本{version_no}不存在"}
        if target.get("状态") == CONFIRMED:
            return {
                "ok": True,
                "message": f"版本{target['版本']}已确认过，重复确认不叠加",
                "entry": receipt,
                "回执": receipt.get("回执"),
            }
        later_confirmed = [
            v for v in versions
            if v.get("状态") == CONFIRMED and int(v.get("版本", 0)) > int(target.get("版本", 0))
        ]
        if later_confirmed:
            return {"ok": False, "message": "已有更新版本对外确认，不能回退确认旧版本"}
        # 接收方只有在能回查本轮命中样本和发布凭据时才能把计数标为已确认。
        markers = [str(m) for m in target.get("样本标记", []) if str(m).strip()]
        if not receipt.get("发布凭据") or not markers:
            return {"ok": False, "message": "缺少命中样本或发布凭据，接收方无法回查，不能确认"}

        hits = len(markers)
        target["样本标记"] = markers
        target["命中数"] = hits
        target["状态"] = CONFIRMED
        target["确认时间"] = _now()
        if receipt.get("首次确认值") is None:
            receipt["首次确认值"] = hits
        credential = str(receipt["发布凭据"])
        site = str(receipt["站点名称"])
        ack = self._metrics().confirm_publish(site, credential, hits, str(receipt["审计窗口"]))
        # 暂存按“最新未确认版本”维护：确认的是最新版本则清空暂存，
        # 否则暂存保留为更新版本的口径，等待下一次确认。
        latest = self._latest_version(receipt)
        if latest is not None and latest.get("状态") == CONFIRMED:
            self._metrics().unstage_publish(site, credential)
        elif latest is not None:
            self._metrics().stage_publish(site, credential, int(latest["命中数"]), str(receipt["审计窗口"]))
        receipt["回执"] = ack
        self._sync_list_fields(receipt)
        self._log(
            receipt,
            f"确认命中 {hits}，已写入「{receipt['站点名称']}」采集量指标",
            "值班员核对命中明细与审计窗口后确认",
        )
        self._persist()
        return {
            "ok": True,
            "message": f"已确认 {hits} 次命中，命中汇总与发布凭据已写回采集量指标",
            "entry": receipt,
            "回执": ack,
        }

    def supplement(self, entry_id: int, values: dict[str, Any]) -> dict[str, Any]:
        """补报同窗口样本：未确认时并入暂存版本，已确认则另起带独立证据的修订。"""
        receipt = store.find(self.MODULE, entry_id)
        if receipt is None:
            return {"ok": False, "message": f"{self.ENTITY} {entry_id} 不存在或已归档"}
        samples = _normalize_samples(values.get("命中样本"))
        evidence = str(values.get("证据说明") or "").strip() or "补报同窗口样本"
        if not samples:
            return {"ok": False, "message": "补报样本不能为空"}
        known = {
            marker
            for version in self._versions(receipt)
            for marker in version.get("样本标记", [])
        }
        new_markers = [m for m in samples if m not in known]
        if not new_markers:
            return {"ok": False, "message": "补报样本均已登记，没有新增命中"}

        latest = self._latest_version(receipt)
        confirmed = self._confirmed_version(receipt)
        old_staged = receipt.get("暂存命中", "0")
        if confirmed is None and latest is not None:
            latest["样本标记"] = [*latest.get("样本标记", []), *new_markers]
            latest["命中数"] = len(latest["样本标记"])
            latest["证据"] = f"{latest.get('证据', '')}；{evidence}".strip("；")
            version_no = int(latest.get("版本", 1))
        else:
            if latest is not None and latest.get("状态") == PENDING:
                latest["状态"] = SUPERSEDED
            base = list(latest.get("样本标记", [])) if latest else []
            versions = self._versions(receipt)
            versions.append({
                "版本": len(versions) + 1,
                "命中数": len(base) + len(new_markers),
                "样本标记": [*base, *new_markers],
                "证据": evidence,
                "状态": PENDING,
                "提交时间": _now(),
                "确认时间": "",
            })
            version_no = len(versions)
        self._sync_list_fields(receipt)
        self._log(
            receipt,
            f"暂存命中 {old_staged} → {receipt['暂存命中']}",
            evidence,
        )
        self._metrics().stage_publish(
            str(receipt["站点名称"]),
            str(receipt["发布凭据"]),
            int(receipt["暂存命中"]),
            str(receipt["审计窗口"]),
        )
        self._persist()
        return {
            "ok": True,
            "message": f"已补报 {len(new_markers)} 条同窗口样本（版本{version_no}），原因已记录",
            "entry": receipt,
        }

    # ---- 复核与比对 ----

    def receipt_detail(
        self, entry_id: int, sample_page: int = 1, sample_size: int = 5
    ) -> dict[str, Any] | None:
        """对账单明细：命中样本分页返回，值班员可翻页核对并补报同窗口样本。"""
        receipt = store.find(self.MODULE, entry_id)
        if receipt is None:
            return None
        latest = self._latest_version(receipt)
        markers = list(latest.get("样本标记", [])) if latest else []
        page = max(sample_page, 1)
        size = min(max(sample_size, 1), 100)
        start = (page - 1) * size
        return {
            **receipt,
            "版本数": len(self._versions(receipt)),
            "样本分页": {
                "items": markers[start:start + size],
                "total": len(markers),
                "page": page,
                "size": size,
            },
        }

    def verify(self, entry_id: int) -> dict[str, Any]:
        """复验：按确认时留存的样本标记重算实际分子，并列出接收历史与后续修订。"""
        receipt = store.find(self.MODULE, entry_id)
        if receipt is None:
            return {"ok": False, "message": f"{self.ENTITY} {entry_id} 不存在或已归档", "entry": None}
        versions = self._versions(receipt)
        received = [
            {
                "版本": v.get("版本"),
                "命中数": v.get("命中数"),
                "状态": v.get("状态"),
                "证据": v.get("证据"),
                "提交时间": v.get("提交时间"),
            }
            for v in versions
        ]
        confirmed = self._confirmed_version(receipt)
        recheck: dict[str, Any] | None = None
        later: list[dict[str, Any]] = []
        if confirmed is not None:
            recomputed = len(confirmed.get("样本标记", []))
            recheck = {
                "确认版本": confirmed.get("版本"),
                "确认时样本标记": list(confirmed.get("样本标记", [])),
                "复算分子": recomputed,
                "确认命中": confirmed.get("命中数"),
                "口径一致": recomputed == int(confirmed.get("命中数", -1)),
            }
            later = [item for item in received if int(item["版本"]) > int(confirmed["版本"])]
        return {
            "ok": True,
            "message": "复验完成：确认时的实际分子可按留存样本重算",
            "entry": receipt,
            "发布凭据": receipt.get("发布凭据"),
            "审计窗口": receipt.get("审计窗口"),
            "接收历史": received,
            "第一次确认值": receipt.get("首次确认值"),
            "当前确认命中": receipt.get("确认命中") or None,
            "后续修订": later,
            "复验": recheck,
        }

    def diff(self, entry_id: int) -> dict[str, Any]:
        """比对实际发布口径与对账单审阅明细，任何变化都标出原因。"""
        receipt = store.find(self.MODULE, entry_id)
        if receipt is None:
            return {"ok": False, "message": f"{self.ENTITY} {entry_id} 不存在或已归档"}
        credential = str(receipt.get("发布凭据", ""))
        site = str(receipt.get("站点名称", ""))
        view = self._metrics().publish_view(site, credential)
        confirmed = self._confirmed_version(receipt)
        rows: list[dict[str, str]] = []

        staged = receipt.get("暂存命中", "0")
        confirmed_hits = receipt.get("确认命中") or "0"
        if staged != confirmed_hits:
            reason = (
                "存在尚未确认的修订版本"
                if confirmed is not None
                else "暂存数据尚未确认，未计入趋势"
            )
            rows.append({
                "项目": "命中口径",
                "对账单": f"暂存 {staged}",
                "实际发布": f"已确认 {confirmed_hits}",
                "原因": reason,
            })
        if not view.get("ok"):
            rows.append({
                "项目": "指标记录",
                "对账单": f"站点 {site}",
                "实际发布": "无指标记录",
                "原因": "采集量指标缺少该站点记录，签收尚未发生",
            })
        else:
            signed = view.get("该凭据已签收")
            if confirmed is not None and signed != int(confirmed.get("命中数", -1)):
                rows.append({
                    "项目": "签收结果",
                    "对账单": f"确认 {confirmed.get('命中数')}",
                    "实际发布": f"签收 {signed if signed is not None else '无'}",
                    "原因": "采集量指标未按签收结果更新",
                })
            pending_staged = view.get("该凭据暂存")
            if pending_staged is not None and str(pending_staged) != str(staged):
                rows.append({
                    "项目": "暂存口径",
                    "对账单": f"暂存 {staged}",
                    "实际发布": f"暂存 {pending_staged}",
                    "原因": "指标侧暂存与对账单不一致",
                })
        if not rows:
            rows.append({
                "项目": "命中口径",
                "对账单": f"确认 {confirmed_hits}",
                "实际发布": f"签收 {confirmed_hits}",
                "原因": "口径一致，无变化",
            })
        return {
            "ok": True,
            "message": "口径比对完成，变化均已标出原因",
            "口径对比": rows,
            "变更记录": receipt.get("变更记录", []),
            "实际发布": view if view.get("ok") else None,
        }

    # ---- 启动恢复 ----

    def restore_confirmed(self) -> dict[str, Any]:
        """服务重启后，把持久化对账单里已确认的发布重新挂到采集量指标。

        签收按发布凭据覆盖，恢复本身幂等；样例数据不参与恢复。
        """
        if self.MODULE not in store.restored_modules:
            return {"ok": True, "message": "无持久化对账单需要恢复", "restored": 0}
        restored = 0
        for receipt in store.rows(self.MODULE):
            if receipt.get("样例数据"):
                continue
            credential = str(receipt.get("发布凭据", ""))
            site = str(receipt.get("站点名称", ""))
            window = str(receipt.get("审计窗口", ""))
            confirmed = self._confirmed_version(receipt)
            if confirmed is not None:
                self._metrics().confirm_publish(site, credential, int(confirmed["命中数"]), window)
                restored += 1
            latest = self._latest_version(receipt)
            if latest is not None and latest.get("状态") != CONFIRMED:
                self._metrics().stage_publish(site, credential, int(latest["命中数"]), window)
        return {"ok": True, "message": f"已恢复 {restored} 笔已确认发布", "restored": restored}

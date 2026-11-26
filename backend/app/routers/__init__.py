"""业务路由汇总：所有模块共用一套资源路由，由领域服务完成分派。"""
from __future__ import annotations

from app.routers import publish, resource

# 发布对账单的固定前缀路由必须先注册，否则 /api/audit-publish/* 会被
# 通用资源路由的 /api/{module}/{entry_id} 抢先匹配。
ROUTERS = [publish, resource]

"""业务路由汇总：业务引擎与销项路由先于资源路由注册，避免动态路径冲突。"""
from __future__ import annotations

from app.routers import business, closeout, resource

ROUTERS = [business, closeout, resource]

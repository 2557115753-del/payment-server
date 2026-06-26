# -*- coding: utf-8 -*-
"""面包多支付回调服务器 — 部署于 Vercel
流程:
  1. 面包多支付成功 → POST /api/webhook/mbd → 生成token
  2. 面包多跳转 → GET /api/redirect?order_id=xxx&product=tarot → 显示结果
  3. App验证 → GET /api/verify?order_id=xxx → 返回支付状态
"""
from flask import Flask, request, jsonify
import json
import time
import uuid
import os
import hashlib

app = Flask(__name__)

MB_KEY = os.environ.get("MB_KEY", "你的面包多DeveloperKey在这里填")  # 从环境变量读取
MB_ORDER_API = "https://x.mianbaoduo.com/api/order-detail"

TAROT_URL = os.environ.get("TAROT_URL", "http://localhost:8512")
QUANT_URL = os.environ.get("QUANT_URL", "https://quant-model-ngtts8rf49rawftwrzzked.streamlit.app")

cache = {}

def mbd_verify_order(order_id):
    """调用面包多API查询订单状态"""
    try:
        import requests
        resp = requests.get(
            MB_ORDER_API,
            headers={"x-token": MB_KEY},
            params={"order_id": order_id},
            timeout=10
        )
        data = resp.json()
        if data.get("state") == 1:
            return True, data.get("amount", 0), data.get("product_name", "")
        return False, 0, ""
    except:
        return None, 0, ""

@app.route("/api/webhook/mbd", methods=["POST"])
def webhook_mbd():
    """接收面包多异步通知"""
    data = request.get_json(force=True, silent=True) or {}
    order_id = data.get("order_id", "")
    product_name = data.get("product_name", "")
    state = data.get("state", 0)

    if state == 1 and order_id:
        token = f"MB-{uuid.uuid4().hex[:12].upper()}"
        cache[order_id] = {
            "token": token,
            "product": "tarot" if "塔罗" in product_name else "quant",
            "amount": data.get("amount", 0),
            "product_name": product_name,
            "time": time.time(),
        }
        return jsonify({"code": 0, "msg": "ok", "token": token})

    return jsonify({"code": -1, "msg": "state not paid"})

@app.route("/api/verify")
def verify():
    """验证订单 —— App调用此接口"""
    key = request.args.get("order_id", "") or request.args.get("token", "")
    if not key:
        return jsonify({"paid": False, "error": "missing order_id or token"})

    # 1) 先查缓存
    if key in cache:
        return jsonify({"paid": True, "data": cache[key]})
    for oid, info in cache.items():
        if info.get("token") == key:
            return jsonify({"paid": True, "data": info})

    # 2) 缓存未命中，实时查询面包多API
    ok, amount, pname = mbd_verify_order(key)
    if ok:
        token = f"MB-{uuid.uuid4().hex[:12].upper()}"
        cache[key] = {
            "token": token,
            "product": "unknown",
            "amount": amount,
            "product_name": pname,
            "time": time.time(),
        }
        return jsonify({"paid": True, "data": cache[key]})
    elif ok is False:
        return jsonify({"paid": False, "error": "order not paid"})
    else:
        return jsonify({"paid": False, "error": "api error"})

@app.route("/api/redirect")
def redirect_after_payment():
    """面包多支付后跳转到此页面，验证后自动跳转到app"""
    order_id = request.args.get("order_id", "")
    product = request.args.get("product", "tarot")

    ok, amount, pname = mbd_verify_order(order_id)
    if not ok:
        return "<h1 style='text-align:center;margin-top:100px;'>⏳ 订单验证中，请稍候刷新或联系客服</h1>", 200

    token = f"MB-{uuid.uuid4().hex[:12].upper()}"
    cache[order_id] = {
        "token": token,
        "product": product,
        "amount": amount,
        "product_name": pname,
        "time": time.time(),
    }

    target = TAROT_URL if product == "tarot" else QUANT_URL
    jump = f"{target}?token={token}"

    html = f"""<!DOCTYPE html><html lang="zh">
<head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>支付成功</title>
<style>
*{{margin:0;padding:0;box-sizing:border-box}}
body{{background:linear-gradient(135deg,#1a1a2e,#16213e,#0f3460);color:#fff;font-family:"Microsoft YaHei",sans-serif;text-align:center;padding:60px 20px;min-height:100vh}}
.card{{background:rgba(255,255,255,0.08);border-radius:20px;padding:40px 30px;max-width:420px;margin:0 auto;border:1px solid rgba(255,255,255,0.12)}}
.emoji{{font-size:60px;margin-bottom:20px}}
h1{{font-size:24px;margin-bottom:10px;color:#ffd700}}
p{{font-size:14px;color:#ccc;margin:10px 0;line-height:1.7}}
.token{{background:rgba(0,0,0,0.4);padding:10px 18px;border-radius:10px;font-size:22px;font-family:monospace;color:#ffd700;margin:15px 0;display:inline-block;letter-spacing:1px}}
.btn{{display:inline-block;margin-top:25px;padding:14px 40px;background:linear-gradient(135deg,#ffd700,#f0a500);color:#1a1a2e;border-radius:30px;text-decoration:none;font-weight:bold;font-size:16px;transition:0.3s}}
.btn:hover{{transform:translateY(-2px);box-shadow:0 8px 25px rgba(255,215,0,0.3)}}
small{{display:block;margin-top:18px;color:#888;font-size:12px}}
</style></head><body>
<div class="card">
<div class="emoji">✅</div>
<h1>支付成功</h1>
<p>订单号: <span style="color:#ffd700">{order_id}</span></p>
<p>金额: <span style="color:#ffd700">¥{amount}</span></p>
<div class="token">{token}</div>
<p style="color:#aaa;font-size:12px">↑ 这是你的访问令牌，请妥善保存</p>
<a class="btn" href="{jump}">🔮 立即进入</a>
<small>即将自动跳转...</small>
</div>
<script>setTimeout(function(){{location.href="{jump}";}},2500);</script>
</body></html>"""
    return html

@app.route("/api/health")
def health():
    return jsonify({"status": "ok", "time": time.time(), "orders": len(cache)})

# Vercel 入口
def handler(environ, start_response):
    return app(environ, start_response)

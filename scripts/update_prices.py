#!/usr/bin/env python3
"""KIS Open API로 docs/positions.json 의 종목 현재가를 받아 docs/prices.json 에 저장."""
import json, os, sys, time, urllib.request, urllib.error
from datetime import datetime, timezone, timedelta

BASE = "https://openapi.koreainvestment.com:9443"
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
POS = os.path.join(ROOT, "docs", "positions.json")
OUT = os.path.join(ROOT, "docs", "prices.json")
TOKEN_CACHE = os.environ.get("KIS_TOKEN_CACHE", os.path.join(ROOT, ".kis_token.json"))
KST = timezone(timedelta(hours=9))

APPKEY = os.environ.get("KIS_APP_KEY", "")
APPSECRET = os.environ.get("KIS_APP_SECRET", "")


def call(path, method="GET", headers=None, body=None, query=""):
    req = urllib.request.Request(BASE + path + query, method=method,
                                 data=json.dumps(body).encode() if body else None,
                                 headers={"content-type": "application/json; charset=utf-8", **(headers or {})})
    with urllib.request.urlopen(req, timeout=15) as r:
        return json.loads(r.read().decode())


def get_token():
    # 토큰은 24시간 유효하고 발급 횟수 제한이 있어서, 캐시해서 재사용한다.
    try:
        with open(TOKEN_CACHE) as f:
            c = json.load(f)
        if c.get("expires", 0) - time.time() > 3600:
            return c["token"]
    except Exception:
        pass
    j = call("/oauth2/tokenP", "POST", body={"grant_type": "client_credentials", "appkey": APPKEY, "appsecret": APPSECRET})
    token = j["access_token"]
    with open(TOKEN_CACHE, "w") as f:
        json.dump({"token": token, "expires": time.time() + int(j.get("expires_in", 86400))}, f)
    return token


def get_price(token, code):
    j = call("/uapi/domestic-stock/v1/quotations/inquire-price", headers={
        "authorization": f"Bearer {token}", "appkey": APPKEY, "appsecret": APPSECRET,
        "tr_id": "FHKST01010100", "custtype": "P"},
        query=f"?FID_COND_MRKT_DIV_CODE=J&FID_INPUT_ISCD={code}")
    if j.get("rt_cd") != "0":
        raise RuntimeError(j.get("msg1", "unknown error"))
    return int(j["output"]["stck_prpr"])


def main():
    if not APPKEY or not APPSECRET:
        sys.exit("KIS_APP_KEY / KIS_APP_SECRET 환경변수가 필요합니다.")
    with open(POS, encoding="utf-8") as f:
        tickers = sorted({p["ticker"] for p in json.load(f)})
    try:
        with open(OUT, encoding="utf-8") as f:
            data = json.load(f)
    except Exception:
        data = {"prices": {}}
    token = get_token()
    ok = 0
    for t in tickers:
        try:
            price = get_price(token, t)
            if price > 0:
                data["prices"][t] = price
                ok += 1
        except Exception as e:  # 실패한 종목은 이전 값 유지
            print(f"[skip] {t}: {e}", file=sys.stderr)
        time.sleep(0.15)
    if ok == 0:
        sys.exit("가져온 시세가 없어 파일을 바꾸지 않습니다.")
    data["updatedAt"] = datetime.now(KST).isoformat(timespec="seconds")
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
        f.write("\n")
    print(f"updated {ok}/{len(tickers)} tickers")


if __name__ == "__main__":
    main()

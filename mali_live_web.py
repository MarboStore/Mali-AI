"""Private read-only dashboard endpoints; existing MCP bridge stays unchanged."""
import asyncio, hmac, json, os, threading, time
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from email.utils import parsedate_to_datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.request import Request, urlopen
from accounting import fetch, report, TZ
from bridge import main

LOCKS = {k:threading.Lock() for k in ("sales","weather")}
CACHE = {}
MAX_CENTS = 2_000_000_000
FIELDS = {'sales':'ยอดขาย','refunds':'คืนเงินลูกค้า','operating':'จ่ายดำเนินงาน','other_income':'รับอื่น','other_expense':'จ่ายอื่น'}

def cents(value):
    n = Decimal(str(value))*100
    if not n.is_finite() or n != n.to_integral_value() or not 0 <= n <= MAX_CENTS:
        raise ValueError('invalid amount')
    return int(n)

def sales_payload():
    today = datetime.now(TZ).date()
    data = fetch()
    # Show today's confirmed data, otherwise yesterday's confirmed data only.
    for day in (today, today-timedelta(days=1)):
        r = report(data, day, day)
        count = r['จำนวนรายการ']
        if not isinstance(count,int) or not 0 <= count <= 1_000_000:
            raise ValueError('invalid count')
        if count:
            values = {k:cents(r['ยอดตามประเภท'][v]) for k,v in FIELDS.items()}
            return dict(status='ok',start=str(day),end=str(day),count=count,**values)
    return dict(status='no_data',start=str(today),end=str(today),count=0,**dict.fromkeys(FIELDS,0))

def weather_payload():
    # Approximate Mae Sai town centre, not user location. Forecast estimate, not station observation.
    req = Request('https://api.met.no/weatherapi/locationforecast/2.0/compact?lat=20.43&lon=99.88',headers={
        'User-Agent': 'MaliAI/2.2 (https://mali-ai-n1qr.onrender.com)', 'Accept':'application/json'})
    with urlopen(req,timeout=15) as response:
        obj = json.load(response)
        expires = response.headers.get('Expires')
    now = datetime.now(timezone.utc)
    series = obj['properties']['timeseries']
    def stamp(row): return datetime.fromisoformat(row['time'].replace('Z','+00:00'))
    row = min(series,key=lambda row:abs((stamp(row)-now).total_seconds()))
    if abs((stamp(row)-now).total_seconds())>7200:
        raise ValueError('forecast too far from current time')
    t = Decimal(str(row['data']['instant']['details']['air_temperature']))
    if not t.is_finite() or not -60 <= t <= 70:
        raise ValueError('invalid temperature')
    code = row['data'].get('next_1_hours',{}).get('summary',{}).get('symbol_code','unknown')
    if 'thunder' in code: condition='thunder'
    elif 'rain' in code or 'sleet' in code: condition='rain'
    elif 'snow' in code: condition='snow'
    elif 'fog' in code: condition='fog'
    elif 'partlycloudy' in code: condition='partlycloudy'
    elif 'cloudy' in code: condition='cloudy'
    elif 'clearsky' in code or 'fair' in code: condition='clear'
    else: condition='unknown'
    ttl=900
    if expires:
        ttl=max(ttl,int((parsedate_to_datetime(expires)-now).total_seconds()))
    return dict(status='ok',temperature10=int(round(t*10)),condition=condition,source='MET Norway / CC BY 4.0',forecast_time=row['time']),ttl

def cached(kind):
    with LOCKS[kind]:
        now=time.monotonic()
        old=CACHE.get(kind)
        if old and now<old[0]:
            value=old[1]
            if kind=='weather' and value['status']=='ok':
                stamp=datetime.fromisoformat(value['forecast_time'].replace('Z','+00:00'))
                if abs((stamp-datetime.now(timezone.utc)).total_seconds())>7200:
                    return {'status':'error'}
            return value
        try:
            if kind=='sales': value,ttl=sales_payload(),60
            else: value,ttl=weather_payload()
            print('MALI LIVE',kind,value['status'],flush=True)
        except Exception as exc:
            print('MALI LIVE',kind,'error',type(exc).__name__,flush=True)
            value,ttl={'status':'error'},30 if kind=='sales' else 900
        CACHE[kind]=(time.monotonic()+ttl,value)
        return value

class Handler(BaseHTTPRequestHandler):
    def log_message(self,*args): pass
    def send_json(self,status,payload):
        data=json.dumps(payload,ensure_ascii=True,separators=(',',':')).encode()
        self.send_response(status);self.send_header('Content-Type','application/json');self.send_header('Content-Length',str(len(data)));self.send_header('Cache-Control','no-store');self.end_headers()
        try:self.wfile.write(data)
        except (BrokenPipeError,ConnectionResetError):pass
    def do_GET(self):
        if self.path in ('/','/health'):
            return self.send_json(200,{'service':'Mali Live 2.2','status':'running','mcp':'not verified'})
        paths={'/api/mali/sales':'sales','/api/mali/weather':'weather'}
        if self.path not in paths:return self.send_json(404,{'status':'not_found'})
        key=os.environ.get('MALI_DEVICE_TOKEN','')
        auth=self.headers.get('Authorization','')
        if len(key)<32 or not hmac.compare_digest(auth.encode(),('Bearer '+key).encode()):
            return self.send_json(401,{'status':'unauthorized'})
        value=cached(paths[self.path]);return self.send_json(503 if value['status']=='error' else 200,value)

if __name__=='__main__':
    http=ThreadingHTTPServer(('0.0.0.0',int(os.environ.get('PORT','10000'))),Handler)
    threading.Thread(target=http.serve_forever,daemon=True).start()
    try:
        asyncio.run(main())
        # Preserve HTTP diagnostics if bridge exits because of bad configuration.
        threading.Event().wait()
    finally:http.shutdown();http.server_close()

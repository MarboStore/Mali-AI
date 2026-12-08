import os, asyncio, threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from bridge import main
class Health(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path not in ('/', '/health'):
            self.send_error(404); return
        self.send_response(200); self.send_header('Content-Type','text/plain'); self.end_headers(); self.wfile.write(b'Web service running; MCP status not verified')
    def log_message(self,*args): pass
if __name__=='__main__':
    for key in ('MCP_ENDPOINT','GOOGLE_SERVICE_ACCOUNT_JSON'):
        if not os.environ.get(key): raise SystemExit('Missing '+key)
    if not os.environ['MCP_ENDPOINT'].startswith('wss://'): raise SystemExit('MCP_ENDPOINT must be a full wss URL')
    http=ThreadingHTTPServer(('0.0.0.0',int(os.environ.get('PORT','10000'))),Health)
    threading.Thread(target=http.serve_forever,daemon=True).start()
    try: asyncio.run(main())
    finally: http.shutdown(); http.server_close()

import io, os, json
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo
from collections import defaultdict
from decimal import Decimal
import openpyxl

FILE_ID='13u6lpwSHJX3eXWsZRx9TtPQ7hvDhUiMS'
TZ=ZoneInfo('Asia/Bangkok')
TYPES=('ยอดขาย','คืนเงินลูกค้า','จ่ายดำเนินงาน','รับอื่น','จ่ายอื่น')
def report(data, start, end):
    wb=openpyxl.load_workbook(io.BytesIO(data),read_only=True,data_only=True)
    totals=defaultdict(Decimal); channels=defaultdict(Decimal); expenses=defaultdict(Decimal)
    seen=set(); count=0; pending=0
    try:
        ws=wb['ทะเบียนรับจ่าย']
        header=next(ws.iter_rows(min_row=6,max_row=6,max_col=15,values_only=True))
        if tuple(header[i] for i in (1,2,5,6,9,10,14)) != ('รหัสรายการ','วันที่รับ/จ่าย','ประเภท','หมวด','ช่องทาง','ยอดเงิน (บาท)','สถานะ'):
            raise ValueError('โครงสร้างบัญชีเปลี่ยนแปลง')
        for r in ws.iter_rows(min_row=7,max_col=15,values_only=True):
            if not r[1]: continue
            d=r[2]; d=d.date() if isinstance(d,datetime) else d
            if not isinstance(d,date): raise ValueError('วันที่รายการไม่ถูกต้อง')
            if not start<=d<=end: continue
            if r[14]!='ยืนยันแล้ว': pending+=1; continue
            if r[1] in seen: raise ValueError('พบรหัสรายการซ้ำ')
            seen.add(r[1]); typ=r[5]
            if typ not in TYPES or not isinstance(r[10],(int,float)): raise ValueError('ประเภทหรือยอดเงินไม่ถูกต้อง')
            a=Decimal(str(r[10])); totals[typ]+=a; count+=1
            if typ=='ยอดขาย': channels[str(r[6] or 'ไม่ระบุ')]+=a
            if typ=='จ่ายดำเนินงาน': expenses[str(r[6] or 'ไม่ระบุ')]+=a
    finally: wb.close()
    net=totals['ยอดขาย']-totals['คืนเงินลูกค้า']-totals['จ่ายดำเนินงาน']+totals['รับอื่น']-totals['จ่ายอื่น']
    return {'เริ่ม':str(start),'สิ้นสุด':str(end),'จำนวนรายการ':count,'ยังไม่ยืนยัน':pending,'สถานะ':'มีข้อมูล' if count else 'ไม่พบรายการยืนยันในช่วงนี้','ยอดตามประเภท':{k:float(totals[k]) for k in TYPES},'ยอดขายแยกช่องทาง':{k:float(v) for k,v in channels.items()},'ค่าใช้จ่ายแยกหมวด':{k:float(v) for k,v in expenses.items()},'เงินสุทธิ':float(net),'หมายเหตุ':'เงินสุทธิตามทะเบียน ไม่ใช่กำไรสุทธิทางบัญชี'}
def fetch():
    from google.oauth2.service_account import Credentials
    from googleapiclient.discovery import build
    c=Credentials.from_service_account_info(json.loads(os.environ['GOOGLE_SERVICE_ACCOUNT_JSON']),scopes=['https://www.googleapis.com/auth/drive.readonly'])
    return build('drive','v3',credentials=c,cache_discovery=False).files().get_media(fileId=FILE_ID).execute()

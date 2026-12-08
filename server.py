from datetime import date,datetime,timedelta
from mcp.server.fastmcp import FastMCP
from accounting import report,fetch,TZ
mcp=FastMCP('Mali 14 Coffee Accounting')
@mcp.tool()
def get_sales_summary(start_date:str='',end_date:str='')->dict:
    """สรุปยอดขาย รายจ่าย เงินสุทธิ และช่องทางจากบัญชีจริง ใช้วันที่ ค.ศ. YYYY-MM-DD; ไม่ระบุวันที่หมายถึงวันนี้ตามเวลาไทย"""
    today=datetime.now(TZ).date()
    start=date.fromisoformat(start_date) if start_date else today
    end=date.fromisoformat(end_date) if end_date else start
    if end<start or (end-start).days>366: raise ValueError('ช่วงวันที่ไม่ถูกต้องหรือเกิน 367 วัน')
    return report(fetch(),start,end)
@mcp.tool()
def get_monthly_sales(year:int=0,month:int=0)->dict:
    """สรุปยอดขายรายเดือน ปี ค.ศ. หรือ พ.ศ. ไม่ระบุใช้เดือนปัจจุบัน"""
    now=datetime.now(TZ); year=year or now.year; month=month or now.month
    if year>2400: year-=543
    start=date(year,month,1); end=date(year+(month==12),month%12+1,1)-timedelta(days=1)
    return report(fetch(),start,end)
if __name__=='__main__': mcp.run(transport='stdio')

"""Mali accounting MCP: preserve existing tools, add safe diagnostics.
Only stderr is used for logs; stdout belongs to MCP stdio.
"""
from datetime import date, datetime, timedelta
import json
import logging
import os
import re
from mcp.server.fastmcp import FastMCP
from accounting import report, fetch, TZ

logging.basicConfig(level=logging.INFO, stream=__import__('sys').stderr,
                    format='%(levelname)s %(message)s')
log = logging.getLogger('mali.accounting')
mcp = FastMCP('Mali 14 Coffee Accounting')


def failure(code, message):
    return {'สถานะ': 'ผิดพลาด', 'รหัสข้อผิดพลาด': code,
            'รายละเอียด': message, 'คำแนะนำ': 'แจ้งข้อผิดพลาดตามจริง ห้ามเดายอดเงิน'}


def parse_day(value, default):
    if not value or not value.strip():
        return default
    value = value.strip().lower()
    if value in ('today', 'วันนี้'):
        return datetime.now(TZ).date()
    if value in ('yesterday', 'เมื่อวาน', 'เมื่อวานนี้'):
        return datetime.now(TZ).date() - timedelta(days=1)
    match = re.fullmatch(r'(\d{4})-(\d{1,2})-(\d{1,2})', value)
    if match:
        year, month, day = map(int, match.groups())
        return date(year - 543 if year > 2400 else year, month, day)
    return date.fromisoformat(value)


def read_workbook():
    log.info('MALI DRIVE_START')
    try:
        raw = json.loads(os.environ.get('GOOGLE_SERVICE_ACCOUNT_JSON', ''))
        if not isinstance(raw, dict) or raw.get('type') != 'service_account' or not raw.get('private_key') or not raw.get('client_email'):
            raise ValueError('credential fields')
    except (ValueError, TypeError):
        log.error('MALI DRIVE_CREDENTIAL_INVALID')
        return None, failure('DRIVE_CREDENTIAL_INVALID', 'ตรวจสอบ GOOGLE_SERVICE_ACCOUNT_JSON ใน Render')
    try:
        data = fetch()
    except Exception as exc:
        # Never log raw exception strings, HTTP headers, response bodies or credentials.
        status = getattr(getattr(exc, 'resp', None), 'status', None)
        if status in (400, 401, 403, 404, 429) or isinstance(status, int) and 500 <= status <= 599:
            log.error('MALI DRIVE_HTTP_%s', status)
            messages = {400:'คำขอ Google Drive ไม่ถูกต้อง',401:'Google ไม่ยอมรับข้อมูลยืนยันตัวตน',403:'ตรวจสอบสิทธิ์ Viewer และ Google Drive API',404:'ไม่พบไฟล์บัญชีหรือ Service Account ไม่มีสิทธิ์เข้าถึง',429:'Google Drive จำกัดจำนวนคำขอ'}
            return None, failure(f'DRIVE_HTTP_{status}', messages.get(status, 'Google Drive ตอบกลับข้อผิดพลาดชั่วคราว'))
        kind = type(exc).__name__
        log.error('MALI DRIVE_ERROR type=%s', kind)
        if kind in ('RefreshError', 'MalformedError', 'DefaultCredentialsError', 'ValueError'):
            return None, failure('DRIVE_AUTH_ERROR', 'ตรวจสอบ JSON และสถานะ Key ของ Service Account')
        return None, failure('DRIVE_ERROR', 'ดาวน์โหลดบัญชีไม่สำเร็จ ตรวจสอบ Render Logs')
    log.info('MALI DRIVE_OK bytes=%d', len(data))
    return data, None


def summarize(start, end):
    if end < start or (end-start).days > 366:
        log.warning('MALI DATE_RANGE_INVALID')
        return failure('DATE_RANGE_INVALID', 'ช่วงวันที่ไม่ถูกต้องหรือเกิน 367 วัน')
    data, error = read_workbook()
    if error:
        return error
    try:
        result = report(data, start, end)
    except Exception as exc:
        log.error('MALI WORKBOOK_ERROR type=%s', type(exc).__name__)
        return failure('WORKBOOK_ERROR', 'ดาวน์โหลดไฟล์ได้ แต่ประมวลผลทะเบียนรับจ่ายไม่ได้ ตรวจสอบโครงสร้างบัญชีและรายการ')
    log.info('MALI REPORT_OK rows=%s', result.get('จำนวนรายการ', '?'))
    return result


@mcp.tool()
def get_sales_summary(start_date: str = '', end_date: str = '') -> dict:
    """สรุปยอดขาย รายจ่าย เงินสุทธิ และช่องทางจากบัญชีจริง ใช้ YYYY-MM-DD ปี ค.ศ. หรือ พ.ศ.; รองรับ today/yesterday/วันนี้/เมื่อวาน; ไม่ระบุวันที่คือวันนี้ตามเวลาไทย. For yesterday pass yesterday. Never invent amounts."""
    log.info('MALI TOOL get_sales_summary')
    try:
        start = parse_day(start_date, datetime.now(TZ).date())
        end = parse_day(end_date, start)
    except (ValueError, TypeError, OverflowError):
        log.warning('MALI DATE_INVALID')
        return failure('DATE_INVALID', 'ใช้ YYYY-MM-DD หรือคำว่า yesterday/เมื่อวาน')
    return summarize(start, end)


@mcp.tool()
def get_monthly_sales(year: int = 0, month: int = 0) -> dict:
    """สรุปยอดขายรายเดือน ปี ค.ศ. หรือ พ.ศ. ไม่ระบุใช้เดือนปัจจุบันตามเวลาไทย"""
    log.info('MALI TOOL get_monthly_sales')
    try:
        now = datetime.now(TZ)
        year, month = year or now.year, month or now.month
        if year > 2400:
            year -= 543
        start = date(year, month, 1)
        end = date(year + (month == 12), month % 12 + 1, 1) - timedelta(days=1)
    except (ValueError, TypeError, OverflowError):
        log.warning('MALI DATE_INVALID')
        return failure('DATE_INVALID', 'ปีหรือเดือนไม่ถูกต้อง')
    return summarize(start, end)


@mcp.tool()
def check_accounting_connection() -> dict:
    """ตรวจสอบการเข้าถึงไฟล์บัญชี Google Drive โดยไม่คืนยอดขายหรือรหัสลับ ใช้เมื่อผู้ใช้ขอทดสอบการเชื่อมต่อบัญชี"""
    log.info('MALI TOOL check_accounting_connection')
    data, error = read_workbook()
    if error:
        return error
    today = datetime.now(TZ).date()
    try:
        report(data, today, today)
    except Exception as exc:
        log.error('MALI WORKBOOK_ERROR type=%s', type(exc).__name__)
        return failure('WORKBOOK_ERROR', 'อ่านไฟล์ได้แต่ประมวลผลทะเบียนรับจ่ายไม่ได้')
    log.info('MALI ACCOUNTING_CHECK_OK')
    return {'สถานะ': 'สำเร็จ', 'รายละเอียด': 'ดาวน์โหลดบัญชีและอ่านทะเบียนรับจ่ายได้'}


if __name__ == '__main__':
    mcp.run(transport='stdio')

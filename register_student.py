"""Prepare an encrypted roster update for an explicitly approved existing chat.
No messages are sent. Plaintext student details and credentials never enter logs.
"""
import asyncio,base64,json,logging,os,re,hashlib
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from telethon import TelegramClient,types
from telethon.sessions import StringSession
from nacl.public import PublicKey,SealedBox
logging.getLogger('telethon').setLevel(logging.CRITICAL)
async def main():
    creds=Credentials.from_authorized_user_info(json.loads(os.environ['GOOGLE_TOKEN_JSON']),['https://www.googleapis.com/auth/calendar.readonly'])
    if not creds.valid:creds.refresh(Request())
    svc=build('calendar','v3',credentials=creds,cache_discovery=False)
    event=svc.events().get(calendarId='primary',eventId=os.environ['REGISTER_EVENT_ID']).execute()
    title=event.get('summary','').strip().casefold()
    match=re.fullmatch(r'урок\s+([^()]+?)(?:\s*\([^)]*\))?',title)
    username=re.fullmatch(r'@([A-Za-z0-9_]{5,32})',os.environ.get('REGISTER_USERNAME','').strip() or event.get('description','').strip())
    name_hash=os.environ.get('REGISTER_NAME_HASH','').strip()
    if not match or (not username and not re.fullmatch(r'[0-9a-f]{64}',name_hash)):raise RuntimeError('Unambiguous lesson and approved contact required')
    name=match.group(1).strip();target=username.group(1).casefold() if username else None
    students=json.loads(os.environ['STUDENTS_JSON'])
    client=TelegramClient(StringSession(os.environ['TELEGRAM_SESSION']),int(os.environ['TELEGRAM_API_ID']),os.environ['TELEGRAM_API_HASH'],request_retries=0,connection_retries=1,flood_sleep_threshold=0,timeout=15)
    try:
        await client.connect()
        if not await client.is_user_authorized():raise RuntimeError('Telegram authorization required')
        matches=[]
        async for dialog in client.iter_dialogs():
            entity=dialog.entity
            if not isinstance(entity,types.User) or entity.bot:continue
            usernames={str(getattr(entity,'username',None) or '').casefold()}
            usernames.update(u.username.casefold() for u in getattr(entity,'usernames',[]) or [] if u.active)
            full_name=' '.join(filter(None,[entity.first_name,entity.last_name]))
            normalized=' '.join(full_name.casefold().split())
            approved=(target in usernames) if target else hashlib.sha256(normalized.encode()).hexdigest()==name_hash
            if approved and entity.access_hash is not None:matches.append(entity)
        if len(matches)!=1:raise RuntimeError('Exactly one existing student chat required')
        entity=matches[0];peer={'id':entity.id,'access_hash':entity.access_hash}
        if not await client.get_messages(types.InputPeerUser(**{'user_id':peer['id'],'access_hash':peer['access_hash']}),limit=1):raise RuntimeError('Existing conversation required')
        if name in students and any(students[name].get(k)!=v for k,v in peer.items()):raise RuntimeError('Existing roster identity differs')
        if os.environ.get('REGISTER_REMIND_WHEN_PAID')=='true':peer['remind_when_paid']=True
        students[name]=peer
        sealed=SealedBox(PublicKey(base64.b64decode(os.environ['ROSTER_PUBLIC_KEY']))).encrypt(json.dumps(students,ensure_ascii=False).encode())
        print('ENCRYPTED_ROSTER='+base64.b64encode(sealed).decode())
        print('Roster update prepared; existing chat verified; no messages sent.')
    finally:await client.disconnect()
if __name__=='__main__':
    try:asyncio.run(main())
    except Exception as exc:
        print('Registration stopped:',type(exc).__name__)
        raise SystemExit(1)

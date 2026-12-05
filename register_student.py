"""Prepare an encrypted roster update for an explicitly approved existing chat.
No messages are sent. Plaintext student details and credentials never enter logs.
"""
import asyncio,base64,json,logging,os,re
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
    username=re.fullmatch(r'@([A-Za-z0-9_]{5,32})',event.get('description','').strip())
    if not match or not username:raise RuntimeError('Unambiguous lesson name and username required')
    name=match.group(1).strip();target=username.group(1).casefold()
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
            if target in usernames and entity.access_hash is not None:matches.append(entity)
        if len(matches)!=1:raise RuntimeError('Exactly one existing student chat required')
        entity=matches[0];peer={'id':entity.id,'access_hash':entity.access_hash}
        if not await client.get_messages(types.InputPeerUser(**{'user_id':peer['id'],'access_hash':peer['access_hash']}),limit=1):raise RuntimeError('Existing conversation required')
        if name in students and students[name]!=peer:raise RuntimeError('Existing roster identity differs')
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

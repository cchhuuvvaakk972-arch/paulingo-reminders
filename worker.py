"""Read-only calendar; opt-in reminders to pinned existing Telegram peers.
No credentials, contacts, calendar titles or message contents are written to logs.
"""
import asyncio
import base64
import hashlib
import hmac
import json
import logging
import os
import secrets
from datetime import datetime,timedelta,timezone
from zoneinfo import ZoneInfo
from urllib.request import Request as HTTPRequest,urlopen
from urllib.error import HTTPError
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from telethon import TelegramClient,functions,types
from telethon.sessions import StringSession
from rules import candidate
logging.getLogger('telethon').setLevel(logging.CRITICAL)

class Ledger:
    def __init__(self):
        repo=os.environ['GITHUB_REPOSITORY']
        self.url=f'https://api.github.com/repos/{repo}/contents/state.json'
        self.headers={'Authorization':'Bearer '+os.environ['GITHUB_TOKEN'],'Accept':'application/vnd.github+json','X-GitHub-Api-Version':'2022-11-28'}
        result=self.call('GET')
        self.sha=result['sha']
        self.state=json.loads(base64.b64decode(result['content']))
        if self.state.get('version')!=1: raise RuntimeError('Invalid ledger version')
    def call(self,method,body=None):
        data=json.dumps(body).encode() if body is not None else None
        req=HTTPRequest(self.url,data=data,headers=self.headers,method=method)
        with urlopen(req,timeout=30) as r: return json.load(r)
    def save(self):
        content=base64.b64encode(json.dumps(self.state,sort_keys=True).encode()).decode()
        result=self.call('PUT',{'message':'Update reminder delivery ledger','content':content,'sha':self.sha,'branch':os.environ.get('GITHUB_REF_NAME','main')})
        self.sha=result['content']['sha']
    def claim(self,key):
        if key in self.state['deliveries']: return False
        self.state['deliveries'][key]={'state':'pending'}
        self.save() # Durable claim BEFORE a Telegram side effect. Errors stop the run.
        return True
    def sent(self,key):
        self.state['deliveries'][key]={'state':'sent'}
        self.save()

async def main():
    now=datetime.now(timezone.utc)
    students=json.loads(os.environ['STUDENTS_JSON'])
    creds=Credentials.from_authorized_user_info(json.loads(os.environ['GOOGLE_TOKEN_JSON']),['https://www.googleapis.com/auth/calendar.readonly'])
    if not creds.valid: creds.refresh(Request())
    service=build('calendar','v3',credentials=creds,cache_discovery=False)
    catchup=os.environ.get('CATCHUP_EVENT_ID','').strip() if os.environ.get('GITHUB_EVENT_NAME')=='workflow_dispatch' else ''
    lesson_only=bool(catchup) and os.environ.get('LESSON_ONLY')=='true'
    def select(event, clock):
        if not catchup:
            return candidate(event,clock,students)
        if event.get('id')!=catchup:
            return None
        raw=event.get('start',{}).get('dateTime')
        if not raw: return None
        start=datetime.fromisoformat(raw.replace('Z','+00:00'))
        if start.tzinfo is None or not clock<start<=clock+timedelta(hours=8): return None
        if start.astimezone(ZoneInfo('Europe/Moscow')).date()!=clock.astimezone(ZoneInfo('Europe/Moscow')).date(): return None
        selected_event=dict(event)
        if lesson_only: selected_event.pop('colorId',None)
        selected=candidate(selected_event,start-timedelta(hours=8),students)
        if selected and lesson_only:
            selected['message']=f'Привет! Напоминаю, что сегодня у нас занятие в {start.astimezone(ZoneInfo("Europe/Moscow")):%H:%M} по Москве 🙂'
        return selected
    due=[];page=None;count=0
    while True:
        response=service.events().list(calendarId='primary',timeMin=now.isoformat(),timeMax=(now+timedelta(hours=9)).isoformat(),singleEvents=True,maxResults=250,pageToken=page).execute()
        for event in response.get('items',[]):
            count+=1
            item=select(event,now)
            if item: due.append(item)
        page=response.get('nextPageToken')
        if not page: break
    print(f'Calendar read OK; scanned={count}; due={len(due)}.')
    if os.environ.get('SEND_ENABLED')!='true':
        client=TelegramClient(StringSession(os.environ['TELEGRAM_SESSION']),int(os.environ['TELEGRAM_API_ID']),os.environ['TELEGRAM_API_HASH'],request_retries=0,connection_retries=1,flood_sleep_threshold=0,timeout=15)
        try:
            await client.connect()
            if not await client.is_user_authorized(): raise RuntimeError('Telegram authorization required')
            checked=0
            for peer in students.values():
                if not await client.get_messages(types.InputPeerUser(peer['id'],peer['access_hash']),limit=1):
                    raise RuntimeError('Existing student chat unavailable')
                checked+=1
            print(f'Telegram authorization OK; existing student chats checked={checked}.')
        finally:
            await client.disconnect()
        print('Preview mode: no messages sent.')
        return
    if not due: return
    ledger=Ledger()
    key=bytes.fromhex(os.environ['DEDUPE_KEY'])
    client=TelegramClient(StringSession(os.environ['TELEGRAM_SESSION']),int(os.environ['TELEGRAM_API_ID']),os.environ['TELEGRAM_API_HASH'],request_retries=0,connection_retries=1,flood_sleep_threshold=0,timeout=15)
    try:
        await client.connect()
        if not await client.is_user_authorized(): raise RuntimeError('Telegram authorization required')
        for item in due:
            digest=hmac.new(key,item['key'].encode(),hashlib.sha256).hexdigest()
            if digest in ledger.state['deliveries']: continue
            peer=types.InputPeerUser(item['peer']['id'],item['peer']['access_hash'])
            if not await client.get_messages(peer,limit=1): continue
            latest=service.events().get(calendarId='primary',eventId=item['event_id']).execute()
            checked=select(latest,datetime.now(timezone.utc))
            if not checked or checked['key']!=item['key'] or checked['peer']!=item['peer']: continue
            if not ledger.claim(digest): continue
            random_id=int.from_bytes(hmac.new(key,('send:'+item['key']).encode(),hashlib.sha256).digest()[:8],'big') & ((1<<63)-1)
            await client(functions.messages.SendMessageRequest(peer=peer,message=checked['message'],random_id=random_id,no_webpage=True))
            ledger.sent(digest)
            print('Reminder delivered.')
    finally: await client.disconnect()

if __name__=='__main__':
    try: asyncio.run(main())
    except Exception as exc:
        print('Run stopped:',type(exc).__name__,'No blind retry; pending deliveries require review.')
        raise SystemExit(1)

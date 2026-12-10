import re
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

def candidate(event, now, students):
    if event.get('status')=='cancelled': return None
    title=event.get('summary','').strip().casefold()
    name=next((n for n in students if re.fullmatch(r'урок\s+'+re.escape(n)+r'(?:\s*\([^)]*\))?',title)),None)
    raw=event.get('start',{}).get('dateTime')
    if not name or not raw or not event.get('id'): return None
    start=datetime.fromisoformat(raw.replace('Z','+00:00'))
    if start.tzinfo is None: return None
    due=start-timedelta(hours=8)
    if not due<=now<start: return None
    peer=students[name]
    if str(event.get('colorId'))=='2' and peer.get('remind_when_paid') is not True: return None
    if not isinstance(peer.get('id'),int) or not isinstance(peer.get('access_hash'),int): return None
    lesson_day='сегодня' if start.astimezone(ZoneInfo('Europe/Moscow')).date()==now.astimezone(ZoneInfo('Europe/Moscow')).date() else 'завтра'
    message=f'Привет! Напоминаю, что {lesson_day} у нас занятие в {start.astimezone(ZoneInfo("Europe/Moscow")):%H:%M} по Москве 🙂' if peer.get('remind_when_paid') is True else f'Привет! Напоминаю, что {lesson_day} у нас занятие в {start.astimezone(ZoneInfo("Europe/Moscow")):%H:%M} по Москве. Если ещё не оплатил(а), пожалуйста, внеси оплату до урока 🙂'
    return {'key':event['id']+'|'+start.astimezone(timezone.utc).isoformat(),'event_id':event['id'],'peer':peer,
            'message':message}

"""Strict optional daily maintenance window, in São Paulo time.

The existing QA auto.json schema is unchanged. No new sidecar is written by
the code updater. Selecting daily time will require a separately confirmed
operation and two compatible releases.
"""
from datetime import datetime,time,timedelta
from zoneinfo import ZoneInfo
import re

INTERVAL=15*60
WINDOW=60*60
ZONE='America/Sao_Paulo'
FIELDS={'version','mode','time','timezone'}


def validate(value):
    if (not isinstance(value,dict) or set(value)!=FIELDS or type(value['version']) is not int
            or value['version']!=1 or value['timezone']!=ZONE or value['mode'] not in ('interval','daily')):
        raise ValueError('agenda de QA invalida')
    slot=value['time']
    if value['mode']=='interval' and slot is not None:raise ValueError('agenda de QA invalida')
    if value['mode']=='daily' and (not isinstance(slot,str) or not re.fullmatch(r'(?:[01][0-9]|2[0-3]):[0-5][0-9]',slot)):
        raise ValueError('horario de QA invalido')
    return dict(value)


def default():
    return {'version':1,'mode':'interval','time':None,'timezone':ZONE}


def daily(slot):
    return validate({'version':1,'mode':'daily','time':slot,'timezone':ZONE})


def wall_time(day,slot,zone):
    hour,minute=map(int,slot.split(':'))
    local=datetime.combine(day,time(hour,minute))
    # A skipped civil time moves to the first representable minute; choose
    # fold=0 for a repeated hour. Never run the same civil day twice.
    for offset in range(121):
        candidate=local+timedelta(minutes=offset)
        aware=candidate.replace(tzinfo=zone,fold=0)
        if datetime.fromtimestamp(aware.timestamp(),zone).replace(tzinfo=None)==candidate:
            return int(aware.timestamp())
    return None


def next_check(schedule,now):
    schedule=validate(schedule)
    if type(now) is not int or not 0<=now<2**63:raise ValueError('horario de referencia invalido')
    if schedule['mode']=='interval':return now+INTERVAL
    zone=ZoneInfo(ZONE);day=datetime.fromtimestamp(now,zone).date()
    for offset in range(3):
        due=wall_time(day+timedelta(days=offset),schedule['time'],zone)
        if due is not None and due>now:return due
    raise ValueError('nao foi possivel calcular agenda')


def in_window(schedule,due,now):
    schedule=validate(schedule)
    if type(due) is not int or type(now) is not int or due<0 or now<0:raise ValueError('janela de QA invalida')
    if schedule['mode']=='interval':return now>=due
    zone=ZoneInfo(ZONE);day=datetime.fromtimestamp(due,zone).date()
    # A stale interval timestamp after a interrupted schedule change must
    # never authorize deployment at an arbitrary hour.
    return wall_time(day,schedule['time'],zone)==due and due<=now<due+WINDOW

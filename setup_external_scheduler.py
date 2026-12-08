"""Provision an independent five-minute trigger. Credentials are never logged.
Use a fine-grained GitHub token limited to this repository, Actions: read/write.
Keep Google and Telegram credentials exclusively in GitHub Secrets.
"""
import argparse,getpass,json,os
from urllib.request import Request,urlopen

REPO='cchhuuvvaakk972-arch/paulingo-reminders'
URL=f'https://api.github.com/repos/{REPO}/actions/workflows/reminders.yml/dispatches'
TITLE='Paulingo reminders - independent timer'

def configuration(token):
    return {'title':TITLE,'enabled':True,'url':URL,'saveResponses':False,
        'requestMethod':1,'requestTimeout':30,
        'schedule':{'timezone':'Etc/UTC','expiresAt':0,'hours':[-1],
                    'mdays':[-1],'minutes':list(range(0,60,5)),
                    'months':[-1],'wdays':[-1]},
        'extendedData':{'headers':{'Authorization':'Bearer '+token,
                    'Accept':'application/vnd.github+json',
                    'Content-Type':'application/json','X-GitHub-Api-Version':'2022-11-28'},
                    'body':json.dumps({'ref':'main'})},
        'notification':{'onFailure':True,'onFailureCount':2,'onDisable':True,
                        'onSuccess':True,'mode':0,'selectedChannels':[0]}}

def request(url,method,headers,body=None):
    data=None if body is None else json.dumps(body).encode()
    with urlopen(Request(url,data=data,headers=headers,method=method),timeout=40) as r:
        raw=r.read()
        return json.loads(raw) if raw else {}

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--check',action='store_true',help='Validate the configuration without connecting')
    args=parser.parse_args()
    if args.check:
        job=configuration('VALIDATION_ONLY')
        assert job['schedule']['minutes']==list(range(0,60,5))
        assert job['saveResponses'] is False
        assert json.loads(job['extendedData']['body'])=={'ref':'main'}
        assert 'catchup_event_id' not in job['extendedData']['body']
        print('Configuration checks passed; no requests made.')
        return
    cron_key=os.environ.get('PAULINGO_CRON_API_KEY') or getpass.getpass('cron-job.org API key (hidden): ')
    token=os.environ.get('PAULINGO_DISPATCH_TOKEN') or getpass.getpass('Repository-only GitHub Actions token (hidden): ')
    if not token.startswith('github_pat_'):
        raise ValueError('A dedicated fine-grained token is required; do not use the CLI account token')
    config=configuration(token)
    headers={'Authorization':'Bearer '+cron_key,'Content-Type':'application/json'}
    existing=request('https://api.cron-job.org/jobs','GET',headers)
    matches=[j for j in existing.get('jobs',[]) if j.get('title')==TITLE and j.get('url')==URL]
    if len(matches)>1:raise RuntimeError('Multiple matching jobs; stop to avoid duplicate timers')
    # Verify the GitHub permission by launching the normal idempotent worker.
    request(URL,'POST',config['extendedData']['headers'],{'ref':'main'})
    if matches:
        job_id=matches[0]['jobId']
        request(f'https://api.cron-job.org/jobs/{job_id}','PATCH',headers,{'job':config})
    else:
        result=request('https://api.cron-job.org/jobs','PUT',headers,{'job':config})
        job_id=result['jobId']
    result=request(f'https://api.cron-job.org/jobs/{job_id}','GET',headers)
    actual=result['jobDetails']
    if not actual['enabled'] or actual['url']!=URL or actual['schedule']['minutes']!=config['schedule']['minutes']:
        raise RuntimeError('Timer configuration verification failed')
    print('Independent timer configured and read back successfully; interval: 5 minutes.')
    print('Check the first two scheduled executions and their corresponding GitHub runs before declaring healthy.')

if __name__=='__main__':
    try:main()
    except Exception as exc:
        print('Setup stopped:',type(exc).__name__,'No credentials printed.')
        raise SystemExit(1)

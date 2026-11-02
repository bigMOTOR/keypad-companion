#!/usr/bin/python3
"""Opt-in read-only usage bridge. Credentials never leave this child process.

Reads the existing Claude Code credential from macOS Keychain and sends its
access token only to Anthropic's own usage endpoint. Expiring credentials renew
through the fixed official OAuth endpoint and update the existing Keychain item.
No credentials are logged, returned or written to files. The parent receives allowance numbers only.
"""
import datetime
import signal
from claude_auth import AuthError, renew, read_keychain, connect_profile
import json
import getpass
import re
import math
import os
import sys
import time
import urllib.error
import urllib.request

USAGE_URL = 'https://api.anthropic.com/api/oauth/usage'


def allowance(payload, now):
    week = payload.get('seven_day')
    if not isinstance(week, dict):
        raise ValueError('missing weekly window')
    used = week.get('utilization')
    reset = week.get('resets_at')
    if isinstance(used, bool) or not isinstance(used, (int, float)) or not math.isfinite(used) or not 0 <= used <= 100:
        raise ValueError('invalid utilization')
    if isinstance(reset, str):
        reset = re.sub(r'\.(\d+)(?=[+-]|Z|$)', lambda m: '.' + m.group(1)[:6].ljust(6, '0'), reset)
        reset = datetime.datetime.fromisoformat(reset.replace('Z', '+00:00')).timestamp()
    if isinstance(reset, bool) or not isinstance(reset, (int, float)) or not math.isfinite(reset) or reset <= now or reset > now + 8 * 86400:
        raise ValueError('expired window')
    return {'remaining': int(100 - used + 0.5), 'resetsAt': int(reset),
            'updatedAt': datetime.datetime.fromtimestamp(now, datetime.timezone.utc).isoformat()}


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        # Never forward a bearer to a redirected host.
        raise urllib.error.HTTPError(req.full_url, code, 'redirect rejected', headers, fp)


def read_record(account, allow_ui=False):
    return read_keychain(account, allow_ui=allow_ui)


def read_credential(now, force=False, allow_ui=False):
    candidates = []
    blocked = None
    accounts = [getpass.getuser()] if os.environ.get('KEYPAD_CLAUDE_CONFIG_DIR') else [getpass.getuser(), 'unknown']
    for account in dict.fromkeys(accounts):
        try:
            record = read_record(account, allow_ui)
        except AuthError as error:
            blocked = blocked or error.code
            continue
        credential = (record or {}).get('claudeAiOauth', {})
        if isinstance(credential, dict) and credential:
            candidates.append((account, credential))
    # An unreadable record may be the latest login. Never use or renew a
    # different account while its identity/freshness cannot be established.
    if blocked: return {'error': blocked}
    if not candidates: return {'error': 'no_authorized_credential'}
    team = [(a,c) for a,c in candidates if c.get('subscriptionType') == 'team']
    if not team: return {'error': 'team_account_required'}
    usable = [(a,c) for a,c in team if isinstance(c.get('accessToken'), str) and c['accessToken']
              and isinstance(c.get('expiresAt'), (int, float)) and not isinstance(c['expiresAt'], bool)
              and math.isfinite(c['expiresAt'])]
    usable.sort(key=lambda pair: pair[1]['expiresAt'], reverse=True)
    valid = [(a,c) for a,c in usable if c['expiresAt'] > now * 1000]
    choices = valid or usable
    last_error = 'expired_credential'
    last_reason = None
    for account, credential in choices:
        if not force and credential['expiresAt'] > now * 1000 and (credential['expiresAt'] > (now + 300) * 1000 or not credential.get('refreshToken')):
            return credential
        if not credential.get('refreshToken'): continue
        try:
            return renew(account, credential, lambda a: read_record(a, allow_ui), urllib.request.build_opener(NoRedirect), time.time, force)
        except AuthError as error:
            last_error = error.code
            last_reason = error.reason
            if error.code != 'sign_in_required': break
    return {'error': last_error, **({'reason': last_reason} if last_reason else {})}


def read_usage(allow_ui=False):
    credential = read_credential(time.time(), allow_ui=allow_ui)
    if 'error' in credential:
        return credential
    token = credential['accessToken']
    request = urllib.request.Request(USAGE_URL, headers={
        'Authorization': 'Bearer ' + token,
        'anthropic-beta': 'oauth-2025-04-20', 'Accept': 'application/json'})
    try:
        with urllib.request.build_opener(NoRedirect).open(request, timeout=10) as reply:
            payload = json.load(reply)
    except urllib.error.HTTPError as error:
        if error.code != 401: raise
        error.close()
        credential = read_credential(time.time(), force=True, allow_ui=allow_ui)
        if 'error' in credential: return credential
        request.add_header('Authorization', 'Bearer ' + credential['accessToken'])
        with urllib.request.build_opener(NoRedirect).open(request, timeout=10) as reply:
            payload = json.load(reply)
    return allowance(payload, time.time())


def usage_error(error):
    result = {'error': 'sign_in_required' if error.code == 401 else 'access_denied' if error.code == 403 else 'usage_unavailable'}
    # A provider cooldown is numeric only; never expose response bodies or headers.
    if error.code in (429, 503):
        value = (error.headers or {}).get('Retry-After', '')
        if isinstance(value, str) and value.isascii() and value.isdigit() and len(value) <= 8:
            result['retryAfterSeconds'] = max(60, min(86400, int(value)))
    return result


if __name__ == '__main__':
    signal.signal(signal.SIGTERM, lambda *_: (_ for _ in ()).throw(SystemExit(0)))
    try:
        if sys.argv[1:] == ['--connect-profile']:
            connect_profile(getpass.getuser())
            result = {'connected': True}
        else:
            result = read_usage(allow_ui=sys.argv[1:] == ['--allow-keychain-ui'])
    except AuthError as e:
        result = {'error': e.code}
    except urllib.error.HTTPError as e:
        result = usage_error(e)
    except Exception:
        # Exception messages can contain request/credential data: never print them.
        result = {'error': 'usage_unavailable'}
    print(json.dumps(result))

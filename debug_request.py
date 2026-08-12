import subprocess
import sys
import time
import urllib.request
import urllib.parse
import os

python = sys.executable
cwd = os.path.dirname(__file__)
proc = subprocess.Popen([python, os.path.join(cwd, 'app.py')], cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
try:
    time.sleep(1)
    data = urllib.parse.urlencode({
        'patient_name': 'Test User',
        'age': '30',
        'temperature': '38.5',
        'pulse': '120',
        'systolic': '110',
        'oxygen': '95',
        'symptoms_text': 'cough and fever',
        'notes': 'test note',
    }).encode('utf-8')
    req = urllib.request.Request('http://127.0.0.1:8080/triage', data=data)
    try:
        with urllib.request.urlopen(req, timeout=5) as resp:
            print('STATUS', resp.status)
            print(resp.read(1000).decode('utf-8', errors='replace'))
    except Exception as exc:
        print('REQUEST ERROR', type(exc).__name__, exc)
    finally:
        proc.terminate()
        out, err = proc.communicate(timeout=5)
        print('SERVER STDOUT:')
        print(out)
        print('SERVER STDERR:')
        print(err)
except Exception as exc:
    proc.kill()
    raise

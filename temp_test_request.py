import urllib.request
import urllib.parse

data = urllib.parse.urlencode({
    'patient_name': 'Test User',
    'age': '30',
    'temperature': '38.5',
    'pulse': '120',
    'systolic': '110',
    'oxygen': '95',
    'symptoms_text': 'high fever and cough',
    'notes': 'test note',
}).encode('utf-8')
req = urllib.request.Request('http://127.0.0.1:8080/triage', data=data)
try:
    with urllib.request.urlopen(req) as resp:
        print('STATUS', resp.status)
        body = resp.read(1000)
        print(body.decode('utf-8', errors='replace'))
except Exception as exc:
    print('ERROR', type(exc).__name__, exc)

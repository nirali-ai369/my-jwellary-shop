import os
import smtplib
import ssl
from email.message import EmailMessage
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from datetime import datetime
import json

REQUEST_STORE = Path('contact_requests.jsonl')

EMAIL_HOST = os.environ.get('EMAIL_HOST', '')
EMAIL_PORT = int(os.environ.get('EMAIL_PORT', '465'))
EMAIL_USER = os.environ.get('EMAIL_USER', '')
EMAIL_PASS = os.environ.get('EMAIL_PASS', '')
EMAIL_FROM = os.environ.get('EMAIL_FROM', EMAIL_USER)
EMAIL_TO = os.environ.get('EMAIL_TO', EMAIL_USER)
EMAIL_USE_TLS = os.environ.get('EMAIL_USE_TLS', 'false').lower() in ('1', 'true', 'yes')
EMAIL_USE_SSL = os.environ.get('EMAIL_USE_SSL', 'true').lower() in ('1', 'true', 'yes')

EMAIL_CONFIGURED = bool(EMAIL_HOST and EMAIL_USER and EMAIL_PASS and EMAIL_TO)


def send_notification_email(entry):
    if not EMAIL_CONFIGURED:
        return False, 'Email configuration missing.'

    subject = f"New diamond request from {entry['name']}"
    body = (
        f"You have received a new request from the website contact form.\n\n"
        f"Name: {entry['name']}\n"
        f"Email: {entry['email']}\n"
        f"Received at: {entry['received_at']}\n\n"
        f"Message:\n{entry['message']}\n"
    )

    msg = EmailMessage()
    msg['Subject'] = subject
    msg['From'] = EMAIL_FROM
    msg['To'] = EMAIL_TO
    msg.set_content(body)

    try:
        if EMAIL_USE_SSL:
            context = ssl.create_default_context()
            with smtplib.SMTP_SSL(EMAIL_HOST, EMAIL_PORT, context=context) as smtp:
                smtp.login(EMAIL_USER, EMAIL_PASS)
                smtp.send_message(msg)
        else:
            with smtplib.SMTP(EMAIL_HOST, EMAIL_PORT, timeout=10) as smtp:
                if EMAIL_USE_TLS:
                    smtp.starttls(context=ssl.create_default_context())
                smtp.login(EMAIL_USER, EMAIL_PASS)
                smtp.send_message(msg)
        return True, 'Email sent successfully.'
    except Exception as exc:
        return False, str(exc)


class ContactHandler(SimpleHTTPRequestHandler):
    def do_GET(self):
        if self.path in ('', '/', '/index.html'):
            self.path = '/diamond.html'
        return super().do_GET()

    def do_POST(self):
        if self.path != '/api/contact':
            self.send_error(404, 'Not Found')
            return

        content_length = int(self.headers.get('Content-Length', 0))
        body = self.rfile.read(content_length).decode('utf-8')
        try:
            data = json.loads(body)
        except json.JSONDecodeError:
            self.send_response(400)
            self.send_header('Content-Type', 'application/json')
            self.end_headers()
            self.wfile.write(json.dumps({'status': 'error', 'message': 'Invalid JSON payload.'}).encode('utf-8'))
            return

        name = (data.get('name') or '').strip()
        email = (data.get('email') or '').strip()
        message = (data.get('message') or '').strip()

        if not name or not email or not message:
            self.send_response(400)
            self.send_header('Content-Type', 'application/json')
            self.end_headers()
            self.wfile.write(json.dumps({'status': 'error', 'message': 'Name, email and message are required.'}).encode('utf-8'))
            return

        entry = {
            'name': name,
            'email': email,
            'message': message,
            'received_at': datetime.utcnow().isoformat() + 'Z'
        }

        REQUEST_STORE.parent.mkdir(parents=True, exist_ok=True)
        with REQUEST_STORE.open('a', encoding='utf-8') as f:
            f.write(json.dumps(entry, ensure_ascii=False) + '\n')

        email_sent = False
        email_status = 'Email notifications not configured.'
        if EMAIL_CONFIGURED:
            email_sent, email_status = send_notification_email(entry)

        response = {
            'status': 'ok',
            'message': 'Request received successfully.' + (' Email sent.' if email_sent else ' ' + email_status)
        }
        if not email_sent and EMAIL_CONFIGURED:
            response['message'] = 'Request received successfully, but email delivery failed.'
            response['detail'] = email_status

        self.send_response(201)
        self.send_header('Content-Type', 'application/json')
        self.end_headers()
        self.wfile.write(json.dumps(response).encode('utf-8'))

    def log_message(self, format, *args):
        return


if __name__ == '__main__':
    port = 5000
    print('Email configured:', EMAIL_CONFIGURED)
    server = ThreadingHTTPServer(('0.0.0.0', port), ContactHandler)
    print(f'Serving http://localhost:{port}/')
    server.serve_forever()

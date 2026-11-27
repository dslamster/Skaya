"""Local SMTP sink: never relays mail. Private .eml files for sandbox verification."""
from pathlib import Path
import socketserver
from uuid import uuid4

ROOT = Path(__file__).resolve().parent.parent / 'local-data/mailbox'
ROOT.mkdir(parents=True, exist_ok=True)


class Inbox(socketserver.StreamRequestHandler):
    def handle(self):
        self.wfile.write(b'220 local-only sandbox\r\n')
        while line := self.rfile.readline(8192):
            command = line.upper()
            if command.startswith((b'EHLO', b'HELO')):
                self.wfile.write(b'250 localhost\r\n')
            elif command.startswith(b'DATA'):
                self.wfile.write(b'354 message\r\n')
                data = bytearray()
                while part := self.rfile.readline(65536):
                    if part == b'.\r\n':
                        break
                    data.extend(part[1:] if part.startswith(b'..') else part)
                    if len(data) > 2000000:
                        return
                (ROOT / (uuid4().hex + '.eml')).write_bytes(data)
                self.wfile.write(b'250 accepted locally, never relayed\r\n')
            elif command.startswith(b'QUIT'):
                self.wfile.write(b'221 bye\r\n')
                break
            else:
                self.wfile.write(b'250 ok\r\n')


if __name__ == '__main__':
    with socketserver.ThreadingTCPServer(('127.0.0.1', 1025), Inbox) as server:
        server.serve_forever()

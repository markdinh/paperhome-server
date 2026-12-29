"""Decode one panel's Tizen requests, including after copytruncate rotation."""
from ipaddress import ip_address
import os
import sys
import time
from urllib.parse import unquote


def decode(line, panel):
    if not line.startswith(panel + ' - - ['):
        return None
    marker = '] "GET /diagnostic?event='
    if marker in line:
        event = line.split(marker, 1)[1].split('&t=', 1)[0].split(' HTTP/', 1)[0]
        return ''.join(c if c.isprintable() else ' ' for c in unquote(event))
    if 'GET /sssp_config.xml' in line or 'GET /PaperHomeDiagnostics.wgt' in line:
        return line.strip()


def follow(stream, panel):
    stream.seek(0, os.SEEK_END)
    while True:
        if os.fstat(stream.fileno()).st_size < stream.tell():
            stream.seek(0)
        line = stream.readline().decode('utf-8', 'replace')
        if not line:
            time.sleep(.25)
            continue
        event = decode(line, panel)
        if event:
            print(event)


if __name__ == '__main__':
    follow(sys.stdin.buffer, str(ip_address(sys.argv[1])))

"""Add a private, loopback-only TLS endpoint for the fixed DEV site."""

import argparse
import hashlib
import http.client
import json
import os
from pathlib import Path
import socket
import ssl
import stat
import subprocess
import sys
import tempfile
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))
import activate_site_dev as runtime

SITE = runtime.SITE
NGINX = runtime.NGINX_AVAILABLE
BACKUP = Path('/var/backups/vps-control-site-tls-000034')
TLS_DIR = Path('/etc/vps-control-sites/tls/fase4a')
CA_KEY = TLS_DIR / 'ca.key'
CA_CERT = TLS_DIR / 'ca.crt'
SITE_KEY = TLS_DIR / 'site.key'
SITE_CERT = TLS_DIR / 'site.crt'


def require(value, message):
    if not value:
        raise RuntimeError(message)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def tls_config():
    http = SITE.nginx_http()
    https = http.replace('listen 127.0.0.1:8080;', 'listen 127.0.0.1:8444 ssl;', 1)
    https = https.replace('    server_name ',
        f'    ssl_certificate {SITE_CERT};\n    ssl_certificate_key {SITE_KEY};\n'
        '    ssl_protocols TLSv1.2 TLSv1.3;\n    server_name ', 1)
    return http + '\n' + https


def run(*args):
    subprocess.run(args, check=True, timeout=25, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def owned_file(path, mode, expected=None):
    info = path.lstat()
    require(stat.S_ISREG(info.st_mode) and info.st_nlink == 1 and info.st_uid == 0 and
            stat.S_IMODE(info.st_mode) == mode, f'arquivo TLS divergente: {path}')
    data = path.read_bytes()
    if expected is not None:
        require(digest(data) == expected, f'hash TLS divergente: {path}')
    return data


def backup_data():
    info = BACKUP.lstat()
    require(stat.S_ISDIR(info.st_mode) and info.st_uid == 0 and stat.S_IMODE(info.st_mode) == 0o700,
            'backup TLS inseguro')
    manifest = json.loads(owned_file(BACKUP / 'manifest.json', 0o600))
    require(manifest['site'] == SITE.slug and manifest['http'] == digest(SITE.nginx_http().encode()) and
            manifest['tls'] == digest(tls_config().encode()), 'manifesto TLS divergente')
    require(owned_file(BACKUP / 'http.conf', 0o600, manifest['http']) == SITE.nginx_http().encode(),
            'backup HTTP divergente')
    for name, path, mode in (('ca_key', CA_KEY, 0o600), ('ca_cert', CA_CERT, 0o644),
                             ('site_key', SITE_KEY, 0o600), ('site_cert', SITE_CERT, 0o644)):
        owned_file(path, mode, manifest[name])
    return manifest


def write_new(path, data, mode):
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, mode)
    try:
        os.fchmod(fd, mode)
        with os.fdopen(fd, 'wb', closefd=False) as output:
            output.write(data)
            output.flush()
            os.fsync(output.fileno())
    finally:
        os.close(fd)


def replace_config(data):
    with tempfile.NamedTemporaryFile(dir=NGINX.parent, prefix='.vps-site-fase4a-', delete=False) as output:
        temporary = Path(output.name)
        output.write(data)
        output.flush()
        os.fsync(output.fileno())
    try:
        temporary.chmod(0o644)
        os.replace(temporary, NGINX)
    finally:
        if temporary.exists():
            temporary.unlink()


def make_certificates():
    require(not os.path.lexists(TLS_DIR), 'diretório TLS já existe')
    TLS_DIR.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    TLS_DIR.mkdir(mode=0o700)
    with tempfile.TemporaryDirectory(dir=TLS_DIR) as temp:
        root = Path(temp)
        ext = root / 'extension.cnf'
        ext.write_text('subjectAltName=DNS:fase4a.test\nextendedKeyUsage=serverAuth\n'
                       'basicConstraints=critical,CA:FALSE\nkeyUsage=critical,digitalSignature,keyEncipherment\n',
                       encoding='ascii')
        csr = root / 'site.csr'
        run('/usr/bin/openssl', 'req', '-x509', '-newkey', 'rsa:3072', '-sha256', '-days', '365',
            '-nodes', '-subj', '/CN=VPS Control DEV Site CA',
            '-addext', 'basicConstraints=critical,CA:TRUE',
            '-addext', 'keyUsage=critical,keyCertSign,cRLSign',
            '-keyout', str(CA_KEY), '-out', str(CA_CERT))
        run('/usr/bin/openssl', 'req', '-newkey', 'rsa:3072', '-sha256', '-nodes',
            '-subj', '/CN=fase4a.test', '-keyout', str(SITE_KEY), '-out', str(csr))
        run('/usr/bin/openssl', 'x509', '-req', '-sha256', '-days', '180', '-in', str(csr),
            '-CA', str(CA_CERT), '-CAkey', str(CA_KEY), '-CAcreateserial',
            '-extfile', str(ext), '-out', str(SITE_CERT))
    for path, mode in ((CA_KEY, 0o600), (CA_CERT, 0o644), (SITE_KEY, 0o600), (SITE_CERT, 0o644)):
        path.chmod(mode)
        owned_file(path, mode)
    run('/usr/bin/openssl', 'verify', '-CAfile', str(CA_CERT), str(SITE_CERT))


class LocalHTTPS(http.client.HTTPSConnection):
    def connect(self):
        raw = socket.create_connection(('127.0.0.1', 8444), timeout=self.timeout)
        self.sock = self._context.wrap_socket(raw, server_hostname=SITE.domain)


def probe():
    deadline = time.monotonic() + 8
    context = ssl.create_default_context(cafile=str(CA_CERT))
    while time.monotonic() < deadline:
        try:
            connection = LocalHTTPS(SITE.domain, 8444, timeout=2, context=context)
            try:
                connection.request('GET', '/index.php', headers={'Host': SITE.domain})
                response = connection.getresponse()
                if response.status == 200 and response.read(100) == b'site ready':
                    return
            finally:
                connection.close()
        except (OSError, ssl.SSLError, http.client.HTTPException):
            pass
        time.sleep(0.25)
    raise RuntimeError('HTTPS local não respondeu com certificado válido')


def prerequisites():
    require(os.geteuid() == 0, 'requer root')
    require(runtime.state() == 'active', 'site não está ativo no inventário')
    runtime.verify_backup()
    runtime.account()
    runtime.services()
    runtime.check_symlink()
    runtime.checked_file(runtime.POOL, runtime.metadata()['pool_sha256'])
    runtime.checked_file(runtime.INDEX, runtime.metadata()['index_sha256'])


def install(reactivate=False):
    prerequisites()
    runtime.checked_file(NGINX, digest(SITE.nginx_http().encode()))
    with socket.socket() as listener:
        listener.bind(('127.0.0.1', 8444))
    if reactivate:
        backup_data()
    else:
        require(not os.path.lexists(BACKUP), 'backup TLS já existe')
        make_certificates()
        BACKUP.mkdir(mode=0o700)
        write_new(BACKUP / 'http.conf', SITE.nginx_http().encode(), 0o600)
        manifest = {'site': SITE.slug, 'http': digest(SITE.nginx_http().encode()),
                    'tls': digest(tls_config().encode()),
                    'ca_key': digest(CA_KEY.read_bytes()), 'ca_cert': digest(CA_CERT.read_bytes()),
                    'site_key': digest(SITE_KEY.read_bytes()), 'site_cert': digest(SITE_CERT.read_bytes())}
        write_new(BACKUP / 'manifest.json', json.dumps(manifest, sort_keys=True).encode(), 0o600)
        backup_data()
    try:
        replace_config(tls_config().encode())
        run('/usr/sbin/nginx', '-t')
        runtime.systemctl('reload', 'nginx.service')
        probe()
    except BaseException:
        replace_config(SITE.nginx_http().encode())
        run('/usr/sbin/nginx', '-t')
        runtime.systemctl('reload', 'nginx.service')
        raise
    print('RESULTADO: HTTPS DEV em loopback ativo, certificado local validado; HTTP e painel preservados.')


def rollback():
    prerequisites()
    backup_data()
    runtime.checked_file(NGINX, digest(tls_config().encode()))
    replace_config(SITE.nginx_http().encode())
    try:
        run('/usr/sbin/nginx', '-t')
        runtime.systemctl('reload', 'nginx.service')
        runtime.probe()
    except BaseException:
        replace_config(tls_config().encode())
        run('/usr/sbin/nginx', '-t')
        runtime.systemctl('reload', 'nginx.service')
        raise
    print('RESULTADO: HTTPS DEV revertido; HTTP local e certificados privados preservados.')


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('action', choices=('install', 'rollback', 'reactivate'))
    action = parser.parse_args().action
    if action == 'rollback':
        rollback()
    else:
        install(reactivate=action == 'reactivate')


if __name__ == '__main__':
    try:
        main()
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as error:
        sys.exit(f'FALHA: {error}')

"""Canonical public Python hosting candidates; no service/DNS mutation.

Existing PHP candidates and their journals are unchanged. The caller must
select an isolated Python runtime, persist its identity and verify activation
and capacity independently before installing any candidate.
"""
from dataclasses import replace
from site_python import PythonSite
from site_hosting_tls_plan import plan as common_tls
from site_hosting_plan import plan as common_http
import ipaddress


def server(app,addresses,*,tls=False,challenge=False,redirect=False):
    # All names originate from a validated SiteSpec, never unchecked text.
    families={ipaddress.ip_address(value).version for value in addresses}
    port='443 ssl' if tls else '80'
    listeners=('    listen '+port+';\n' if 4 in families else '')+('    listen [::]:'+port+';\n' if 6 in families else '')
    slug=app.site.slug;domain=app.site.domain
    lineage='/etc/letsencrypt/live/vps-control-'+slug
    ssl=(f'    ssl_certificate {lineage}/fullchain.pem;\n'
         f'    ssl_certificate_key {lineage}/privkey.pem;\n'
         '    ssl_protocols TLSv1.2 TLSv1.3;\n') if tls else ''
    acme=(f'    location ^~ /.well-known/acme-challenge/ {{\n'
          f'        root /var/lib/vps-control-acme/challenges/{slug};\n'
          '        default_type text/plain;\n'
          '        try_files $uri =404;\n'
          '    }\n') if challenge else ''
    if redirect:
        if tls or not challenge:raise ValueError('redirect exige HTTP ACME')
        return (f'server {{\n{listeners}    server_name {domain};\n'
                f'    if ($host != {domain}) {{ return 444; }}\n'+acme+
                '    location ~ /\\. { deny all; }\n'
                f'    location / {{ return 308 https://{domain}$request_uri; }}\n'
                '}\n')
    return (f'server {{\n{listeners}{ssl}    server_name {domain};\n'
            f'    if ($host != {domain}) {{ return 444; }}\n'
            '    client_max_body_size 2m;\n'+acme+
            '    location ~ /\\. { deny all; }\n'
            '    location / {\n'
            '        proxy_set_header Host $host;\n'
            '        proxy_set_header X-Forwarded-For $remote_addr;\n'
            '        proxy_set_header X-Forwarded-Proto $scheme;\n'
            '        proxy_set_header Forwarded "";\n'
            '        proxy_set_header X-Forwarded-Host "";\n'
            '        proxy_set_header X-Forwarded-SSL "";\n'
            '        proxy_set_header X-Forwarded-Protocol "";\n'
            '        proxy_read_timeout 35s;\n'
            f'        proxy_pass http://unix:{app.socket}:;\n'
            '    }\n'
            '}\n')


def plan(app,domains,ips,answers,occupied,*,contact=None):
    if not isinstance(app,PythonSite) or app.site.local:
        raise ValueError('aplicacao Python publica obrigatoria')
    # Reuse the existing exact domain/DNS and ACME validation, without
    # installing or copying the PHP pool or PHP web configuration.
    http=common_http(app.site,domains,ips,answers,occupied)
    tls=common_tls(app.site,domains,ips,answers,occupied,contact=contact)
    names=http['domains'];addresses=http['addresses']
    aliases=[replace(app,site=replace(app.site,domain=name)) for name in names]
    original='\n'.join(server(a,addresses) for a in aliases)
    challenge='\n'.join(server(a,addresses,challenge=True) for a in aliases)
    secure='\n'.join(server(a,addresses,tls=True,challenge=True) for a in aliases)
    redirect='\n'.join(server(a,addresses,challenge=True,redirect=True) for a in aliases)
    units={name:body for name,body in app.render().items() if name.endswith(('.service','.socket'))}
    return {'slug':app.site.slug,'stack':'python-'+app.protocol,'entry':app.entry,
            'memory_mib':app.memory,'cpu_percent':app.cpu,'domains':names,'addresses':addresses,
            'webroot':tls['webroot'],'lineage':tls['lineage'],'nginx_file':tls['nginx_file'],
            'original':original,'challenge_http':challenge,'https':redirect+'\n'+secure,
            'command':tls['command'],'units':units}

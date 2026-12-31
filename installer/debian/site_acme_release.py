"""Inert release plan for a public certificate in a future QA environment.

The plan describes the guarded order of operations. It never reads secrets,
changes files, starts Certbot, or reloads services.
"""

from dataclasses import dataclass

from site_specs import SiteSpec


@dataclass(frozen=True)
class ReleasePlan:
    slug: str
    domain: str
    lock: str
    certificate_dir: str
    nginx_config: str
    steps: tuple[str, ...]
    rollback_steps: tuple[str, ...]


def plan(site: SiteSpec) -> ReleasePlan:
    if not isinstance(site, SiteSpec) or site.local:
        raise ValueError('site público obrigatório')
    return ReleasePlan(
        slug=site.slug,
        domain=site.domain,
        lock=f'/run/lock/vps-control-acme-{site.slug}.lock',
        certificate_dir=f'/etc/vps-control-sites/tls/{site.slug}',
        nginx_config=f'/etc/nginx/sites-available/vps-site-{site.slug}.conf',
        steps=(
            'travar site e conferir inventário, DNS, IPs e arquivos atuais',
            'salvar backup privado verificável da configuração e do certificado ativo',
            'emitir ou renovar em staging exclusivo, sem trocar o certificado ativo',
            'validar cadeia, domínio, prazo, chave e propriedade dos arquivos novos',
            'instalar geração imutável e preparar configuração temporária',
            'testar sintaxe Nginx antes de trocar o apontamento ativo',
            'trocar apontamento ativo atomicamente e recarregar Nginx',
            'verificar HTTPS com SNI, cadeia e conteúdo esperados',
            'registrar geração ativa e liberar a trava',
        ),
        rollback_steps=(
            'restaurar apontamento e configuração anteriores sob a mesma trava',
            'testar sintaxe e recarregar Nginx',
            'verificar HTTPS anterior e manter a geração nova em quarentena',
        ),
    )

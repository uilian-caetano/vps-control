# Arquitetura inicial

```mermaid
flowchart LR
    Browser["Navegador"] -->|HTTPS| Nginx
    Nginx --> PHP["PHP-FPM / aplicação"]
    PHP --> SQLite
    PHP -->|Socket Unix| Agent["Agente Python"]
    Agent -->|Operações autorizadas| Linux["Serviços Linux"]
```

A plataforma alvo é Debian 13. O projeto prevê Nginx, PHP 8.4 com PHP-FPM, SQLite para metadados e MariaDB opcional para aplicações. Bootstrap 5, JavaScript e Chart.js poderão ser distribuídos como arquivos locais. Os pacotes base para o Debian 13 foram verificados no catálogo da distribuição durante a abertura da Fase 01. A instalação e a configuração integradas serão homologadas em VM.

O processo web opera sem privilégios root. O agente autentica o cliente local e valida ação e argumentos, com permissões mínimas, limites de mensagens, tempo e concorrência, além de auditoria. O isolamento de sites prevê usuários dedicados, permissões Linux e avaliação de AppArmor.

Integrações planejadas incluem nftables, Fail2Ban, Cloudflare DNS opcional, Let's Encrypt, timers systemd e Cron, Restic e Telegram opcional. Postfix, Dovecot e webmail são componentes opcionais sujeitos a recursos, conectividade e entregabilidade. A arquitetura prevê instalação nativa.

Consulte o [contrato inicial do agente](AGENT_PROTOCOL.md), o [modelo de ameaças](../security/THREAT_MODEL.md) e as [decisões de arquitetura](../decisions/README.md).

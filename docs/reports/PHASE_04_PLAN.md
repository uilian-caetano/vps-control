# Fase 04 · Sites, domínios, DNS, TLS e PHP

**Versão prevista:** 0.4.0. **Autorização:** implementação integral pelo mantenedor. A validação inicial usa apenas nomes e certificados locais na VM Debian 13; o mantenedor ainda não dispõe de domínio público para Let’s Encrypt.

## Entregas

1. Inventário privado de sites e domínios, com nomes canônicos e unicidade. A aplicação web exige sessão administrativa com segundo fator e CSRF; a operação privilegiada valida tudo novamente.
2. Provisionamento de um usuário Linux por site, diretório próprio, pool PHP-FPM 8.4 dedicado e virtual host Nginx. Modos e limites de processo impedem leitura cruzada e preservam o perfil Lite.
3. Consulta DNS limitada aos domínios cadastrados, com apresentação de A/AAAA e distinção entre resolução local, externa e indisponível. Nenhum endereço obtido do cliente é usado como destino de requisição HTTP.
4. TLS local de desenvolvimento com CA privada ou certificado importado. Em ambiente público futuro, emissão ACME por desafio HTTP-01 após conferir domínio, DNS e porta 80, sem ativar redirecionamento ou substituir configuração antes da validação. Renovação e alerta de expiração usam timer separado.
5. Mudanças atômicas, backup das configurações tocadas, `nginx -t` e teste do PHP-FPM antes do reload, health check, rollback e auditoria sem segredos.

## Riscos e controles

| Risco | Controle |
| --- | --- |
| Colisão com site, usuário, porta ou arquivo existente | Inspeção prévia, criação exclusiva e recusa de destinos ocupados. |
| Usuário de site ler painel ou outro site | UIDs distintos, diretórios privados e pools dedicados; testar acesso cruzado. |
| Configuração inválida derrubar Nginx ou PHP-FPM | Gerar em staging, testar sintaxe e efetuar reload somente após verificação; restaurar backup se falhar. |
| DNS apontar para endereço inesperado | Exibir divergência; nunca seguir resposta DNS para acessar serviços internos. |
| Certificado inadequado ou emissão abusiva | Validar nome e cadeia, guardar chave em diretório privado, limitar tentativas ACME e exigir prova de controle antes de emissão pública. |
| Consumo além de 1 GB | Pool `ondemand` com limites baixos, timer de baixa frequência e medições em repouso e carga. |

## Critérios de aceite

- Criar dois sites sintéticos e comprovar isolamento de contas, arquivos, pools e virtual hosts.
- Validar nomes aceitos e rejeitados, colisões, path traversal, symlinks e concorrência.
- Respostas HTTP e HTTPS locais corretas; certificado validado por CA local; PHP executado sob UID do site.
- Inventário e consultas DNS coerentes, sem SSRF ou alteração do resolvedor da VM.
- Testar reload seguro, falha provocada, rollback, reboot e preservação das configurações existentes.
- Medir RAM, CPU, swap, OOM e latência no perfil Lite. Registrar evidência antes de marcar a fase como concluída.

## Limite da VM DEV

DNS público e Let’s Encrypt não podem ser aceitos sem um domínio controlado e uma VPS de teste com conectividade pública. Esses itens serão implementados, mas permanecerão pendentes de homologação externa. Nenhum serviço permanente da VM será alterado antes do pacote ser revisado e de uma validação isolada. A Fase 05 não começa sem nova autorização.

## Preparação da VPS pública de QA

O preflight inicial confirmou Debian 13 com recursos compatíveis com o perfil Lite e SSH ativo; Nginx, PHP-FPM e Certbot ainda não estão instalados. O nome temporário do provedor serve para acesso inicial, sem emissão ACME. O subdomínio próprio de QA aguarda publicação DNS. Host e IP ficam apenas no inventário privado.

A preparação começa com simulação APT e leitura da configuração efetiva de SSH, sem alterações. A primeira instalação deverá limitar-se a pacotes sem daemon: CA, Git, Python, PHP CLI com SQLite e SQLite CLI. Antes de executar APT, confirmar no painel do provedor o acesso ao console de recuperação e criar um snapshot. Registrar o conjunto de pacotes e o hash da configuração SSH anterior. Após a instalação, conferir SSH, portas 80/443 e recursos. A reversão integral de pacotes dependerá do snapshot do provedor; não remover dependências automaticamente na VPS.

Nginx, PHP-FPM, firewall e o painel serão preparados em etapa separada, com configuração testada antes de ativar serviços. O painel administrativo continuará em loopback. Certbot e o desafio HTTP-01 só serão ativados após a publicação DNS do domínio controlado, conferência da porta 80 externa e backup verificável. O DNS e os serviços de outros domínios do mantenedor permanecem fora do escopo.

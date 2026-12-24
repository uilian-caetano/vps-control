# ADR 0015 · Entrega da QA a partir do Git

**Estado:** adotada para as próximas entregas da Fase 04; bootstrap e execução na VPS pendentes.

## Contexto

Os pacotes base64 copiados no terminal da VM DEV permitiram ensaios offline, mas são difíceis de revisar e de diagnosticar na VPS pública. O instalador QA já é versionado no repositório. A primeira tentativa de instalar pacotes base na VPS terminou sem a linha de erro anterior, então o estado do APT e do manifesto ainda precisa de diagnóstico. Git pode não estar instalado; não se deve pressupor que a tentativa o instalou.

## Decisão

Após conferir o estado atual da VPS, preparar o Git e a cadeia TLS com pacotes do Debian. Obter o repositório por HTTPS em uma área de staging de uma conta sem privilégios, fixar um commit completo já revisado e conferir o hash dos arquivos de instalação antes de qualquer execução como root. Não desativar a verificação TLS e não usar `curl | sh`. A conexão ao GitHub e a origem do commit precisam ser verificáveis.

Cada atualização terá um manifesto com commit, build, arquivos, SHA-256, pré-requisitos, backup, testes de saúde e rollback. O instalador publicará arquivos próprios de forma controlada após validação; não executará `git pull` dentro de `/opt/vps-control-panel` ou de diretórios de configuração. O snapshot do provedor é o retorno integral para mudanças de pacotes. Para código e configurações do VPS Control, aplicar rollback verificado pelo instalador e preservar o inventário e os dados privados.

O painel administrativo continuará em loopback. Credenciais Git, chaves SSH pessoais, senhas e dados reais não entram no repositório nem nos relatórios públicos. A VM DEV pode continuar usando pacotes offline quando a confiança TLS impedir acesso ao GitHub.

## Limites

A operação Git depende de Git instalado, TLS confiável e diagnóstico da tentativa APT anterior. O domínio público de QA e a emissão ACME permanecem pendentes. Esta decisão não autoriza executar comandos na VPS sem a ação do mantenedor.

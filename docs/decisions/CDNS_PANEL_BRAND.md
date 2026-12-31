# Identidade proposta do painel CDNS

Fonte confirmada: logo.png do projeto institucional Site-CDNS, fornecido pelo mantenedor. Original 1536 × 1024 RGBA, SHA-256 22ae54f889f089c82abcffad6543c63cb55594eceb73713902f5f70986eccb41. Rendição para painel: 288 × 192 WebP transparente, redimensionamento proporcional e sem alteração de desenho, SHA-256 3a2c95666e5b81a51e226c4394db73e281c884114541695926d6bd5fd7dbecd6. Paleta observada no logo: azul tecnolôgico, ciano, azul-marinho e prata; aplicação funcional em contraste alto, sem imagens decorativas e usando fontes de sistema para reduzir peso. O kit Canva não foi acessado; não afirmar que as fontes ou cores são as oficiais do kit.

Visão geral concentra métricas, alertas e atalhos. Componentes, Backups, Segurança e Configurações têm páginas próprias; sites, domínios, arquivos/bancos e atualização mantêm rotas atuais. Redirecionamentos existentes com jobs e hashes preservam destino. Logo estático embutido com CSP img-src data: somente nas páginas que o exibem, sem alterar autenticação/TOTP ou permitir recursos externos.

Rascunho: integração e testes PHP/navegador nas larguras reais ainda necessários. Não publicar antes da etapa final solicitada pelo mantenedor.

Atualização de rascunho: merge de três vias da base 218 para a build 279, preservando logs, MariaDB, backups, firewall, TOTP apenas no login e polling atuais. Responsividade e PHP/CI ainda pendentes. O ambiente de desenvolvimento não possui PHP local; não publicar antes da fase final.

Rascunho atualizado pela base 279 → 285 sem conflitos, preservando o nome SFTP comprovado, aviso de cadastro e as demais rotas. Menu móvel com navegação horizontal e sidebar com rolagem no desktop. Testes de renderização agora percorrem as cinco páginas separadas, além das abas existentes, e verificam o logo. CI PHP e prova responsiva estão pendentes.

Integração candidata build 290 baseada em 289, preservando a interface de restauração PHP ativa da build 288/289. A prova de CI e a revisão visual na VPS permanecem obrigatórias.

# Changelog

## 0.2.0-alpha.1 · build 000005

- Experimental clean Debian 13 installer, dedicated loopback Nginx/PHP-FPM, existing agent integration and read-only resource dashboard.
- SSH tunnel and local bcrypt HTTP authentication; no public deployment.
- Diagnostic command and static/CLI tests; real VPS validation and complete authentication remain pending.

## 0.1.0 em desenvolvimento · build 000004

- Instalação permanente do agente e habilitação do socket no boot.
- Rollback condicionado à identidade e ao conteúdo dos arquivos gerenciados.
- Verificação do socket e das contas definitivas com instalação, rollback e reinstalação no CI Linux.

## 0.1.0 em desenvolvimento · build 000003

- Operação `ping` do agente Python por socket Unix com validação das credenciais do cliente.
- Preparação da instalação em diretório novo, com verificação de colisões e manifesto SHA-256.
- Testes de protocolo, integração em Linux e preservação de configurações.

## 0.1.0 em desenvolvimento · build 000002

- Preflight Debian com inspeção, dry-run e códigos de saída documentados.
- Contrato inicial do agente local com autenticação do processo cliente e limites de mensagens e tempo.
- Inventário de desenvolvimento e validação SSH concluídos para encerrar a Fase 00.

## 0.0.1 · build 000001

- Estrutura inicial para aplicação, agente, instalador, configurações, banco, testes, documentação e distribuição.
- Roadmap, requisitos, regras de desenvolvimento e apresentação em português e inglês.
- Licença MIT confirmada pelo mantenedor e regras de exclusão para dados locais.
- Detalhes da entrega e pendências em [PROJECT_STATUS.md](PROJECT_STATUS.md).

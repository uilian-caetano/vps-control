# Bancos opcionais isolados por site — proposta técnica

Status: planejamento puro e testes unitários, **não** instalação, ativação ou homologação. Por padrão, SQLite permanece suficiente no perfil Lite. A operação real depende de nova revisão, capacidade, plano de pacote e amostra em Debian descartável; não instalar MariaDB ou MySQL na VPS atual de 1 GB.

## MariaDB
Um serviço local compartilhado somente via socket Unix, sem escuta TCP (nem loopback), com orçamento inicial conservador de 350 MiB do servidor. Um banco `vps-<slug>` e conta `vps-site-<slug>@localhost` para cada site. Nome literal sem `_` ou `%` evita escopo curinga em GRANT. Autenticação unix_socket vincula o processo ao UID de sistema já isolado, sem senha de banco armazenada no painel. Privilégios explícitos apenas naquele banco, sem administração ou acesso a arquivos externos. Não adotar conta/banco existente pelo nome. DDL tem commits implícitos: executor futuro registra cada etapa, prova configuração/identidade/privilegios e não apaga dados se houver resultado ambíguo. Testar acesso via PHP/PDO e cliente sob UID real; dois sites, tentativa cruzada, acesso de root, ausência de listeners TCP, limite de conexões e backups. Não habilitar rotas até prova de isolamento e controle dos recursos configurados. Se o administrador remover um domínio com banco real, requer backup consistente e confirmação separada antes de qualquer remoção do banco. O MySQL upstream é uma alternativa, não instalação simultânea, e precisa de plano de origem/pacotes/plugin de autenticação próprio; não confundir com MariaDB.

Referência: [MariaDB — Authentication Plugin - Unix Socket](https://mariadb.com/docs/server/reference/plugins/authentication-plugins/authentication-plugin-unix-socket). 

## Redis
Cache local opt-in por site, instância e socket Unix próprios. 32 MiB cache dentro de limite de serviço de 64 MiB; memória somente, sem persistência, TCP, replicação, módulos ou administração pelo cliente. Diretório de runtime 0700 e socket 0700, UID dedicado. Lista explícita de comandos simples de cache, sem `+@all` nem acesso de outros sites. Validar a sintaxe ACL/serviço da versão efetivamente instalada em Debian 13 e teste com dois UIDs antes de integrar a ativação. Nenhuma chave ou senha é transmitida ao painel. Não apresentar cache como armazenamento durável.

Referência: [Redis — ACL](https://redis.io/docs/latest/operate/oss_and_stack/management/security/acl/).

## Capacidade
Somar os tetos configurados, incluindo PHP/Python/Redis ociosos e o serviço MariaDB. A reserva do sistema (mínimo 192 MiB ou 20%) e RAM física disponível têm de ser suficientes; pressão elevada recusa. MariaDB abaixo do perfil Standard (1800 MiB) fica indisponível; Redis só entra quando os recursos reais o permitem. A fonte do inventário e a proteção dos locks deverão ser compartilhadas com admissão de sites, para impedir dupla contagem ou concorrência de pedidos. O plano não autoriza pacotes, configuração, conexão SQL ou abertura de porta.

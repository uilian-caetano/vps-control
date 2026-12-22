# ADR 0004 · Ativação por socket e preparação da instalação

**Estado** · Adotada na Fase 01.

**Contexto** · O agente precisa de um ponto de entrada local com identidade verificável. A preparação da instalação precisa revelar colisões antes de gravar arquivos em um servidor.

**Decisão** · Delegar ao systemd a criação do socket Unix, com diretório controlado por root e acesso por grupo dedicado. O agente atende somente o UID do painel, verificado por `SO_PEERCRED`. O modo de preparação verifica destinos, unidades, complementos e nomes de contas locais e reúne os arquivos em um diretório novo com manifesto SHA-256.

**Consequências** · O agente roda sem privilégios administrativos e só oferece `ping`. A preparação oferece uma árvore revisável sem instalação e sem sobrescrita de arquivos do sistema. A futura ativação precisa verificar as identidades efetivas, permissões do socket e conflitos novamente, pois a inspeção descreve o estado no instante em que roda.

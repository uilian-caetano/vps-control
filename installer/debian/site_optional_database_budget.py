"""Pure aggregate reservation contract from *separately verified* inventories.

Never infer state from one ambiguous total or from package installation. The
root caller must independently prove Redis tenant count, MariaDB host/tenant
ledger, and memory capacity; this module cannot enable services.
"""
from dataclasses import dataclass
from site_optional_database_plan import MARIADB_MEMORY,REDIS_MEMORY,MAX_SITES,admission

@dataclass(frozen=True)
class OptionalBudget:
    redis_mib:int
    mariadb_mib:int

    def __post_init__(self):
        if (type(self.redis_mib) is not int or not 0<=self.redis_mib<=MAX_SITES*REDIS_MEMORY
                or self.redis_mib%REDIS_MEMORY!=0
                or type(self.mariadb_mib) is not int or self.mariadb_mib not in (0,MARIADB_MEMORY)):
            raise ValueError('reservas opcionais inconclusivas')

    @property
    def redis_sites(self):return self.redis_mib//REDIS_MEMORY
    @property
    def mariadb_active(self):return self.mariadb_mib==MARIADB_MEMORY
    @property
    def total(self):return self.redis_mib+self.mariadb_mib

    def prospective(self,component,action):
        if component=='redis':
            if action=='activate':return OptionalBudget(self.redis_mib+REDIS_MEMORY,self.mariadb_mib)
            if action=='deactivate':return OptionalBudget(self.redis_mib-REDIS_MEMORY,self.mariadb_mib)
        elif component=='mariadb':
            if action=='activate' and not self.mariadb_active:return OptionalBudget(self.redis_mib,MARIADB_MEMORY)
        # Persistent database retirement requires its own explicit backup flow.
        raise ValueError('transicao de reserva invalida')

    def authorize(self,*,component,total,available,pressure,hosting_reserved):
        expected=self.prospective(component,'activate')
        result=admission(total=total,available=available,pressure=pressure,hosting_reserved=hosting_reserved,
                         redis_sites=self.redis_sites,mariadb_active=self.mariadb_active,requested=component)
        if result['existing_optional_mib']!=self.total or result['additional_mib']!=expected.total-self.total:
            raise ValueError('reserva opcional divergente')
        return result

    def proof(self,after,component,action):
        if type(after) is not OptionalBudget or after!=self.prospective(component,action):
            raise ValueError('reserva posterior divergente')
        return True

from .base import ContractType, COMMON_FIELDS
from .sale import CONTRACT_TYPE as SALE
from .lease import CONTRACT_TYPE as LEASE
from .services import CONTRACT_TYPE as SERVICES
from .employment import CONTRACT_TYPE as EMPLOYMENT
from .loan import CONTRACT_TYPE as LOAN
from .supply import CONTRACT_TYPE as SUPPLY
from .construction import CONTRACT_TYPE as CONSTRUCTION
from .nda import CONTRACT_TYPE as NDA
from .agency import CONTRACT_TYPE as AGENCY

REGISTRY = {
    t.id: t for t in (SALE, LEASE, SERVICES, EMPLOYMENT, LOAN,
                      SUPPLY, CONSTRUCTION, NDA, AGENCY)
}


def get_type(type_id: str) -> ContractType:
    if type_id not in REGISTRY:
        raise KeyError(f'Unknown contract type: {type_id}')
    return REGISTRY[type_id]


def all_types_info() -> list:
    return [t.to_info() for t in REGISTRY.values()]


__all__ = ['ContractType', 'COMMON_FIELDS', 'REGISTRY', 'get_type', 'all_types_info']

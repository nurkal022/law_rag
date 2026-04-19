"""Thin compatibility wrapper over contracts.types registry."""
from .types import REGISTRY, COMMON_FIELDS, get_type, all_types_info


class ContractTemplates:
    """Legacy API — preserved for generator.py/analyzer.py/routes."""

    COMMON_FIELDS = list(COMMON_FIELDS)

    def get_all_types(self):
        return all_types_info()

    def get_fields(self, contract_type):
        try:
            t = get_type(contract_type)
        except KeyError:
            raise ValueError(f'Неизвестный тип договора: {contract_type}')
        return [dict(f) for f in COMMON_FIELDS] + [dict(f) for f in t.fields]

    def get_sections(self, contract_type):
        try:
            t = get_type(contract_type)
        except KeyError:
            raise ValueError(f'Неизвестный тип договора: {contract_type}')
        return list(t.sections)

    def get_type_info(self, contract_type):
        try:
            t = get_type(contract_type)
        except KeyError:
            raise ValueError(f'Неизвестный тип договора: {contract_type}')
        return t.to_full()

    def get_prompt_template(self, contract_type, language='ru'):
        try:
            t = get_type(contract_type)
        except KeyError:
            raise ValueError(f'Неизвестный тип договора: {contract_type}')

        sections_list = '\n'.join(f'  {i+1}. {s}' for i, s in enumerate(t.sections))
        field_names = [f['name'] for f in list(COMMON_FIELDS) + list(t.fields)]
        field_placeholders = '\n'.join(f'  - {{{n}}}' for n in field_names)
        contract_name = getattr(t, f'name_{language}', t.name_ru)

        if language == 'kz':
            return (
                f'Қазақстан Республикасының заңнамасына сәйкес "{contract_name}" шартының '
                f'толық мәтінін құрастырыңыз.\n\n'
                f'Құқықтық негіз: {t.legal_basis}\n\n'
                f'Шарт құрылымы:\n{sections_list}\n\n'
                f'Толтыру деректері:\n{field_placeholders}\n\n'
                f'Ресми заңдық стильді қолданыңыз, әр бөлімді нөмірлеңіз, тараптардың қол қою блогын қосыңыз.\n'
            )
        if language == 'en':
            return (
                f'Draft a complete "{contract_name}" agreement per the laws of the Republic of Kazakhstan.\n\n'
                f'Legal basis: {t.legal_basis}\n\n'
                f'Structure:\n{sections_list}\n\n'
                f'Data to fill in:\n{field_placeholders}\n\n'
                f'Use formal legal style, number sections, add signature block.\n'
            )
        return (
            f'Составь полный текст договора "{contract_name}" в соответствии с законодательством РК.\n\n'
            f'Правовая основа: {t.legal_basis}\n\n'
            f'Структура договора:\n{sections_list}\n\n'
            f'Данные для заполнения:\n{field_placeholders}\n\n'
            f'Используй официальный юридический стиль, нумеруй разделы и пункты, '
            f'включи блок подписей и реквизиты сторон.\n'
        )

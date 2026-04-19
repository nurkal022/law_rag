from dataclasses import dataclass


@dataclass(frozen=True)
class ContractType:
    id: str
    name_ru: str
    name_kz: str
    name_en: str
    icon: str
    description_ru: str
    description_kz: str
    description_en: str
    legal_basis: str
    sections: tuple
    fields: tuple

    def to_info(self) -> dict:
        return {
            'id': self.id,
            'name_ru': self.name_ru, 'name_kz': self.name_kz, 'name_en': self.name_en,
            'icon': self.icon,
            'description_ru': self.description_ru,
            'description_kz': self.description_kz,
            'description_en': self.description_en,
        }

    def to_full(self) -> dict:
        d = self.to_info()
        d.update({
            'legal_basis': self.legal_basis,
            'sections': list(self.sections),
            'fields': [dict(f) for f in self.fields],
        })
        return d


COMMON_FIELDS = (
    {
        'name': 'party1_name',
        'label_ru': 'Наименование/ФИО Стороны 1',
        'label_kz': '1-тарап атауы/аты-жөні',
        'label_en': 'Party 1 Name',
        'type': 'text',
        'required': True,
    },
    {
        'name': 'party1_iin_bin',
        'label_ru': 'ИИН/БИН Стороны 1',
        'label_kz': '1-тарап ЖСН/БСН',
        'label_en': 'Party 1 IIN/BIN',
        'type': 'text',
        'required': True,
    },
    {
        'name': 'party1_address',
        'label_ru': 'Адрес Стороны 1',
        'label_kz': '1-тарап мекенжайы',
        'label_en': 'Party 1 Address',
        'type': 'text',
        'required': True,
    },
    {
        'name': 'party2_name',
        'label_ru': 'Наименование/ФИО Стороны 2',
        'label_kz': '2-тарап атауы/аты-жөні',
        'label_en': 'Party 2 Name',
        'type': 'text',
        'required': True,
    },
    {
        'name': 'party2_iin_bin',
        'label_ru': 'ИИН/БИН Стороны 2',
        'label_kz': '2-тарап ЖСН/БСН',
        'label_en': 'Party 2 IIN/BIN',
        'type': 'text',
        'required': True,
    },
    {
        'name': 'party2_address',
        'label_ru': 'Адрес Стороны 2',
        'label_kz': '2-тарап мекенжайы',
        'label_en': 'Party 2 Address',
        'type': 'text',
        'required': True,
    },
    {
        'name': 'city',
        'label_ru': 'Город',
        'label_kz': 'Қала',
        'label_en': 'City',
        'type': 'text',
        'required': True,
    },
    {
        'name': 'contract_date',
        'label_ru': 'Дата договора',
        'label_kz': 'Шарт күні',
        'label_en': 'Contract Date',
        'type': 'date',
        'required': True,
    },
)

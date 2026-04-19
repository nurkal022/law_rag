from contracts.types import REGISTRY, COMMON_FIELDS, get_type, all_types_info


def test_registry_has_all_nine_types():
    expected = {'sale', 'lease', 'services', 'employment', 'loan',
                'supply', 'construction', 'nda', 'agency'}
    assert set(REGISTRY.keys()) == expected


def test_get_type_returns_full_data():
    t = get_type('sale')
    assert t.id == 'sale'
    assert t.name_ru and t.name_kz and t.name_en
    assert t.legal_basis
    assert len(t.sections) > 0
    assert len(t.fields) > 0


def test_unknown_type_raises():
    import pytest
    with pytest.raises(KeyError):
        get_type('does_not_exist')


def test_all_types_info_matches_legacy_shape():
    info = all_types_info()
    assert isinstance(info, list)
    sample = next(i for i in info if i['id'] == 'sale')
    for k in ('id', 'name_ru', 'name_kz', 'name_en', 'icon',
              'description_ru', 'description_kz', 'description_en'):
        assert k in sample
